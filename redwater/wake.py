"""The wake gate: the device may speak only when called.

Two triggers, and nothing else:
  * the wake phrase, said clearly enough to survive ASR errors
  * the button

Everything else - room chatter, the meeting, the device's own name in someone
else's sentence - must not wake it. This module is deliberately small and
testable because "stays quiet otherwise" is a claim the trial measures.
"""
from __future__ import annotations

import re
import unicodedata

from redwater import language

DEFAULT_PHRASES = ("red water", "redwater", "hey red water", "ok red water", "hi red water")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(s: str) -> list[str]:
    return normalize(s).split()


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# short words get no free edit (that is how "fed water" woke it); these are the
# spellings a recogniser really produces for them
HEARD_AS = {
    "red": {"read", "redd"}, "water": {"wader", "waters", "watter"},
    "redwater": {"readwater", "reddwater", "redwader", "redwaters", "redwatter"},
    "ok": {"okay"}, "hey": {"hay"}, "hi": {"high"},
}
# what may sit in front of the name and still leave a call: a greeting or a filler,
# never a clause
LEAD_IN = (r"(?:hey|hi|hello|ok|okay|so|and|well|right|now|morning|afternoon|evening|"
           r"oi|yo|um|er|ah)")
REQUEST = re.compile(
    r"^(?:what|when|how|where|who|why|did|are|can|could|would|please|stop|start|pause|"
    r"set|show|give|tell|list|recap|summari[sz]e|remind|follow|undo|mark)\b", re.I)
# A name with no comma after it is only a call when an instruction follows. Without
# this, any sentence that happens to open with the name woke the device: "Red Water
# pricing page needs work" and "Red Water is a project name" were both read as a call
# plus an instruction.
IMPERATIVE = re.compile(
    r"^(?:note|take|add|make|put|check|send|draft|write|open|run|turn|switch|ask|"
    r"book|move|record|capture|read|repeat|answer|wait|be|do|don't|never|always)\b", re.I)


def _dist(w: str, p: str) -> int:
    if w == p:
        return 0
    if w in HEARD_AS.get(p, ()):
        return 1
    # Free edits would also match "red waiter" and "red later".
    return 9 if p in HEARD_AS or len(p) <= 3 else _levenshtein(w, p)


class WakeGate:
    """Decides if a transcript may wake the device.

    ASR is lossy, so the phrase match is tolerant on the *name* tokens and strict
    on adjacency: "red water" or "redwater" must appear as consecutive words,
    with a small edit budget on each token. A sentence that merely contains the
    word "water" does not wake it.
    """

    def __init__(self, phrases: tuple[str, ...] = DEFAULT_PHRASES, max_token_edits: int = 1):
        self.phrases = [_tokens(p) for p in phrases if _tokens(p)]
        if ["red", "water"] in self.phrases and ["redwater"] not in self.phrases:
            self.phrases.append(["redwater"])
        self.max_edits = max_token_edits

    def partition(self, transcript: str) -> tuple[str, str] | None:
        """Keep meeting speech before a call separate from the instruction after it."""
        tokens = list(re.finditer(r"[^\W_]+", transcript))
        words = [normalize(t.group()) for t in tokens]
        for i, token in enumerate(tokens):
            for phrase in self.phrases:
                count = len(phrase)
                if i + count > len(words):
                    continue
                last = tokens[i + count - 1]
                if re.search(r"[.?!]", transcript[token.start():last.end()]):
                    continue
                if sum(_dist(w, p) for w, p in zip(words[i:i + count], phrase)) > self.max_edits:
                    continue
                before = transcript[:token.start()]
                # A greeting or a filler in front of the name is still a call: people say
                # "so, red water" and "morning red water" as readily as "hey red water".
                # The list stays closed, because a name with real words in front of it is
                # somebody talking about the device, not to it.
                before = re.sub(rf"\b{LEAD_IN}[, ]*$", "", before, flags=re.I)
                tail = transcript[last.end():]
                # "Red Water's notes" is the name used as a possessive, not a call.
                if re.match(r"['\u2019]s?\b", tail):
                    continue
                lead = normalize(before)
                request = tail.lstrip(" ,:;-")
                if (lead in {"he", "hay", "ay", "a", "pay", "they"}
                        and (REQUEST.match(request) or (tail.startswith(",") and "?" in tail))):
                    before = ""
                lead_text = before.strip()
                rest = tail.strip(" ,.:;-")
                # "Red Water?" is a call: a bare question mark after the name is punctuation,
                # not an instruction the gate can insist on. The instruction itself keeps its
                # punctuation, because the brain reads the sentence it was given.
                bare = rest.strip("?!")
                if lead_text and before.rstrip()[-1] not in ".?!,;:":
                    continue
                # The name with nothing after it, at the end of somebody's sentence, is a
                # mention: "I said, Red Water." A real call is either alone or followed by
                # something to do.
                if lead_text and not rest:
                    continue
                # No comma after the name means the words after it have to be a request,
                # otherwise it is a sentence about the device rather than one to it. A
                # code-mixed instruction is a request too: "Red Water Ana ko deck bhejne
                # ke liye follow up karo" has no English cue word in it, and refusing it
                # made the device deaf to the room it is sold for.
                if (bare and not re.match(r"^[,:;-]", tail.strip())
                        and not (REQUEST.match(rest) or IMPERATIVE.match(rest))
                        and language.to_english(rest) == rest):
                    continue
                return lead_text.strip(" ,:;-"), rest
        return None

    def check(self, transcript: str) -> tuple[bool, str]:
        return (True, "name") if self.partition(transcript) is not None else (False, "quiet")

    def strip_wake(self, transcript: str) -> str:
        parts = self.partition(transcript)
        return " ".join(filter(None, parts)) if parts is not None else transcript.strip()
