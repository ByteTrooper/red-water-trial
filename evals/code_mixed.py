"""Per-turn task success on code-mixed turns, with the transcript the agent read.

A meeting in Bengaluru does not speak one language per sentence. Somebody says
"Red Water, Ana ko deck bhejne ke liye follow up karo" and expects a follow-up on
screen; somebody else says "gata dasi nimishala summary ivvu" and expects the
summary. This scores every turn on the outcome the person asked for, in three
languages, and writes one row per turn with the exact transcript the session handed
the brain next to what came out of it.

That column is the point. A miss is only actionable if you can tell which of three
things went wrong:

  transcript  the sentence never reached the brain intact - the wake gate sliced it,
              or the tail after the name was empty. The agent answered a sentence it
              never saw.
  language    the brain got the sentence word for word, but the words are not
              English and the lexicon did not know them. It read, and did not
              understand.
  reasoning   the brain got readable English and chose the wrong action anyway.

A miss with no transcript column is a number. A miss with one is a bug report.

The turns go through the real `Session`, so the wake gate, the router, the rules
brain, the proposal path and the permission rule are all the ones the device runs.
Nothing here needs a key, a microphone or a network.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from evals.run import eval_cfg
from redwater.brain import RulesBrain
from redwater.language import language_of, to_english
from redwater.metrics import Metrics
from redwater.session import Session

LOG_DIR = os.environ.get("EVAL_LOG_DIR", "logs/evals")
LOG_PATH = f"{LOG_DIR}/code-mixed.json"

# Two meeting turns so the summary questions have something true to answer from.
ROOM = (
    "Ana: We decided to ship the narrow slice on Friday.",
    "Sam: I will send the numbers to Ana tonight.",
)
# A called turn whose content recall should quote back later.
RECALL_SETUP = "Red Water, note that the budget moved to Q1"

TOOL, ANSWER, PM, QUIET = "tool", "answer", "pm", "quiet"


@dataclass(frozen=True)
class Case:
    """One turn: what the room says, and the outcome the person asked for.

    `setup` lines are room speech observed before the turn; `said_before` are turns
    the device was called for, in order. `called` says whether this turn is addressed
    by name (the wake gate has to find it) or by the button (it does not).
    """
    lang: str
    said: str
    kind: str
    title: str | None = None
    owner: str | None = None
    marker: str | None = None
    setup: tuple[str, ...] = ROOM
    said_before: tuple[str, ...] = ()
    called: bool = True


def _tool(lang, said, title, owner=None, called=True):
    return Case(lang, said, TOOL, title=title, owner=owner, called=called)


def _answer(lang, said, marker, called=True, setup=ROOM, said_before=()):
    return Case(lang, said, ANSWER, marker=marker, called=called, setup=setup,
                said_before=said_before)


def _pm(lang, said, called=True):
    return Case(lang, said, PM, called=called)


CASES: tuple[Case, ...] = (
    # ---- English: the layer must be a no-op here ------------------------
    _tool("en", "Red Water, follow up for Ana to send the deck", "send the deck", "Ana"),
    _tool("en", "remind me to call the vendor tomorrow", "call the vendor tomorrow",
          called=False),
    _tool("en", "Red Water, task for Ramesh to review the deck", "review the deck", "Ramesh"),
    _tool("en", "follow up about the pricing page", "the pricing page", called=False),
    _answer("en", "Red Water, what did we decide", "Decided:"),
    _answer("en", "who owns the deck", "didn't hear an owner", called=False),
    _answer("en", "Red Water, summarise the last ten minutes", "Decided:"),
    _pm("en", "what is the risk of delaying the launch", called=False),
    _pm("en", "Red Water, give me two options with a recommendation"),
    _answer("en", "what did I just say", "budget moved", called=False, setup=(),
            said_before=(RECALL_SETUP,)),
    Case("en", "Red Water pricing page needs work", QUIET, setup=()),

    # ---- Hinglish --------------------------------------------------------
    _tool("hi", "Red Water, Ana ko deck bhejne ke liye follow up karo", "send the deck", "Ana"),
    _tool("hi", "mujhe kal vendor ko call karne ke liye yaad dila",
          "call the vendor tomorrow", called=False),
    _tool("hi", "Red Water, Ramesh ke liye deck review karne ka task banao",
          "review the deck", "Ramesh"),
    _tool("hi", "pricing page ke baare mein follow up karo", "the pricing page", called=False),
    _tool("hi", "Red Water, invoice chase karne ke liye reminder lagao", "chase the invoice"),
    _answer("hi", "Red Water, humne kya decide kiya", "Decided:"),
    _answer("hi", "deck kis ke paas hai", "didn't hear an owner", called=False),
    _answer("hi", "Red Water, pichle das minute ka summary do", "Decided:"),
    _pm("hi", "launch delay karne ka risk kya hai", called=False),
    _pm("hi", "Red Water, do options aur ek recommendation do"),
    _answer("hi", "maine abhi kya kaha", "budget moved", called=False, setup=(),
            said_before=(RECALL_SETUP,)),
    # A code-mixed sentence about the device is still a sentence about it: the gate
    # accepts a code-mixed instruction after the name, so it has to keep refusing the
    # ones that are not instructions.
    Case("hi", "red water late hai", QUIET, setup=()),
    Case("hi", "Ana ko bola tha red water kal aayega", QUIET, setup=()),

    # ---- Tenglish --------------------------------------------------------
    _tool("te", "Red Water, Ana ki deck pampinchu ani follow up chey", "send the deck", "Ana"),
    _tool("te", "repu vendor ki call cheyali ani gurthu chey",
          "call the vendor tomorrow", called=False),
    _tool("te", "Red Water, Ramesh ki deck review cheyali ani task pettu",
          "review the deck", "Ramesh"),
    _tool("te", "pricing page gurinchi follow up chey", "the pricing page", called=False),
    _tool("te", "Red Water, invoice chase cheyali ani reminder pettu", "chase the invoice"),
    _answer("te", "Red Water, manam em decide chesam", "Decided:"),
    _answer("te", "deck evari dagara undi", "didn't hear an owner", called=False),
    _answer("te", "Red Water, gata dasi nimishala summary ivvu", "Decided:"),
    _pm("te", "launch delay risk enti", called=False),
    _pm("te", "Red Water, rendu options mariyu recommendation ivvu"),
    _answer("te", "nenu ippude em cheppanu", "budget moved", called=False, setup=(),
            said_before=(RECALL_SETUP,)),
    Case("te", "red water enti anukuntunnaru", QUIET, setup=()),
    Case("te", "client ki red water gurinchi cheppanu", QUIET, setup=()),
)

STOP = frozenset({
    "red", "water", "the", "a", "an", "to", "for", "of", "and", "is", "it", "that",
    "this", "me", "i", "we", "my", "our", "you", "please", "can", "could",
})


def _content_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z']+", (text or "").lower()) if w not in STOP]


def _norm_title(text: str) -> str:
    """Titles compare without articles: "send deck" and "send the deck" are one task."""
    words = [w for w in re.findall(r"[a-z0-9']+", (text or "").lower())
             if w not in ("the", "a", "an")]
    return " ".join(words)


def classify(case: Case, consumed: str, ok: bool) -> str:
    """Which kind of miss this is, from the transcript the agent actually read."""
    if ok:
        return "none"
    said = _content_words(case.said)
    kept = set(_content_words(consumed))
    lost = [w for w in said if w not in kept]
    if not consumed.strip() or (said and len(lost) / len(said) > 0.34):
        return "transcript"
    if case.lang != "en" and language_of(consumed) != "en" and to_english(consumed) == consumed:
        return "language"
    return "reasoning"


def _turn(session: Session, text: str, called: bool) -> list[dict]:
    """One turn from a quiet room: the last reply finished, the room went quiet."""
    session.on_speech_done()
    session.on_idle_timeout()         # listening -> idle, the same call the server makes
    if called:
        events = session.on_transcript(text)
    else:
        session.on_button()
        events = session.on_transcript(text)
    session.on_speech_done()
    return events


def _room(session: Session, text: str) -> list[dict]:
    """Meeting speech: nobody called the device, and it must not answer."""
    session.on_speech_done()
    session.on_idle_timeout()
    events = session.on_transcript(text)
    session.on_speech_done()
    return events


def run_case(case: Case) -> dict:
    cfg = eval_cfg()
    session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
    for line in case.setup:
        _room(session, line)
    for line in case.said_before:
        _turn(session, line, called=True)
    events = _turn(session, case.said, called=case.called)

    consumed = next((e["text"] for e in events if e["type"] == "thinking"), "")
    proposal = next((e for e in events if e["type"] == "tool_proposal"), None)
    speech = [e["text"] for e in events if e["type"] == "speak"]
    woke = any(e["type"] == "wake" for e in events)

    got = {"woke": woke, "spoke": speech, "proposed": None}
    if proposal:
        args = proposal["action"]["args"]
        got["proposed"] = {"title": args.get("title"), "owner": args.get("owner")}

    if case.kind == TOOL:
        ok = bool(got["proposed"]
                  and _norm_title(got["proposed"]["title"]) == _norm_title(case.title)
                  and got["proposed"]["owner"] == case.owner
                  and session.tools.tasks == [])   # proposed, not executed
    elif case.kind == ANSWER:
        ok = (not got["proposed"] and bool(speech)
              and any(case.marker in s for s in speech))
    elif case.kind == PM:
        ok = (not got["proposed"]
              and any(s.startswith("Meeting read") for s in speech))
    else:  # QUIET: a sentence about the device must not wake it
        ok = not woke and not got["proposed"] and not speech

    return {
        "lang": case.lang,
        "said": case.said,
        "kind": case.kind,
        "expected": {"title": case.title, "owner": case.owner, "marker": case.marker},
        "consumed": consumed,
        "translated": to_english(consumed),
        "got": got,
        "ok": ok,
        "error_class": classify(case, consumed, ok),
    }


def run(cases: tuple[Case, ...] = CASES) -> tuple[list[dict], dict]:
    rows = [run_case(case) for case in cases]
    summary: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = summary.setdefault(row["lang"], {"ok": 0, "turns": 0})
        bucket["turns"] += 1
        bucket["ok"] += 1 if row["ok"] else 0
    classes: dict[str, int] = {}
    for row in rows:
        if not row["ok"]:
            classes[row["error_class"]] = classes.get(row["error_class"], 0) + 1
    payload = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "summary": summary,
               "miss_classes": classes, "rows": rows}
    out = Path(LOG_DIR)
    out.mkdir(parents=True, exist_ok=True)
    Path(LOG_PATH).write_text(json.dumps(payload, indent=2) + "\n")
    return rows, payload


def detail(payload: dict) -> str:
    parts = [f"{lang} {b['ok']}/{b['turns']}" for lang, b in sorted(payload["summary"].items())]
    misses = payload["miss_classes"]
    tail = ", ".join(f"{n} {k}" for k, n in sorted(misses.items())) or "no misses"
    return f"{', '.join(parts)}; {tail} -> {LOG_PATH}"
