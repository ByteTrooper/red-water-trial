"""Code-mixed instructions: Hinglish and Tenglish read as the English they carry.

The room this device is sold for does not speak one language per sentence. "Ana ko
deck bhejne ke liye follow up karo" is a follow-up with an owner and a task in it,
and so is "Ana ki deck pampinchu ani follow up chey". The rules brain matches
English keywords, so before this module both sentences reached it intact and it
answered "I heard you" - the device was deaf in the room it was built for, on the
free path, which is the path the demo falls back to when a key runs out.

This is a lexicon, not a translator. It recognises the instruction shapes a meeting
actually produces - a follow-up, a reminder, a task for somebody, the four questions
the summary answers, and the two the pm answers - and rewrites them into the English
the rules already understand. Anything it does not recognise is returned unchanged:
an unknown sentence is passed through, never guessed at, so the worst case is the
behaviour before this module existed.

Deliberately not covered:

* approval and undo words. "Theek hai" and "sare" are said in a meeting constantly,
  and a mis-heard one must never approve or undo an action. Those words stay English.
* Devanagari and Telugu script. Speech recognisers can return them; the wake gate and
  the rules both work on Latin text, and transliterating them properly is a model, not
  a lexicon. The limit is written down in docs/LIMITS.md.
"""
from __future__ import annotations

import re

# Distinctive words only: "do", "ki" and "ka" are English or shared, so they would
# label an English sentence as code-mixed.
HI_MARKERS = frozenset({
    "karo", "karna", "karne", "kijiye", "kariye", "karwa", "mujhe", "yaad", "dila",
    "dilao", "dilana", "bhejne", "bhejna", "bhejo", "bhej", "baare", "mein", "lagao",
    "banao", "banado", "humne", "kaha", "abhi", "pichle", "paas", "kis", "hai", "kya",
    "aur", "ek", "nahi", "kal", "parso", "aaj",
})
TE_MARKERS = frozenset({
    "chey", "cheyandi", "cheyyi", "cheyali", "pampinchu", "pampadu", "pampandi",
    "gurthu", "pettu", "gurinchi", "evari", "dagara", "undi", "ivvu", "manam",
    "chesam", "enti", "rendu", "mariyu", "nenu", "ippude", "cheppanu", "repu",
    "ivvala", "ellundi", "gata", "dasi", "nimishala", "ani",
})

ARTICLES = frozenset({
    "the", "a", "an", "my", "our", "your", "their", "his", "her",
    "this", "that", "these", "those", "some", "any",
})

WHEN = {
    "kal": "tomorrow", "aaj": "today", "parso": "day after tomorrow",
    "agle hafte": "next week",
    "repu": "tomorrow", "ivvala": "today", "ellundi": "day after tomorrow",
}


def language_of(text: str) -> str:
    """Which language a sentence is written in, by its distinctive words."""
    words = re.findall(r"[a-z']+", (text or "").lower())
    hi = sum(1 for w in words if w in HI_MARKERS)
    te = sum(1 for w in words if w in TE_MARKERS)
    if hi == 0 and te == 0:
        return "en"
    if hi == te:
        return "mixed"
    return "hi" if hi > te else "te"


def _noun(text: str) -> str:
    """A bare object becomes a noun phrase: "deck" -> "the deck"."""
    t = " ".join((text or "").split()).strip(" .,;:")
    if not t:
        return t
    first = t.split()[0].lower()
    if first in ARTICLES or first.isdigit():
        return t
    return f"the {t}"


def _when(word: str | None) -> str:
    return f" {WHEN[word.lower()]}" if word and word.lower() in WHEN else ""


def _rule(pattern: str):
    return re.compile(pattern, re.I)


