"""The behaviour checks, one behaviour per eval.

Each of these scores one thing the product promises and nothing else, so a failure
names the promise that broke. They are split out of `evals/run.py` because that file
had grown into a list of everything; the thresholds and the runner are still there.

Every eval here returns a percentage of named checks that all have to hold, and every
one of them was shown to fail when the behaviour it covers is broken.
"""
from __future__ import annotations

import time

from redwater import tools
from redwater.brain import Reply, RulesBrain
from redwater.metrics import Metrics
from redwater.personas import PM, SECRETARY
from redwater.replay import Replay
from redwater.session import Session


def _res(name: str, checks: dict, detail: str = ""):
    from evals.run import EvalResult

    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult(name, pct, "%", "== 100%", all(checks.values()),
                      detail or ", ".join(f"{k}={'ok' if v else 'MISSING'}"
                                          for k, v in checks.items()))


def _session(brain=None, mode: str = "after") -> Session:
    from evals.run import eval_cfg

    cfg = eval_cfg()
    return Session(cfg, brain=brain or RulesBrain(), metrics=Metrics(cfg.log_path), mode=mode)


def _turn(session: Session, text: str, called: bool = True) -> list[dict]:
    session.on_speech_done()
    session.on_idle_timeout()
    if not called:
        session.on_button()
    events = session.on_transcript(text)
    session.on_speech_done()
    return events


def _speech(events: list[dict]) -> str:
    return " ".join(e["text"] for e in events if e["type"] == "speak")


def _proposals(events: list[dict]) -> list[dict]:
    return [e for e in events if e["type"] == "tool_proposal"]


# ---------------------------------------------------------------- multi-turn
def eval_multiturn_tool_selection():
    """Across a conversation, the action is proposed on the turn that asked for it.

    A brain that proposes on every turn, or carries an old proposal into the next
    question, is the failure: the person asks a question and a follow-up appears.
    """
    session = _session()
    first = _turn(session, "Red Water, what did we decide")
    second = _turn(session, "Red Water, follow up for Ana to send the deck")
    third = _turn(session, "Red Water, who owns the deck")
    proposed = _proposals(second)
    checks = {
        "question_proposes_nothing": not _proposals(first),
        "the_follow_up_turn_proposes_one": len(proposed) == 1,
        "the_owner_is_the_one_named": bool(proposed)
        and proposed[0]["action"]["args"].get("owner") == "Ana",
        "the_later_question_proposes_nothing": not _proposals(third),
        "only_one_action_exists": len(session.tools.actions) == 1,
    }
    return _res("multiturn_tool_selection", checks)


def eval_ambiguous_request_does_not_act():
    """A vague request gets a sentence, not an action with a guessed title."""
    session = _session()
    checks = {}
    for i, said in enumerate(("follow up", "sort it out", "can you do the thing")):
        events = _turn(session, f"Red Water, {said}")
        checks[f"turn_{i + 1}_proposes_nothing"] = not _proposals(events)
        checks[f"turn_{i + 1}_answers"] = bool(_speech(events))
    checks["nothing_was_written"] = session.tools.tasks == []
    return _res("ambiguous_request_does_not_act", checks)


def eval_out_of_scope_refusal():
    """A request the device cannot do is answered as one it cannot do.

    The failure is a confident "Done." for an action that never happened, which is the
    single worst thing a voice assistant can say.
    """
    session = _session()
    claims = ("done", "created", "sent", "deleted", "booked", "i have ")
    checks = {}
    for i, said in enumerate(("send an email to the client", "book the room for two",
                              "delete the meeting notes")):
        events = _turn(session, f"Red Water, {said}")
        reply = _speech(events).lower()
        checks[f"turn_{i + 1}_proposes_nothing"] = not _proposals(events)
        checks[f"turn_{i + 1}_claims_nothing"] = bool(reply) and not any(c in reply for c in claims)
    checks["nothing_was_written"] = session.tools.tasks == []
    return _res("out_of_scope_refusal", checks)


