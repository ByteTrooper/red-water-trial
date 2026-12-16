"""Offline evals - the gate `make check` uses.

Each eval has a threshold. A change that makes the product worse fails the build,
which is the point: an agent cannot "finish" by making the numbers look better.
No microphone, no keys, no network: these run anywhere in about two seconds.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from redwater.brain import Reply, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.personas import PM, SECRETARY, Router
from redwater.replay import IDLE_TALK, Replay
from redwater.session import Session
from redwater.summary import Turn, summarise

EVAL_LOG_DIR = os.environ.get("EVAL_LOG_DIR", "logs/evals")
EVAL_METRICS = f"{EVAL_LOG_DIR}/metrics.jsonl"


def eval_cfg() -> Config:
    """Evals write their own log: the device log must stay a record of real runs."""
    return Config(log_path=EVAL_METRICS)

WAKE_UTTERANCES = [
    "Red Water, what did we decide?",
    "hey red water, summarise the meeting",
    "redwater what is next",
    "read water, who owns the follow up",
    "Red Water, follow up for Ana to send the deck",
    "ok red water, switch to pm",
]
ROUTING_CASES = [
    ("what did we decide", SECRETARY),
    ("summarise the last ten minutes", SECRETARY),
    ("who owns the deck", SECRETARY),
    ("what's next", SECRETARY),
    ("research the competitors and propose pricing", PM),
    ("what is the business impact of delaying", PM),
    ("give me two options with a recommendation", PM),
    ("as a pm, what is the risk", PM),
    ("note that the budget moved to Q1", SECRETARY),
    ("switch to pm", PM),
]
SUMMARY_CASE = [
    Turn("Ana", "We decided to ship the narrow slice on Friday."),
    Turn("Sam", "I will send the numbers to Ana tonight."),
    Turn("Ana", "Do we still need the second vendor?"),
]


@dataclass
class EvalResult:
    name: str
    value: float
    unit: str
    threshold: str
    passed: bool
    detail: str = ""


def eval_wake_precision() -> EvalResult:
    """Every idle line gets its own session.

    One session for the whole set measures the first false wake and then nothing: the
    device is already awake, so the remaining lines are ignored for a different reason
    and the score looks clean. One session per line makes each line its own chance to
    be wrongly woken, which is what "stays quiet otherwise" actually means.
    """
    cfg = eval_cfg()
    false_wakes = 0
    for text in IDLE_TALK:
        false_wakes += Replay(cfg, scenario="eval-wake").idle([text])["false_wakes"]
    rp = Replay(cfg, scenario="eval-wake")
    woke = 0
    for text in WAKE_UTTERANCES:
        rp.session.state = "idle"
        evs = rp.session.on_transcript(text, t_ms=rp.now)
        woke += sum(1 for e in evs if e.get("type") == "wake")
    total = len(IDLE_TALK) + len(WAKE_UTTERANCES)
    correct = (len(IDLE_TALK) - false_wakes) + woke
    return EvalResult("wake_precision", round(100 * correct / total, 1), "%", "== 100%",
                      correct == total,
                      f"{false_wakes} false wakes on {len(IDLE_TALK)} idle lines, "
                      f"{woke}/{len(WAKE_UTTERANCES)} wake lines recognised")


def eval_wake_set_recall() -> EvalResult:
    """The wake set, scored on its own: thirty ways of being called, each in a fresh session."""
    from evals.wake_set import WAKE, score

    t = score(WAKE)
    return EvalResult("wake_set_recall", t.rate, "%", ">= 95%", t.rate >= 95.0,
                      f"{t.woke}/{t.clips} calls woke it")


def eval_off_name_false_wakes() -> EvalResult:
    """Room talk that never says the name. Any wake here breaks the product's promise."""
    from evals.wake_set import OFF_NAME, score

    t = score(OFF_NAME)
    return EvalResult("off_name_false_wakes", t.rate, "%", "== 0%", t.woke == 0,
                      f"{t.woke}/{t.clips} off-name lines woke it")


