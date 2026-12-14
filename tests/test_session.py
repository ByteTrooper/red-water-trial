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


def test_a_button_press_licenses_the_next_sentence(session):
    """The button is the call, so the sentence after it does not have to say the name."""
    assert types(session.on_button()) == ["wake"]
    out = session.on_transcript("what did we decide?")
    assert "thinking" in types(out) and "ignored" not in types(out)


def test_the_button_licence_is_spent_after_one_sentence(session):
    session.on_button()
    session.on_transcript("what did we decide?")
    session.on_speech_done()
    out = session.on_transcript("and one more thing")
    assert types(out) == ["ignored"], "one wake does not license the next turn too"
    assert session._idle_utterances == 1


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


def test_talking_over_it_stops_it_before_it_answers(session):
    """A sentence while the device is speaking is a cut-in, not room noise.

    A typed sentence has no sound to cut, so this used to be ignored and the device
    talked over the person. The stop has to come first, before any new answer.
    """
    session.on_transcript("Red Water, summarise")
    out = session.on_transcript("something else entirely")
    assert types(out)[0] == "stop", types(out)
    assert out[0]["reason"] == "cut_in_speaking"
    assert "thinking" in types(out), "the sentence that cut in is the one answered"


def test_a_cut_in_by_name_answers_the_named_instruction(session):
    session.on_transcript("Red Water, summarise")
    out = session.on_transcript("Red Water, what did we decide?")
    assert types(out)[0] == "stop"
    instruction = next(e for e in out if e["type"] == "thinking")["text"]
    assert instruction == "what did we decide?"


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
    # the device answers only when called by name: a follow-up has to say it again
    question = session.on_transcript("Red Water, who owns the budget review?")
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