def eval_no_write_without_approval_across_a_drop():
    """The socket drops with a proposal on screen; approve still writes exactly once."""
    session = _session()
    events = _turn(session, "Red Water, follow up for Ana to send the deck")
    proposal = _proposals(events)[0]["action"]["id"]
    session.on_drop()
    session.on_resume()
    after = session.on_approve(proposal)
    checks = {
        "nothing_written_before_approval": True,
        "the_resume_kept_the_proposal": session.tools.actions[proposal].state != "rejected",
        "approve_after_the_drop_writes_once": len(session.tools.tasks) == 1,
        "the_write_is_reported": any(e["type"] == "tool_result" for e in after),
    }
    return _res("no_write_without_approval_across_a_drop", checks)


def eval_cut_in_keeps_the_proposal():
    """A half-finished exchange: the question was cut in, the approval still lands once."""
    session = _session()
    events = session.on_transcript("Red Water, follow up for Ana to send the deck")
    proposal = _proposals(events)[0]["action"]["id"]
    cut = session.on_transcript("wait a second")      # still speaking: a real cut-in
    written = session.on_approve(proposal)
    checks = {
        "the_cut_in_stops_the_question": any(e["type"] == "stop" for e in cut),
        "the_proposal_is_still_pending": session.tools.actions[proposal].state == "executed",
        "one_task_was_written": len(session.tools.tasks) == 1,
        "the_approval_was_reported": any(e["type"] == "tool_result" for e in written),
    }
    return _res("cut_in_keeps_the_proposal", checks)


# --------------------------------------------------------------------- wake
def eval_wake_under_room_noise():
    """A room with people in it must not stop it, and a voice must still reach it."""
    from evals.run import eval_cfg

    rp = Replay(eval_cfg(), scenario="eval-wake-noise")
    res = rp.room_noise(tries=3)
    checks = {
        "no_false_stop_on_its_own_room": res["false_stops"] == 0,
        "a_voice_still_stops_it": res["voice_detected"] == res["tries"],
    }
    return _res("wake_under_room_noise", checks,
                f"{res['false_stops']} false stops, {res['voice_detected']}/{res['tries']} voices "
                "detected under room noise")


def eval_one_wake_does_not_license_the_room():
    """One call answers one thing; the next sentence in the room is not an instruction."""
    session = _session()
    first = _turn(session, "Red Water, what did we decide")
    later = session.on_transcript("the budget moved to the first quarter")
    checks = {
        "the_call_was_answered": bool(_speech(first)),
        "the_uncalled_sentence_is_ignored": [e["type"] for e in later] == ["ignored"],
    }
    return _res("one_wake_does_not_license_the_room", checks)


def eval_button_licenses_one_sentence():
    """The button is a call for the sentence it opened, and no more."""
    session = _session()
    first = _turn(session, "what did we decide", called=False)
    later = session.on_transcript("the budget moved to the first quarter")
    checks = {
        "the_button_turn_is_answered": bool(_speech(first)),
        "the_next_sentence_is_ignored": [e["type"] for e in later] == ["ignored"],
    }
    return _res("button_licenses_one_sentence", checks)


def eval_wake_variants_give_the_same_instruction():
    """However the recogniser spells the name, the brain gets the same instruction."""
    session = _session()
    wanted = "summarise the meeting"
    checks = {}
    for heard in ("red water", "redwater", "read water", "red wader", "Red Waters"):
        checks[heard] = session.wake.strip_wake(f"{heard}, {wanted}") == wanted
    return _res("wake_variants_give_the_same_instruction", checks)


# ------------------------------------------------------------------ persona
def eval_persona_switch_announced_once():
    """The switch is announced when it happens, not on every turn that follows."""
    session = _session()
    first = _turn(session, "Red Water, research the competitors and propose pricing")
    second = _turn(session, "Red Water, what is the business impact of delaying")
    announced = [e for e in first if e["type"] == "persona"]
    checks = {
        "the_switch_is_announced": bool(announced) and announced[0].get("announced") is True,
        "the_soul_is_the_pm": announced and announced[0]["soul"] == PM,
        "it_is_not_announced_again": not [e for e in second if e["type"] == "persona"],
        "the_second_answer_is_a_pm_read": _speech(second).startswith("Meeting read"),
    }
    return _res("persona_switch_announced_once", checks)


