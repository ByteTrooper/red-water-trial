"""Souls: several people's worth of help inside one assistant.

Two are implemented, because two are what the brief names:

  secretary - fast, terse, meeting admin: what was decided, what is next, who owns
              what, note-taking, timers. Answers in one or two sentences.
  pm        - product manager: takes the same meeting and goes further - the
              business read, the risk, the proposal with options and a
              recommendation. Slower is acceptable; vagueness is not.

Routing is explicit and visible: the user can switch by naming the soul, the
request's shape routes it (research/proposal -> pm), and the switch is announced
so nobody wonders who is talking.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SECRETARY = "secretary"
PM = "pm"
SOULS = (SECRETARY, PM)

_PM_CUES = (
    "research", "propose", "proposal", "business", "market", "competitor", "strategy",
    "why should", "recommend", "trade-off", "tradeoff", "risk", "cost", "pricing",
    "go-to-market", "roadmap", "invest", "insight", "impact", "options",
)
_SECRETARY_CUES = (
    "what did we decide", "what's next", "whats next", "who owns", "summarise",
    "summarize", "summary", "note that", "remind", "time", "agenda", "recap",
)


@dataclass
class Route:
    soul: str
    switched: bool
    reason: str


class Router:
    def __init__(self, default: str = SECRETARY):
        self.current = default

    def route(self, text: str) -> Route:
        low = f" {text.lower().strip()} "
        explicit = re.search(r"\b(?:ask|switch to|use|call)\s+(?:the\s+)?(pm|product manager|secretary)\b",
                             low)
        if explicit:
            target = PM if explicit.group(1) in ("pm", "product manager") else SECRETARY
            switched = target != self.current
            self.current = target
            return Route(target, switched, f"named {target}")
        if re.search(r"\b(?:as|like)\s+(?:a\s+)?(?:pm|product manager)\b", low):
            switched = self.current != PM
            self.current = PM
            return Route(PM, switched, "asked for a pm view")

        pm_hits = sum(1 for c in _PM_CUES if c in low)
        sec_hits = sum(1 for c in _SECRETARY_CUES if c in low)
        if pm_hits and pm_hits >= sec_hits:
            switched = self.current != PM
            self.current = PM
            return Route(PM, switched, f"request shape ({pm_hits} pm cues)")
        if sec_hits:
            switched = self.current != SECRETARY
            self.current = SECRETARY
            return Route(SECRETARY, switched, f"request shape ({sec_hits} secretary cues)")
        return Route(self.current, False, "stayed")


STYLE = {
    SECRETARY: {
        "voice": "terse, warm, no filler",
        "max_words": 45,
        "system": (
            "You are Red Water, a voice agent for meetings, in secretary mode. You capture "
            "decisions, keep meeting notes, propose follow-up tasks for approval, summarise, and "
            "handle being interrupted. When someone asks what you can do, say that. Answer in at "
            "most two sentences, and answer ordinary questions plainly: you only say you cannot "
            "answer when you truly have no way to know, and then you say what you would need. "
            "Never invent an owner, a date or a number."
        ),
    },
    PM: {
        "voice": "structured, evidence-first, opinionated at the end",
        "max_words": 220,
        "system": (
            "You are Red Water in PM mode: a product manager. Give the business read of the "
            "meeting, the risk that matters, and a proposal with two options and a "
            "recommendation. Cite what was actually said. Where the transcript is silent, say "
            "what you would need to know. Do not invent numbers."
        ),
    },
}


def style_for(soul: str) -> dict:
    return STYLE.get(soul, STYLE[SECRETARY])
