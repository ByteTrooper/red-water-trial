"""The device's promises, tested through the state machine that enforces them."""
import pytest

from redwater import personas
from redwater.brain import RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.replay import speech_burst
from redwater.session import INTERRUPTED, SPEAKING, Session


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def types(events):
    return [e["type"] for e in events]


def test_stays_quiet_until_called(session):
    out = session.on_transcript("the water cooler is broken")
    assert "speak" not in types(out)
    assert "ignored" in types(out)


def test_speaks_when_called_by_name(session):
    session.brain.observe("Ana", "We decided to ship the narrow slice on Friday.")
    out = session.on_transcript("Red Water, what did we decide?")
    assert "wake" in types(out) and "speak" in types(out)
    reply = next(e for e in out if e["type"] == "speak")["text"]
    assert "narrow slice" in reply


def test_button_also_wakes_it(session):
    out = session.on_button()
    assert types(out) == ["wake"]


def test_cut_in_stops_and_then_carries_on(session):
    session.on_transcript("Red Water, summarise the meeting")
    assert session.state == SPEAKING
    stop = []
    for chunk in [speech_burst(16000, 20, 0.3)] * 6:
        stop += session.on_frame(chunk, playing=True, t_ms=100)
    assert any(e["type"] == "stop" for e in stop)
    assert session.state == INTERRUPTED
    ack = session.on_stop_ack(260)
    assert ack and ack[0]["stop_ms"] == 160.0
    out = session.on_transcript("go on then")
    assert any(e["type"] in ("resumed", "speak") for e in out)


def test_no_reply_while_talking(session):
    session.on_transcript("Red Water, summarise")
    out = session.on_transcript("something else entirely")
    assert types(out) == ["ignored"]


@pytest.mark.parametrize("words", ["Stop.", "Please stop talking", "Red Water, go to sleep."])
def test_quiet_command_after_cut_in_does_not_answer_or_approve(session, words):
    action = _propose(session)
    session.state = INTERRUPTED
    session.pending.remaining = ["This must not be spoken."]
    session.on_speech_end(200)
    out = session.on_transcript(words)
    assert types(out) == ["sleep"] and out[0]["reason"] == "voice"
    assert not session.pending.remaining
    assert session.visible_actions()["proposed"]["id"] == action["id"]
    assert not session.tools.tasks
    assert types(session.on_transcript("approve")) == ["ignored"]
    assert session.on_first_audio(800) == []


def test_stop_in_a_request_is_not_a_quiet_command(session):
    assert "speak" in types(session.on_transcript("Red Water, stop the meeting on Friday."))


def test_negative_continue_does_not_resume_an_interrupted_reply(session):
    session.state = INTERRUPTED
    session.pending.remaining = ["This must not be spoken."]
    assert "resumed" not in types(session.on_transcript("Do not continue."))


def test_text_only_reply_cannot_supply_the_next_playback_clock(session):
    session.on_speech_end(1200)
    session.on_transcript("Red Water, what did we decide?")
    session.on_speech_done(1350)
    assert not session.on_first_audio(1700)


@pytest.mark.parametrize("words", ["Room talk.", "Red Water.", ""])
def test_silent_audio_never_supplies_latency_for_a_later_typed_reply(session, words):
    session.on_speech_end(100)
    if words:
        out = session.on_transcript(words)
        if words == "Red Water.":
            assert out[0]["awaiting_request"]
    else:
        session.on_no_speech(120)
    session.on_transcript("Red Water, give me a recap.")
    assert session.on_first_audio(1400) == []


def test_paused_notes_keep_prior_context_and_skip_both_idle_and_awake_speech(session):
    session.on_transcript("We decided on March.")
    session.capture_notes = False
    session.on_transcript("We decided on August.")
    out = session.on_transcript("Ana owns the plan. Red Water, recap.")
    reply = next(e["text"] for e in out if e["type"] == "speak")
    assert "March" in reply and "August" not in reply and "Ana" not in reply
    session.on_speech_done()
    session.on_transcript("Bob will call on Friday.")
    assert [t.text for t in session.brain.turns] == ["We decided on March."]
    session.capture_notes = True
    session.on_speech_done()
    session.on_transcript("Ben owns the budget.")
    assert session.brain.turns[-1].text == "Ben owns the budget."


def test_drop_and_resume_keeps_the_utterance(session):
    session.on_transcript("Red Water, summarise the meeting")
    session.on_drop()
    out = session.on_resume()
    assert any(e["type"] == "resumed" and e["restored"] for e in out)


def test_asks_permission_before_acting(session):
    out = session.on_transcript("Red Water, follow up for Ana to send the deck")
    assert "tool_proposal" in types(out)
    action = next(e for e in out if e["type"] == "tool_proposal")["action"]
    assert session.tools.tasks == []
    done = session.on_approve(action["id"])
    assert "tool_result" in types(done) and len(session.tools.tasks) == 1
    undone = session.on_undo(action["id"])
    assert "tool_result" in types(undone) and session.tools.tasks == []


