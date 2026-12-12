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
REQUEST = re.compile(
    r"^(?:what|when|how|where|who|why|did|are|can|could|would|please|stop|start|pause|"
    r"set|show|give|tell|list|recap|summari[sz]e|remind|follow|undo|mark)\b", re.I)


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
                before = re.sub(r"\b(?:hey|hi|hello|ok|okay)[, ]*$", "", before, flags=re.I)
                # A misheard greeting needs a second cue to distinguish narration.
                tail = transcript[last.end():]
                lead = normalize(before)
                request = tail.lstrip(" ,:;-")
                if (lead in {"he", "hay", "ay", "a", "pay", "they"}
                        and (REQUEST.match(request) or (tail.startswith(",") and "?" in tail))):
                    before = ""
                if before.strip() and before.rstrip()[-1] not in ".?!,;:":
                    continue
                return before.strip(" ,:;-"), tail.strip(" ,.:;-")
        return None

    def check(self, transcript: str) -> tuple[bool, str]:
        return (True, "name") if self.partition(transcript) is not None else (False, "quiet")

    def strip_wake(self, transcript: str) -> str:
        parts = self.partition(transcript)
        return " ".join(filter(None, parts)) if parts is not None else transcript.strip()