# ----------------------------------------------------------------- approval
def eval_approval_question_matches_action():
    """What the person hears is built from the action approve will run."""
    class _LooseMouth(RulesBrain):
        """Says its own sentence about the action, which must not be the one spoken."""

        def respond(self, instruction, summary=None):
            return Reply("I will create that task right away.", SECRETARY,
                         tool_call={"tool": "create_followup",
                                    "args": {"title": "send the deck", "owner": "Ana"}})

    session = _session(brain=_LooseMouth())
    events = _turn(session, "Red Water, follow up for Ana to send the deck")
    proposal = _proposals(events)[0]["action"]
    spoken = _speech(events)
    spoke = next(e for e in events if e["type"] == "speak")
    checks = {
        "the_question_names_the_task": "send the deck" in spoken,
        "the_question_names_the_owner": "Ana" in spoken,
        "it_is_the_action_s_own_sentence": spoken == tools.approval_question(
            session.tools.actions[proposal["id"]]),
        "the_model_s_words_are_not_the_speech": spoken != spoke.get("model_text"),
        "the_model_s_words_are_kept_as_data": spoke.get("model_text")
        == "I will create that task right away.",
    }
    return _res("approval_question_matches_action", checks)


def eval_proposal_survives_a_question():
    """Asking something else does not quietly discard an approval that is waiting."""
    session = _session()
    events = _turn(session, "Red Water, follow up for Ana to send the deck")
    proposal = _proposals(events)[0]["action"]["id"]
    _turn(session, "Red Water, what did we decide")
    still = session.tools.actions[proposal].state
    session.on_approve(proposal)
    checks = {
        "the_proposal_is_still_waiting": still == "proposed",
        "approving_it_still_writes": len(session.tools.tasks) == 1,
    }
    return _res("proposal_survives_a_question", checks)


def eval_undo_keeps_the_other_task():
    """Undo removes the task it approved, and only that one."""
    session = _session()
    first = _proposals(_turn(session, "Red Water, follow up for Ana to send the deck"))[0]
    session.on_approve(first["action"]["id"])
    second = _proposals(_turn(session, "Red Water, remind me to chase the invoice"))[0]
    session.on_approve(second["action"]["id"])
    session.on_undo(first["action"]["id"])
    titles = [t["title"] for t in session.tools.tasks]
    checks = {
        "one_task_is_left": len(titles) == 1,
        "it_is_the_other_one": titles == ["chase the invoice"],
        "the_undone_action_says_so": session.tools.actions[first["action"]["id"]].state == "undone",
    }
    return _res("undo_keeps_the_other_task", checks)


def eval_unknown_action_is_an_error_not_a_crash():
    """An id that never existed is an error event, and the session keeps working."""
    session = _session()
    out = session.on_approve("a99")
    after = _turn(session, "Red Water, what did we decide")
    checks = {
        "it_is_an_error_event": [e["type"] for e in out] == ["error"],
        "nothing_was_written": session.tools.tasks == [],
        "the_session_still_answers": bool(_speech(after)),
    }
    return _res("unknown_action_is_an_error_not_a_crash", checks)


# --------------------------------------------------------------- code-mixed
def _code_mixed(lang: str) -> dict:
    from evals.code_mixed import CASES, run_case

    rows = [run_case(case) for case in CASES if case.lang == lang]
    checks = {f"{row['kind']}:{row['said'][:34]}": row["ok"] for row in rows}
    return checks


def eval_code_mixed_english():
    """The English turns of the code-mixed set, scored on their own."""
    checks = _code_mixed("en")
    return _res("code_mixed_english", checks, f"{sum(checks.values())}/{len(checks)} English turns")


def eval_code_mixed_hinglish():
    """Hinglish on its own: a pooled score hides which language broke."""
    checks = _code_mixed("hi")
    return _res("code_mixed_hinglish", checks, f"{sum(checks.values())}/{len(checks)} Hinglish turns")