def test_persona_switch_is_announced(session):
    out = session.on_transcript("Red Water, as a pm what is the business risk")
    persona_events = [e for e in out if e["type"] == "persona"]
    assert persona_events and persona_events[0]["announced"] is True
    assert persona_events[0]["soul"] == personas.PM


def test_stop_time_is_recorded_once(session, tmp_path):
    session.on_transcript("Red Water, summarise")
    for chunk in [speech_burst(16000, 20, 0.3)] * 6:
        session.on_frame(chunk, playing=True, t_ms=50)
    session.on_stop_ack(190)
    rows = session.metrics.rows()
    assert any("stop_ms" in r for r in rows)
    assert session.on_stop_ack(400) == [], "no second measurement without a second cut-in"


def test_false_stop_with_no_speech_picks_the_reply_back_up():
    from redwater.session import Session
    s = Session()
    s.state = "interrupted"
    s.pending.remaining = ["Second sentence."]
    ev = s.on_no_speech(0.0)
    assert s.state == "speaking" and any(e["type"] == "speak" for e in ev)
    assert s.on_no_speech(0.0) == []


def _propose(session):
    session.brain.observe("Ana", "Ben will send the budget by Friday.")
    out = session.on_transcript("Red Water, follow up to send the budget")
    return next((e["action"] for e in out if e["type"] == "tool_proposal"), None)


def test_spoken_approve_runs_the_waiting_action(session):
    action = _propose(session)
    assert action is not None and session.tools.tasks == []
    out = session.on_transcript("approve")
    assert "tool_result" in types(out) and len(session.tools.tasks) == 1


def test_spoken_reject_writes_nothing(session):
    _propose(session)
    out = session.on_transcript("Red Water, reject")
    assert "tool_result" in types(out) and session.tools.tasks == []


def test_stray_yes_or_approve_without_a_proposal_does_nothing(session):
    assert _propose(session) is not None
    session.on_transcript("yes")
    assert session.tools.tasks == []
    session.on_transcript("reject")
    out = session.on_transcript("approve")
    assert "tool_result" not in types(out) and session.tools.tasks == []


def test_context_and_call_in_one_transcript_keep_only_meeting_speech(session):
    line = "We decided to ship Friday. Ben owns budget review by Thursday."
    events = session.on_transcript(f"{line} Hello Red Water, give me a summary.")
    reply = next(e["text"] for e in events if e["type"] == "speak")
    assert "Friday" in reply and "Ben" in reply and "Thursday" in reply
    assert [t.text for t in session.brain.turns] == [line]
    session.on_speech_done()
    question = session.on_transcript("Who owns the budget review?")
    assert "Ben" in next(e["text"] for e in question if e["type"] == "speak")
    assert [t.text for t in session.brain.turns] == [line]


def test_spoken_undo_reverses_one_approved_action(session):
    _propose(session)
    session.on_transcript("approve")
    assert session.tools.tasks
    out = session.on_transcript("Undo that.")
    assert "tool_result" in types(out) and not session.tools.tasks
    assert "tool_result" not in types(session.on_transcript("undo"))


def test_question_about_a_task_never_proposes_one(session):
    events = session.on_transcript("Red Water, who owns the follow up for Ana?")
    assert "tool_proposal" not in types(events)
    assert not session.tools.tasks


def test_spoken_undo_keeps_an_unrelated_proposal_visible(session):
    session.on_button()
    first = session.tools.propose("create_followup", title="send deck")
    session.on_approve(first.id)
    second = session.tools.propose("create_followup", title="share notes")
    result = session.on_transcript("undo")[0]
    assert result["actions"] == {"proposed": second.as_dict()}
    session.on_approve(second.id)
    session.on_undo(second.id)
    assert not session.tools.tasks


def test_consecutive_replies_restart_echo_guard_without_idle_audio(session):
    silent, echo = bytes(1024), b"\x00\x05" * 512
    for i in range(20):
        assert not session.on_frame(silent, True, i * 32)
    session.on_speech_done(640)
    for i in range(4):
        assert not session.on_frame(echo, True, 700 + i * 32)


def test_meeting_questions_use_evidence_and_roll_the_cache(session):
    for i in range(200):
        session.brain.observe("user", f"Ana owns the budget by Friday for group {i}.")
    def ask(question):
        events = session.on_transcript("Red Water, " + question)
        session.on_speech_done()
        return next(e["text"] for e in events if e["type"] == "speak")

    assert "Ana" in ask("Who owns the budget?")
    cached = session._summary
    assert "Friday" in ask("What are the deadlines?")
    assert session._summary is cached
    session.brain.observe("user", "Ben owns the budget by Thursday. We are blocked by QA. Who can help?")
    assert "Ben" in ask("Who owns the budget?")
    assert session._summary is not cached
    assert "QA" in ask("What is blocking us?")
    assert "Who can help?" in ask("What are the open questions?")
    assert "QA" in ask("Recap.")
    assert not session.tools.tasks
