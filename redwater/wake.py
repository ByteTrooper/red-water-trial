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
HEARD_AS = {"red": {"read", "redd"}, "ok": {"okay"}, "hey": {"hay"}, "hi": {"high"}}


def _dist(w: str, p: str) -> int:
    if w == p:
        return 0
    if w in HEARD_AS.get(p, ()):
        return 1
    return 9 if len(p) <= 3 else _levenshtein(w, p)


class WakeGate:
    """Decides if a transcript may wake the device.

    ASR is lossy, so the phrase match is tolerant on the *name* tokens and strict
    on adjacency: "red water" or "redwater" must appear as consecutive words,
    with a small edit budget on each token. A sentence that merely contains the
    word "water" does not wake it.
    """

    def __init__(self, phrases: tuple[str, ...] = DEFAULT_PHRASES, max_token_edits: int = 1):
        self.phrases = [p for p in phrases]
        self.max_edits = max_token_edits

    def _matches_phrase(self, words: list[str], phrase: str) -> bool:
        pt = _tokens(phrase)
        n = len(pt)
        if n == 0 or len(words) < n:
            return False
        for i in range(len(words) - n + 1):
            window = words[i : i + n]
            if n == 1 and window[0][:2] != pt[0][:2]:  # one-word form: no swapped first letter
                continue
            # one edit across the whole phrase, so "read later" (two edits) stays quiet
            if sum(_dist(w, p) for w, p in zip(window, pt)) <= self.max_edits:
                return True
        # collapsed form: "redwater"
        if n == 2:
            joined = pt[0] + pt[1]
            if any(w.startswith(("red", "read")) and _levenshtein(w, joined) <= self.max_edits
                   for w in words):
                return True
        return False

    def check(self, transcript: str) -> tuple[bool, str]:
        words = _tokens(transcript)
        for phrase in self.phrases:
            if self._matches_phrase(words, phrase):
                return True, "name"
        return False, "quiet"

    def strip_wake(self, transcript: str) -> str:
        """Return the instruction without the wake phrase, for the brain."""
        text = transcript.strip()
        for phrase in self.phrases:
            pattern = r"(?i)\b" + r"\s*".join(map(re.escape, phrase.split())) + r"\b[,:]?\s*"
            text = re.sub(pattern, "", text, count=1)
        return text.strip(" ,.:;-")