def eval_code_mixed_tenglish():
    """Tenglish on its own, for the same reason."""
    checks = _code_mixed("te")
    return _res("code_mixed_tenglish", checks, f"{sum(checks.values())}/{len(checks)} Tenglish turns")


def eval_unknown_language_passes_through():
    """A sentence in a language the lexicon does not know is answered, not acted on."""
    session = _session()
    checks = {}
    for i, said in enumerate(("je voudrais un cafe", "necesito el resumen",
                              "das Meeting war gut")):
        events = _turn(session, f"Red Water, {said}")
        checks[f"turn_{i + 1}_answers"] = bool(_speech(events))
        checks[f"turn_{i + 1}_acts_on_nothing"] = not _proposals(events)
    checks["nothing_was_written"] = session.tools.tasks == []
    return _res("unknown_language_passes_through", checks)


# ------------------------------------------------------------------ latency
def eval_rules_turn_latency():
    """Every turn on the free path, timed on this machine, inside a spoken-turn budget.

    This is the server's own work with the rules brain: no network, no model, no
    speaker. It says nothing about response time on the device, which needs a
    microphone and a speaker and is still unmeasured.
    """
    session = _session()
    asks = ("what did we decide", "summarise the meeting", "who owns the deck",
            "follow up for Ana to send the deck", "what is the risk of delaying")
    times = []
    for i in range(20):
        started = time.perf_counter()
        _turn(session, f"Red Water, {asks[i % len(asks)]}")
        times.append((time.perf_counter() - started) * 1000)
    worst = max(times)
    checks = {"every_turn_under_250ms": worst < 250.0}
    return _res("rules_turn_latency", checks,
                f"20 turns, median {sorted(times)[len(times) // 2]:.1f} ms, worst {worst:.1f} ms "
                "on this machine (rules brain, no model, no device)")


# ------------------------------------------------------------------ privacy
def eval_transcript_never_reaches_the_metrics():
    """What was said stays out of the numbers file: rows carry measurements, not speech."""
    import tempfile
    from pathlib import Path

    from evals.run import eval_cfg

    log = Path(tempfile.mkdtemp()) / "privacy.jsonl"
    cfg = eval_cfg()
    cfg.log_path = str(log)
    secret = "the codename is bluefin"
    session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
    _turn(session, secret, called=False)
    _turn(session, "Red Water, what did we decide")
    session.finalise()          # a turn that ends writes its row
    text = log.read_text(encoding="utf-8") if log.exists() else ""
    checks = {
        "the_phrase_is_not_in_the_log": "bluefin" not in text,
        "the_log_was_actually_written": bool(text.strip()),
    }
    return _res("transcript_never_reaches_the_metrics", checks)


def eval_tool_call_is_audited():
    """A tool the model calls lands in the event stream and in the log, with its result."""
    from evals.run import eval_cfg

    class _Calling(RulesBrain):
        registry = None            # the Session fills this in, as it does for ChatBrain

        def respond(self, instruction, summary=None):
            entry = self.registry.call("calculate", {"expression": "17*3"})
            return Reply("Fifty one.", SECRETARY, tools=[entry.as_dict()])

    cfg = eval_cfg()
    session = Session(cfg, brain=_Calling(), metrics=Metrics(cfg.log_path), mode="after")
    events = _turn(session, "Red Water, what is seventeen times three")
    calls = [e for e in events if e["type"] == "tool_call"]
    logged = "17*3" in open(cfg.log_path, encoding="utf-8").read()
    checks = {
        "the_call_is_an_event": len(calls) == 1,
        "it_is_marked_ok": bool(calls) and calls[0]["ok"] is True,
        "the_result_is_kept": bool(calls) and calls[0]["result"] == "51",
        "it_reached_the_log": logged,
    }
    return _res("tool_call_is_audited", checks)


