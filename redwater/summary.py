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
RISK = re.compile(r"\b(?:risks?|block(?:ed|ers?|ing)|delays?|delayed|waiting on|concerns?|issues?)\b", re.I)
RESOLVED = re.compile(
    r"\b(?:no(?: longer)?|without|not|never|isn't|aren't|isnt|cleared|resolved|fixed|removed)"
    r"(?: (?:an?|the|any|more|known|other|longer|current|big|new|open|major|real|still)){0,3} "
    r"(?:risks?|block\w*|delay\w*|waiting on|concerns?|issues?)\b|"
    r"\b(?:risks?|blockers?|delays?|concerns?|issues?)(?: (?:is|are|has been|have been|now))* "
    r"(?:cleared|resolved|fixed|removed|gone|closed)\b", re.I)
CALENDAR = (
    r"(?:mon|tue(?:s)?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?|"
    r"jan(?:uary)?|feb(?:ruary)?|march|april|may|june|july|august|sept(?:ember)?|"
    r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"today|tonight|tomorrow|midnight|noon|eod|cob|end of (?:the )?(?:day|week|month|quarter)|"
    r"(?:this|next) (?:morning|afternoon|evening|week|month|quarter)|\d{1,4}(?:st|nd|rd|th|am|pm)?"
)
DEADLINE = re.compile(
    rf"\b(?:(?:by|before|on|due(?: (?:on|by))?|deadline(?: is)?) (?:next |this )?(?:{CALENDAR})|"
    r"today|tonight|tomorrow|(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b", re.I)
NAMED_TASK = re.compile(r"^([^\W\d_][\w’'\-]*(?: [^\W\d_][\w’'\-]*){0,2}) (will|owns|needs to) (.+)$", re.I)


def has_deadline(text: str) -> bool:
    phrase = text.replace("’", "'")
    return bool(DEADLINE.search(phrase) and not DENIAL.search(phrase))


def draft_request(line: str) -> str | None:
    """Only offer drafts for explicit owner statements. Keep the source wording."""
    match = NAMED_TASK.match(line)
    if not match or category(line) != "Follow-ups":
        return None
    owner, verb, task = match.groups()
    if owner.split()[0].lower() in {"i", "you", "we", "they", "he", "she", "it", "this", "the", "that"}:
        return None
    if not all(word[0].isupper() for word in owner.split()):
        return None
    joiner = ": " if verb.lower() == "owns" else " to "
    request = f"Red Water, follow up for {owner}{joiner}{task}."
    return request if len(request) <= 600 else None


def category(text: str) -> str:
    text = text.replace("’", "'")
    if text.endswith("?") or QUESTION.match(text):
        return "Open questions"
    if DECISION.search(text) and not NEGATED.search(text) and text.lower() != "agreed":
        return "Decisions"
    if RISK.search(RESOLVED.sub("", text)):
        return "Risks & blockers"
    if not DENIAL.search(text) and (ACTION.search(text) or (
            re.search(r"\b(?:due|deadline)\b", text, re.I) and has_deadline(text))):
        return "Follow-ups"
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
    risks: list[str] = field(default_factory=list)

    def render(self, max_lines: int = 8) -> str:
        out = []
        if self.decisions:
            out.append("Decided: " + "; ".join(self.decisions[-3:]))
        if self.actions:
            out.append("Actions: " + "; ".join(self.actions[-3:]))
        if self.risks:
            out.append("Blockers: " + "; ".join(self.risks[-2:]))
        if self.open_questions:
            out.append("Open: " + "; ".join(self.open_questions[-2:]))
        if not out and self.topics:
            out.append("Talked about: " + ", ".join(self.topics[:4]))
        return " ".join(out[:max_lines]) or "Nothing worth summarising yet."


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" .")


def summarise(turns: list[Turn]) -> Summary:
    s = Summary()
    seen_topics = set()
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
            elif kind == "Risks & blockers":
                s.risks.append(line)
            elif kind == "Follow-ups":
                s.actions.append(line)
        for word in re.findall(r"\b[A-Za-z]{6,}\b", t.text):
            w = word.lower()
            if w not in seen_topics and w not in ("really", "actually", "because", "should"):
                seen_topics.add(w)
                s.topics.append(w)
    for name in ("decisions", "actions", "open_questions", "risks"):
        setattr(s, name, list(dict.fromkeys(getattr(s, name))))
    return s


def meeting_notes(turns: list[Turn]) -> dict[str, list[str]]:
    groups: dict[str, dict[str, None]] = {}
    for turn in turns:
        for sentence in re.split(r"(?<=[.!?])\s+", turn.text):
            line = _clean(sentence)
            if not line or line.casefold() in {"approve", "approved", "reject", "cancel", "undo", "undo that"}:
                continue
            groups.setdefault(category(line), {})[line] = None
    return {kind: list(lines) for kind, lines in groups.items()}
