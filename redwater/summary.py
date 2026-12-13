"""A short meeting summary, built from what was actually said.

Deterministic on purpose: a summary that cannot be traced to a sentence in the
transcript is worse than no summary in a meeting product. The LLM path is optional
and, when used, is asked to cite line numbers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DECISION_CUES = ("we decided", "we'll go with", "we will go with", "let's go with",
                 "agreed", "decision is", "we're going with", "final call", "we settled on")
ACTION = re.compile(r"\b(?:will|i'll|we'll|needs? to|follow up|send|share|owns?|assigned to)\b", re.I)
DECISION = re.compile(r"\b(?:" + "|".join(map(re.escape, DECISION_CUES)) + r")\b", re.I)
QUESTION = re.compile(r"^(?:who|what|where|how|why|when|which|(?:can|could|did|do|have|should|would|will|are) (?:we|you|they)|is it)\b", re.I)
NEGATED = re.compile(r"\b(?:never|not|haven't|hasn't|didn't|weren't)\s+(?:agreed|decided)\b", re.I)
DENIAL = re.compile(r"\b(?:not|never|no longer|won't|can't|don't|didn't|hasn't|haven't|isn't|wasn't)\b", re.I)
RISK = re.compile(r"\b(?:risk|blocked|delay|waiting on|concern|issue)\b", re.I)


def category(text: str) -> str:
    text = text.replace("’", "'")
    if text.endswith("?") or QUESTION.match(text):
        return "Open questions"
    if DECISION.search(text) and not NEGATED.search(text) and text.lower() != "agreed":
        return "Decisions"
    if ACTION.search(text) and not DENIAL.search(text):
        return "Follow-ups"
    if RISK.search(text):
        return "Risks & blockers"
    return "Other notes"


@dataclass
class Turn:
    speaker: str
    text: str
    t: float = 0.0


@dataclass
class Summary:
    decisions: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)

    def render(self, max_lines: int = 8) -> str:
        out = []
        if self.decisions:
            out.append("Decided: " + "; ".join(self.decisions[:3]))
        if self.actions:
            out.append("Actions: " + "; ".join(self.actions[:3]))
        if self.open_questions:
            out.append("Open: " + "; ".join(self.open_questions[:2]))
        if not out and self.topics:
            out.append("Talked about: " + ", ".join(self.topics[:4]))
        return " ".join(out[:max_lines]) or "Nothing worth summarising yet."


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" .")


def summarise(turns: list[Turn]) -> Summary:
    s = Summary()
    for t in turns:
        for sent in re.split(r"(?<=[.!?])\s+", t.text):
            text = _clean(sent)
            if not text:
                continue
            line = f"{t.speaker}: {text}"
            kind = category(text)
            if kind == "Open questions":
                s.open_questions.append(line)
            elif kind == "Decisions":
                s.decisions.append(line)
            elif kind == "Follow-ups":
                s.actions.append(line)
        for word in re.findall(r"\b[A-Za-z]{6,}\b", t.text):
            w = word.lower()
            if w not in s.topics and w not in ("really", "actually", "because", "should"):
                s.topics.append(w)
    # de-duplicate while keeping order
    for name in ("decisions", "actions", "open_questions", "topics"):
        seen, uniq = set(), []
        for item in getattr(s, name):
            if item not in seen:
                seen.add(item)
                uniq.append(item)
        setattr(s, name, uniq)
    return s


def meeting_notes(turns: list[Turn]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for turn in turns:
        for sentence in re.split(r"(?<=[.!?])\s+", turn.text):
            line = _clean(sentence)
            if not line or line.casefold() in {"approve", "approved", "reject", "cancel", "undo", "undo that"}:
                continue
            lines = groups.setdefault(category(line), [])
            if line not in lines:
                lines.append(line)
    return groups