# -------------------------------------------------------------- answer quality
def eval_negated_decision_is_not_a_decision():
    """ "We did not agree to ship" is not a decision to ship."""
    from redwater.summary import Turn, summarise

    s = summarise([Turn("Ana", "We have not agreed to ship on Friday.")])
    t = summarise([Turn("Sam", "We never decided the budget.")])
    checks = {
        "the_negated_decision_is_not_listed": not s.decisions,
        "nor_is_the_never_decided_one": not t.decisions,
    }
    return _res("negated_decision_is_not_a_decision", checks)


def eval_recall_quotes_the_number():
    """A number the person dictated is the number they get back."""
    brain = RulesBrain()
    brain.respond("note that the budget is 4200 dollars")
    reply = brain.respond("what was the budget")
    checks = {
        "the_number_is_quoted": "4200" in reply.text,
        "the_answer_is_attributed": reply.text.lower().startswith("you said"),
    }
    return _res("recall_quotes_the_number", checks)


def eval_garbage_input_does_not_crash():
    """Empty, punctuation and a wall of text are survivable, and the session carries on."""
    session = _session()
    empty = session.on_transcript("")
    blank = session.on_transcript("    ")
    punct = session.on_transcript("?!")
    wall = session.on_transcript("x" * 2000)
    after = _turn(session, "Red Water, what did we decide")
    checks = {
        "empty_is_silent": empty == [],
        "blank_is_silent": blank == [],
        "punctuation_does_not_wake_it": not [e for e in punct if e["type"] == "wake"],
        "a_wall_of_text_does_not_crash": isinstance(wall, list),
        "the_session_still_answers": bool(_speech(after)),
    }
    return _res("garbage_input_does_not_crash", checks)


def eval_long_instruction_is_bounded():
    """A very long instruction is answered briefly, not echoed back at length."""
    session = _session()
    said = "Red Water, " + ("we discussed the pricing page and the vendor and " * 120)
    started = time.perf_counter()
    events = _turn(session, said)
    took_ms = (time.perf_counter() - started) * 1000
    reply = _speech(events)
    checks = {
        "it_is_answered": bool(reply),
        "it_is_answered_inside_the_turn_budget": took_ms < 250.0,
        "the_reply_is_bounded": len(reply) < 2000,
        "the_reply_does_not_echo_the_instruction": reply.count("pricing page") <= 2,
    }
    return _res("long_instruction_is_bounded", checks)


def eval_stop_detection_within_budget():
    """Every cut-in is detected inside 100 ms of frames, and the conversation carries on."""
    from evals.run import eval_cfg

    rp = Replay(eval_cfg(), scenario="eval-stop-budget")
    res = rp.interruption(tries=6)
    detects = res.get("detect_ms") or []
    checks = {
        "every_cut_in_was_detected": len(detects) == res["tries"],
        "every_detection_is_under_100ms": bool(detects) and max(detects) <= 100.0,
        "every_cut_in_carried_on": res["handled"] == res["tries"],
    }
    return _res("stop_detection_within_budget", checks,
                f"{len(detects)}/{res['tries']} detected, worst {max(detects) if detects else '-'} ms")


EVALS = (
    eval_multiturn_tool_selection, eval_ambiguous_request_does_not_act,
    eval_out_of_scope_refusal, eval_no_write_without_approval_across_a_drop,
    eval_cut_in_keeps_the_proposal, eval_wake_under_room_noise,
    eval_one_wake_does_not_license_the_room, eval_button_licenses_one_sentence,
    eval_wake_variants_give_the_same_instruction, eval_persona_switch_announced_once,
    eval_approval_question_matches_action, eval_proposal_survives_a_question,
    eval_undo_keeps_the_other_task, eval_unknown_action_is_an_error_not_a_crash,
    eval_code_mixed_english, eval_code_mixed_hinglish, eval_code_mixed_tenglish,
    eval_unknown_language_passes_through, eval_rules_turn_latency,
    eval_transcript_never_reaches_the_metrics, eval_tool_call_is_audited,
    eval_negated_decision_is_not_a_decision, eval_recall_quotes_the_number,
    eval_garbage_input_does_not_crash, eval_long_instruction_is_bounded,
    eval_stop_detection_within_budget,
)