# Ordered: the more specific shape first, because "task pettu" and "gurthu chey" both
# contain a verb that a looser rule would take.
RULES = [
    # ---- Hinglish: actions ------------------------------------------------
    (_rule(r"(?P<owner>[A-Za-z][A-Za-z'\-]*)\s+ko\s+(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+"
           r"(?:bhejne|bhejna|bhejo|bhej)\s+(?:ke\s+)?(?:liye\s+)?follow[\- ]?up\s+"
           r"(?:karo|kar\s*do|karna|kijiye|kariye|kar)\b"),
     lambda m: f"follow up for {m.group('owner')} to send {_noun(m.group('obj'))}"),
    (_rule(r"mujhe\s+(?:(?P<when>kal|aaj|parso|agle\s+hafte)\s+)?"
           r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+ko\s+(?P<verb>[A-Za-z]+)\s+"
           r"(?:karne|karna|kar)\s*(?:ke\s+liye\s*)?yaad\s+(?:dila\w*|dilana)\b"),
     lambda m: (f"remind me to {m.group('verb')} {_noun(m.group('obj'))}"
                f"{_when(m.group('when'))}")),
    (_rule(r"(?P<owner>[A-Za-z][A-Za-z'\-]*)\s+ke\s+liye\s+"
           r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+(?P<verb>[A-Za-z]+)\s+"
           r"(?:karne|karna)\s+(?:ka\s+)?task\s+(?:banao|bana\s*do|banado|bana)\b"),
     lambda m: f"task for {m.group('owner')} to {m.group('verb')} {_noun(m.group('obj'))}"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+ke\s+baare\s+mein\s+follow[\- ]?up\s+"
           r"(?:karo|kar\s*do|karna|kijiye|kar)\b"),
     lambda m: f"follow up about {_noun(m.group('obj'))}"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+(?P<verb>[A-Za-z]+)\s+karne\s+ke\s+liye\s+"
           r"reminder\s+(?:lagao|lagado|set\s+karo|banao|bana\s*do)\b"),
     lambda m: f"reminder to {m.group('verb')} {_noun(m.group('obj'))}"),

    # ---- Hinglish: questions ---------------------------------------------
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+kis\s+ke\s+paas\s+hai\b"),
     lambda m: f"who owns {_noun(m.group('obj'))}"),
    (_rule(r"\b(?:humne\s+)?kya\s+decide\s+kiya\b"),
     lambda m: "what did we decide"),
    (_rule(r"\bpichle\s+das\s+minute\s+ka\s+summary\s+do\b"),
     lambda m: "summarise the last ten minutes"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+delay\s+karne\s+ka\s+risk\s+kya\s+hai\b"),
     lambda m: f"what is the risk of delaying {_noun(m.group('obj'))}"),
    (_rule(r"\brisk\s+kya\s+hai\b"), lambda m: "what is the risk"),
    (_rule(r"\bdo\s+options\s+aur\s+(?:ek\s+)?recommendation\s+do\b"),
     lambda m: "give me two options with a recommendation"),
    (_rule(r"\bmaine\s+abhi\s+kya\s+kaha\b"), lambda m: "what did I just say"),
    (_rule(r"\bsummary\s+do\b"), lambda m: "summarise the meeting"),

    # ---- Tenglish: actions ------------------------------------------------
    (_rule(r"(?P<owner>[A-Za-z][A-Za-z'\-]*)\s+ki\s+(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+"
           r"pamp(?:inchu|inchi|adu|andi|u)\s+(?:ani\s+)?follow[\- ]?up\s+"
           r"(?:chey|cheyandi|cheyyi|cheya)\b"),
     lambda m: f"follow up for {m.group('owner')} to send {_noun(m.group('obj'))}"),
    (_rule(r"(?:(?P<when>repu|ivvala|ellundi)\s+)?"
           r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+ki\s+(?P<verb>[A-Za-z]+)\s+cheyali\s+ani\s+"
           r"gurthu\s+chey\b"),
     lambda m: (f"remind me to {m.group('verb')} {_noun(m.group('obj'))}"
                f"{_when(m.group('when'))}")),
    (_rule(r"(?P<owner>[A-Za-z][A-Za-z'\-]*)\s+ki\s+(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+"
           r"(?P<verb>[A-Za-z]+)\s+cheyali\s+ani\s+task\s+pettu\b"),
     lambda m: f"task for {m.group('owner')} to {m.group('verb')} {_noun(m.group('obj'))}"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+gurinchi\s+follow[\- ]?up\s+"
           r"(?:chey|cheyandi|cheyyi)\b"),
     lambda m: f"follow up about {_noun(m.group('obj'))}"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+(?P<verb>[A-Za-z]+)\s+cheyali\s+ani\s+"
           r"reminder\s+pettu\b"),
     lambda m: f"reminder to {m.group('verb')} {_noun(m.group('obj'))}"),

    # ---- Tenglish: questions ---------------------------------------------
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+evari\s+dagara\s+undi\b"),
     lambda m: f"who owns {_noun(m.group('obj'))}"),
    (_rule(r"\b(?:manam\s+)?em\s+decide\s+chesam\b"), lambda m: "what did we decide"),
    (_rule(r"\bgata\s+dasi\s+nimishala\s+summary\s+ivvu\b"),
     lambda m: "summarise the last ten minutes"),
    (_rule(r"(?P<obj>[A-Za-z][A-Za-z' \-]*?)\s+delay\s+risk\s+enti\b"),
     lambda m: f"what is the risk of delaying {_noun(m.group('obj'))}"),
    (_rule(r"\brisk\s+enti\b"), lambda m: "what is the risk"),
    (_rule(r"\brendu\s+options\s+(?:mariyu|and)\s+recommendation\s+ivvu\b"),
     lambda m: "give me two options with a recommendation"),
    (_rule(r"\bnenu\s+ippude\s+em\s+cheppanu\b"), lambda m: "what did I just say"),
    (_rule(r"\bsummary\s+ivvu\b"), lambda m: "summarise the meeting"),
]


def to_english(text: str) -> str:
    """The English an instruction carries, or the instruction unchanged.

    One rule, applied once: a second pass would let a rewrite feed the next pattern,
    and then the output would depend on rule order in a way nobody could read.
    """
    if not text or not text.strip():
        return text
    for pattern, rewrite in RULES:
        match = pattern.search(text)
        if not match:
            continue
        replaced = text[:match.start()] + rewrite(match) + text[match.end():]
        return re.sub(r"\s+", " ", replaced).strip(" ,;:")
    return text