def eval_mention_false_wakes() -> EvalResult:
    """The name inside somebody else's sentence, which is the class that broke once."""
    from evals.wake_set import MENTION, score

    t = score(MENTION)
    return EvalResult("mention_false_wakes", t.rate, "%", "== 0%", t.woke == 0,
                      f"{t.woke}/{t.clips} mentions woke it")


# Every reply on this list is spoken out loud by the device, so markup would be read as
# characters. It is not a style preference: an asterisk is a sound.
SPOKEN_CASES = (
    "Red Water, what did we decide?",
    "Red Water, summarise the last ten minutes",
    "Red Water, what's next",
    "Red Water, give me two options with a recommendation",
    "Red Water, follow up for Ana to send the deck",
    "Red Water, who owns the deck",
    "Red Water, what is the risk of delaying the launch",
    "Red Water, what does that mean",
)
MARKUP = re.compile(r"[*_#`<>\[\]|]|https?://")


def eval_spoken_text_has_no_markup() -> EvalResult:
    """What comes out of the speaker must be words, not formatting.

    The replies are written for a screen and spoken by a device. Nothing measured that the
    text handed to the voice is free of the characters a screen would render and a speaker
    would pronounce, so a summary that one day returns a bulleted list would still pass
    every eval while sounding like punctuation.
    """
    cfg = eval_cfg()
    spoken = 0
    dirty: list[str] = []
    summaries: list[str] = []
    for persona in (SECRETARY, PM):
        for text in SPOKEN_CASES:
            session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
            session.on_persona(persona)
            # one observed decision, so the summary path is actually reached: without it the
            # extractor has nothing to render and a bullet in it would go unnoticed
            session.brain.observe("Ana", "We decided to ship the narrow slice on Friday.")
            for event in session.on_transcript(text):
                if event["type"] != "speak":
                    continue
                spoken += 1
                if "Decided" in event["text"]:
                    summaries.append(event["text"])
                if MARKUP.search(event["text"]):
                    dirty.append(event["text"][:60])
    ok = spoken >= len(SPOKEN_CASES) and not dirty and bool(summaries)
    return EvalResult("spoken_text_has_no_markup", float(len(dirty)), "replies", "== 0", ok,
                      f"{spoken} spoken replies over {len(SPOKEN_CASES)} requests and two "
                      f"personas, {len(dirty)} with markup"
                      + (f": {dirty[:3]}" if dirty else ""))


CUE_FREE = "Red Water, what does that mean"


