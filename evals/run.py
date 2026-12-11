"""Offline evals - the gate `make check` uses.

Each eval has a threshold. A change that makes the product worse fails the build,
which is the point: an agent cannot "finish" by making the numbers look better.
No microphone, no keys, no network: these run anywhere in about two seconds.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from redwater.brain import RulesBrain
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
    cfg = eval_cfg()
    rp = Replay(cfg, scenario="eval-wake")
    idle = rp.idle(IDLE_TALK)
    woke = 0
    for text in WAKE_UTTERANCES:
        rp.session.state = "idle"
        evs = rp.session.on_transcript(text, t_ms=rp.now)
        woke += sum(1 for e in evs if e.get("type") == "wake")
    total = len(IDLE_TALK) + len(WAKE_UTTERANCES)
    correct = (len(IDLE_TALK) - idle["false_wakes"]) + woke
    return EvalResult("wake_precision", round(100 * correct / total, 1), "%", "== 100%",
                      correct == total,
                      f"{idle['false_wakes']} false wakes on {len(IDLE_TALK)} idle lines, "
                      f"{woke}/{len(WAKE_UTTERANCES)} wake lines recognised")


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


EVALS = (eval_wake_precision, eval_persona_routing, eval_interruptions, eval_reconnects,
         eval_summary, eval_permission_flow)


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