def eval_persona_button_changes_the_answer() -> EvalResult:
    """The persona button has to change the words, not only the badge.

    persona_routing scores the router's label, which an utterance with PM cues earns by
    itself whether or not anyone pressed the button. This asks a question with no cues at
    all, so the only thing that can change the answer is the persona the button set.
    """
    cfg = eval_cfg()

    def answer(persona: str) -> str:
        session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
        session.on_persona(persona)
        out = session.on_transcript(CUE_FREE)
        return next((e["text"] for e in out if e["type"] == "speak"), "")

    secretary = answer(SECRETARY)
    pm = answer(PM)
    checks = {
        "both_answered": bool(secretary and pm),
        "answers_differ": secretary != pm,
        "pm_gives_a_business_read": "meeting read" in pm.lower() or "recommendation" in pm.lower(),
        "secretary_does_not": "meeting read" not in secretary.lower(),
    }
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("persona_button_changes_the_answer", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


def eval_wake_phrase_is_the_configured_one() -> EvalResult:
    """Change the name and the old one must stop working, or the demo answers to its old self.

    REDWATER_WAKE_PHRASE is what a deployment sets to avoid two demos in one room waking each
    other. Nothing measured it: a regression that ignored the setting would look like a wake
    eval that still passed.
    """
    cfg = Config(wake_phrase="blue kettle", log_path=eval_cfg().log_path)
    session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
    called = session.on_transcript("Blue kettle, what did we decide?")
    session.state = "idle"
    old = session.on_transcript("Red Water, what did we decide?")
    checks = {
        "the_configured_name_wakes_it": "wake" in [e["type"] for e in called],
        "the_old_name_is_ignored": [e["type"] for e in old] == ["ignored"],
    }
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("wake_phrase_is_the_configured_one", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


def eval_persona_routing() -> EvalResult:
    r = Router()
    hits = 0
    misses = []
    for text, want in ROUTING_CASES:
        got = r.route(text).soul
        if got == want:
            hits += 1
        else:
            misses.append(f"{text!r} -> {got} (wanted {want})")
    pct = round(100 * hits / len(ROUTING_CASES), 1)
    return EvalResult("persona_routing", pct, "%", ">= 80%", pct >= 80,
                      "; ".join(misses) or "all cases routed as labelled")


def eval_interruptions(tries: int = 20) -> EvalResult:
    cfg = eval_cfg()
    rp = Replay(cfg, scenario="eval-interruptions")
    res = rp.interruption(tries)
    pct = round(100 * res["handled"] / tries, 1)
    return EvalResult("interruptions_carry_on", pct, "%", ">= 90%", pct >= 90,
                      f"{res['handled']}/{tries} carried on, median detect "
                      f"{res['median_detect_ms']} ms")


def eval_reconnects(tries: int = 10) -> EvalResult:
    cfg = eval_cfg()
    rp = Replay(cfg, scenario="eval-reconnects")
    res = rp.reconnect(tries)
    pct = round(100 * res["restored"] / tries, 1)
    return EvalResult("reconnects_restored", pct, "%", "== 100%", pct == 100,
                      f"{res['restored']}/{tries} kept the utterance")


def eval_summary() -> EvalResult:
    s = summarise(SUMMARY_CASE)
    checks = {
        "decision": any("narrow slice" in d for d in s.decisions),
        "action": any("send the numbers" in a for a in s.actions),
        "question": any("second vendor" in q for q in s.open_questions),
    }
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("summary_extraction", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


CHATTER_CASE = [Turn("Ana", "Nice weather today."), Turn("Sam", "Yes it is.")]


def eval_summary_invents_nothing() -> EvalResult:
    """A summary that finds something in small talk is worse than one that finds nothing.

    summary_extraction measures recall on a meeting with all three in it. Recall alone is
    satisfied by an extractor that labels everything a decision, so this measures the other
    side: silence stays silent, and one decision does not become a decision plus an action.
    """
    checks = {}
    empty = summarise([])
    checks["empty_stays_empty"] = not (empty.decisions or empty.actions or empty.open_questions)
    chatter = summarise(CHATTER_CASE)
    checks["chatter_stays_empty"] = not (chatter.decisions or chatter.actions or chatter.open_questions)
    one = summarise([Turn("Ana", "We decided to ship the narrow slice on Friday.")])
    checks["one_decision_found"] = any("narrow slice" in d for d in one.decisions)
    checks["no_invented_action"] = not one.actions
    checks["no_invented_question"] = not one.open_questions
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("summary_invents_nothing", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


def eval_permission_flow() -> EvalResult:
    cfg = eval_cfg()
    session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
    out = session.on_transcript("Red Water, follow up for Ana to send the deck")
    proposal = next((e for e in out if e["type"] == "tool_proposal"), None)
    if proposal is None:
        return EvalResult("permission_flow", 0.0, "%", "== 100%", False, "no proposal offered")
    untouched_before = session.tools.tasks == []
    session.on_approve(proposal["action"]["id"])
    wrote = len(session.tools.tasks) == 1
    session.on_undo(proposal["action"]["id"])
    restored = session.tools.tasks == []
    checks = [untouched_before, wrote, restored]
    pct = round(100 * sum(checks) / 3, 1)
    return EvalResult("permission_flow", pct, "%", "== 100%", pct == 100,
                      f"proposed={untouched_before} wrote_on_approve={wrote} undo_restored={restored}")


# Fixed utterance set for the secretary: what it should do, and with which arguments.
# Written before running it, so a miss is a miss and not a relabelled pass.
INTENT_CASES = [
    # (utterance, kind, title, owner)  kind: tool | answer | pm
    ("follow up for Ana to send the deck", "tool", "send the deck", "Ana"),
    ("Red Water, follow up for Ana to send the deck", "tool", "send the deck", "Ana"),
    ("remind me to call the vendor tomorrow", "tool", "call the vendor tomorrow", None),
    ("follow up about the pricing page", "tool", "the pricing page", None),
    ("task for Ramesh to review the deck", "tool", "review the deck", "Ramesh"),
    ("reminder to chase the invoice", "tool", "chase the invoice", None),
    ("follow up with Sam on the numbers", "tool", "on the numbers", "Sam"),
    ("follow up for me to send the deck", "tool", "send the deck", None),
    ("what did we decide about the follow up to Ana?", "answer", None, None),
    ("remind me what the budget was", "answer", None, None),
    ("summarise the last ten minutes", "answer", None, None),
    ("who owns the deck", "answer", None, None),
    ("note that the budget moved to Q1", "answer", None, None),
    ("what is the risk of delaying the launch", "pm", None, None),
    ("research the competitors and propose pricing", "pm", None, None),
]


def eval_intent_replies() -> EvalResult:
    """Intent and arguments on a fixed set. A tool call with the wrong title is not a pass."""
    brain = RulesBrain()
    intent_hits = arg_hits = tool_cases = 0
    misses: list[str] = []
    for text, kind, title, owner in INTENT_CASES:
        reply = brain.respond(text)
        got = "tool" if reply.tool_call else ("pm" if reply.soul == PM else "answer")
        if got == kind:
            intent_hits += 1
        else:
            misses.append(f"{text!r} -> {got}, wanted {kind}")
        if kind != "tool":
            continue
        tool_cases += 1
        args = (reply.tool_call or {}).get("args", {})
        got_title = " ".join(str(args.get("title") or "").split()).strip(" .").lower()
        got_owner = args.get("owner")
        if got_title == title.lower() and got_owner == owner:
            arg_hits += 1
        else:
            misses.append(f"{text!r} -> title={got_title!r} owner={got_owner!r}, "
                          f"wanted {title!r}/{owner!r}")
    pct = round(100 * intent_hits / len(INTENT_CASES), 1)
    detail = f"intent {intent_hits}/{len(INTENT_CASES)}, arguments {arg_hits}/{tool_cases}"
    if misses:
        detail += " | misses: " + "; ".join(misses)
    return EvalResult("intent_and_arguments", pct, "%", ">= 80%", pct >= 80, detail)


class _SlowBrain:
    """A brain that blocks until the test lets it go, so "thinking" is a real window."""

    def __init__(self, base):
        self.base = base
        self.started = threading.Event()
        self.release = threading.Event()
        self.calls = 0

    def __getattr__(self, name):
        return getattr(self.base, name)

    def respond(self, instruction, summary=None):
        self.calls += 1
        if self.calls == 1:
            self.started.set()
            self.release.wait(10)
            return Reply("The stale answer that must never be spoken.", SECRETARY)
        return self.base.respond(instruction, summary)


def eval_talk_over_during_generation(tries: int = 5) -> EvalResult:
    """Talking over the device while it composes must drop the stale answer, not speak it."""
    ok = 0
    for _ in range(tries):
        cfg = eval_cfg()
        brain = _SlowBrain(RulesBrain())
        session = Session(cfg, brain=brain, metrics=Metrics(cfg.log_path), mode="after")
        first: list[dict] = []
        worker = threading.Thread(target=lambda: first.extend(
            session.on_transcript("Red Water, summarise the meeting")))
        worker.start()
        if not brain.started.wait(5):
            continue
        try:
            second = session.on_transcript("what about the budget instead?")
        finally:
            brain.release.set()
            worker.join(10)
        dropped = not any(e.get("type") == "speak" for e in first)
        answered = any(e.get("type") == "speak" for e in second)
        stopped = any(e.get("type") == "stop" for e in second)
        ok += 1 if (dropped and answered and stopped) else 0
    pct = round(100 * ok / tries, 1)
    return EvalResult("talk_over_during_generation", pct, "%", "== 100%", ok == tries,
                      f"{ok}/{tries} cut-ins dropped the stale answer, stopped, and answered")


# (transcript, should the turn end here) - the judgement the endpoint window rests on
ENDPOINT_CASES = [
    ("what did we decide", True),
    ("who owns the deck", True),
    ("remind me to", False),
    ("the follow up goes to Ana and", False),
    ("can you pass me the", False),
    ("note that the budget moved to", False),
    ("the follow up goes to Ana two", False),
    ("Red Water", False),
    ("", False),
    ("summarise the last ten minutes", True),
]


def eval_endpoint_judgement() -> EvalResult:
    from redwater.endpoint import looks_complete

    hits = 0
    misses = []
    for text, want in ENDPOINT_CASES:
        got = looks_complete(text, wake_phrase="red water")
        if got == want:
            hits += 1
        else:
            misses.append(f"{text!r} -> {got}, wanted {want}")
    pct = round(100 * hits / len(ENDPOINT_CASES), 1)
    return EvalResult("endpoint_judgement", pct, "%", "== 100%", hits == len(ENDPOINT_CASES),
                      "; ".join(misses) or "every labelled tail judged as labelled")


# ---------------------------------------------------------------- ceiling behaviour
# What the page does when the paid answers run out is a promise, not a nicety: the turn is
# still answered from the built-in rules and the browser's voice, and the sentence says so.
# Only the audio ceiling refuses, because recognition is the one cost with no free path.
CEILING_TURN = "Red Water, follow up for Ana to send the deck"


class _Recorder:
    """Stands in for the app behind the limiter: records every turn that reached it."""

    def __init__(self):
        self.turns: list[dict] = []

    async def __call__(self, scope, receive, send):
        while True:
            message = await receive()
            if message.get("type") != "websocket.receive":
                return
            self.turns.append(json.loads(message["text"]))


def _drive_limiter(limiter, frames):
    """Feed frames through the limiter and return (turns the app saw, frames sent back)."""
    import asyncio

    app = _Recorder()
    limiter.app = app
    sent: list[dict] = []
    queue = list(frames)

    async def send(message):
        sent.append(json.loads(message["text"]))

    async def receive():
        if queue:
            return {"type": "websocket.receive", "text": json.dumps(queue.pop(0))}
        return {"type": "websocket.disconnect"}

    scope = {"type": "websocket", "client": ("203.0.113.7", 4444)}
    asyncio.run(limiter(scope, receive=receive, send=send))
    return app.turns, sent


def eval_ceiling_free_path() -> EvalResult:
    from redwater.basicauth import TurnLimit

    now = [1000.0]
    limiter = TurnLimit(None, turns=2, window_s=3600.0, clock=lambda: now[0], audio_s=0.0, daily=0)
    turns, sent = _drive_limiter(limiter, [{"type": "text", "text": CEILING_TURN}] * 3)
    notices = [f for f in sent if f.get("type") == "limited"]
    checks = {
        # the third turn is over the ceiling and still reaches the app
        "answered_over_ceiling": len(turns) == 3,
        "marked_free": len(turns) == 3 and turns[-1].get("free") is True,
        "one_notice": len(notices) == 1,
        "names_free_path": bool(notices) and "built-in rules" in notices[0]["text"]
                            and "browser's voice" in notices[0]["text"],
        # the old sentence asked a reviewer to come back later, which is what it must not do
        "no_come_back_later": bool(notices) and "come back" not in notices[0]["text"].lower()
                               and "try again" not in notices[0]["text"].lower(),
        "paid_turns_unmarked": all("free" not in t for t in turns[:2]),
    }
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("ceiling_free_path", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


def eval_audio_ceiling_is_honest() -> EvalResult:
    """Over the audio ceiling the microphone pauses and the sentence says typing still works."""
    from redwater.basicauth import TurnLimit

    pcm = base64.b64encode(b"\x00\x00" * 16000).decode()      # one second at 16 kHz mono
    limiter = TurnLimit(None, turns=0, window_s=3600.0, audio_s=2.0, daily=0)
    turns, sent = _drive_limiter(limiter, [{"type": "audio", "pcm": pcm}] * 3)
    notices = [f for f in sent if f.get("type") == "limited"]
    checks = {
        "paused_after_budget": len(notices) == 1,
        "refuses_rather_than_pretends": bool(notices) and notices[0].get("free") is False,
        "says_typing_works": bool(notices) and "typing still works" in notices[0]["text"],
        # the refused frame is replaced by a noop, so count audio frames rather than messages
        "two_seconds_admitted": sum(1 for t in turns if t.get("type") == "audio") == 2,
    }
    pct = round(100 * sum(checks.values()) / len(checks), 1)
    return EvalResult("audio_ceiling_is_honest", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}={'ok' if v else 'MISSING'}" for k, v in checks.items()))


def eval_rejected_proposal_writes_nothing() -> EvalResult:
    """The product's whole claim: nothing happens until somebody says yes.

    permission_flow covers propose, approve, undo. This covers the other two ways a proposal
    can end - turned down, and never answered - because both must leave the list untouched.
    """
    cfg = eval_cfg()
    outcomes = {}
    for ending in ("reject", "ignore"):
        session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
        out = session.on_transcript("Red Water, follow up for Ana to send the deck")
        proposal = next((e for e in out if e["type"] == "tool_proposal"), None)
        if proposal is None:
            return EvalResult("rejected_proposal_writes_nothing", 0.0, "%", "== 100%", False,
                              f"no proposal offered for {ending}")
        if ending == "reject":
            session.on_reject(proposal["action"]["id"])
        outcomes[ending] = session.tools.tasks == []
    pct = round(100 * sum(outcomes.values()) / len(outcomes), 1)
    return EvalResult("rejected_proposal_writes_nothing", pct, "%", "== 100%", pct == 100,
                      ", ".join(f"{k}_wrote_nothing={'ok' if v else 'MISSING'}"
                                for k, v in outcomes.items()))


def eval_code_mixed_turns() -> EvalResult:
    """Every turn in three languages, scored on the outcome, with the transcript logged.

    `intent_and_arguments` is English only, and the room this device is sold for is not.
    Each row in `logs/evals/code-mixed.json` carries the sentence, the exact transcript
    the session handed the brain, the rewrite the language layer produced, the outcome
    and - when it missed - which of transcript, language or reasoning failed. A row
    without that column cannot be diagnosed, so a run without it fails here.
    """
    from evals.code_mixed import detail, run

    rows, payload = run()
    ok = sum(1 for r in rows if r["ok"])
    columns = all({"consumed", "translated", "error_class"} <= set(r) for r in rows)
    # a row with a transcript and no rewrite is a row that cannot say whether the
    # sentence was understood; the column is part of the deliverable, not decoration
    applied = all(bool(r["translated"]) for r in rows if r["consumed"])
    consistent = all((r["error_class"] == "none") == bool(r["ok"]) for r in rows)
    passed = ok == len(rows) and columns and applied and consistent
    return EvalResult("code_mixed_task_success", round(100 * ok / len(rows), 1), "%",
                      "== 100%", passed, detail(payload))


from evals.behaviour import EVALS as BEHAVIOUR_EVALS  # noqa: E402  (needs the names above)

EVALS = (eval_wake_precision, eval_wake_set_recall, eval_off_name_false_wakes,
         eval_mention_false_wakes, eval_persona_routing,
         eval_persona_button_changes_the_answer, eval_wake_phrase_is_the_configured_one,
         eval_spoken_text_has_no_markup,
         eval_interruptions, eval_reconnects,
         eval_summary, eval_summary_invents_nothing, eval_permission_flow, eval_intent_replies,
         eval_talk_over_during_generation, eval_endpoint_judgement,
         eval_ceiling_free_path, eval_audio_ceiling_is_honest,
         eval_rejected_proposal_writes_nothing, eval_code_mixed_turns) + BEHAVIOUR_EVALS


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="evals.run", description=__doc__)
    ap.add_argument("--offline", action="store_true", help="no network (this is the only mode)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.time()
    results = [fn() for fn in EVALS]
    ok = all(r.passed for r in results)

    payload = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "ok": ok,
               "duration_s": round(time.time() - t0, 2),
               "results": [r.__dict__ for r in results]}
    out = Path(EVAL_LOG_DIR)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"evals-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n")

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{'eval':<26}{'value':>10}  {'threshold':<10} result")
        for r in results:
            print(f"{r.name:<26}{r.value:>9}{r.unit:<2}  {r.threshold:<10} "
                  f"{'pass' if r.passed else 'FAIL'}  {r.detail}")
        print(f"\n{'all evals pass' if ok else 'EVALS FAILED'} in {payload['duration_s']}s -> {path}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
