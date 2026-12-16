"""The free path has to read the room the device is sold for.

The rules brain is what answers when no key is configured, and the room speaks
Hinglish and Tenglish as readily as English. Each test here names the version of the
code that gets it wrong: a lexicon that rewrites English, a rewrite that guesses at a
sentence it does not know, a gate that hears a code-mixed mention as a call, and a
score that cannot say whether the sentence or the reasoning failed.
"""
from __future__ import annotations

import pytest

from evals.code_mixed import Case, classify, run, run_case
from redwater.brain import RulesBrain
from redwater.language import language_of, to_english
from redwater.wake import WakeGate

# (what the room says, what it means) - the shapes a meeting actually produces.
MEANINGS = [
    ("Ana ko deck bhejne ke liye follow up karo", "follow up for Ana to send the deck"),
    ("mujhe kal vendor ko call karne ke liye yaad dila",
     "remind me to call the vendor tomorrow"),
    ("Ramesh ke liye deck review karne ka task banao",
     "task for Ramesh to review the deck"),
    ("pricing page ke baare mein follow up karo", "follow up about the pricing page"),
    ("invoice chase karne ke liye reminder lagao", "reminder to chase the invoice"),
    ("deck kis ke paas hai", "who owns the deck"),
    ("humne kya decide kiya", "what did we decide"),
    ("pichle das minute ka summary do", "summarise the last ten minutes"),
    ("launch delay karne ka risk kya hai", "what is the risk of delaying the launch"),
    ("do options aur ek recommendation do", "give me two options with a recommendation"),
    ("maine abhi kya kaha", "what did I just say"),
    ("Ana ki deck pampinchu ani follow up chey", "follow up for Ana to send the deck"),
    ("repu vendor ki call cheyali ani gurthu chey",
     "remind me to call the vendor tomorrow"),
    ("Ramesh ki deck review cheyali ani task pettu", "task for Ramesh to review the deck"),
    ("pricing page gurinchi follow up chey", "follow up about the pricing page"),
    ("invoice chase cheyali ani reminder pettu", "reminder to chase the invoice"),
    ("deck evari dagara undi", "who owns the deck"),
    ("manam em decide chesam", "what did we decide"),
    ("gata dasi nimishala summary ivvu", "summarise the last ten minutes"),
    ("launch delay risk enti", "what is the risk of delaying the launch"),
    ("rendu options mariyu recommendation ivvu",
     "give me two options with a recommendation"),
    ("nenu ippude em cheppanu", "what did I just say"),
]


@pytest.mark.parametrize("said,english", MEANINGS)
def test_a_code_mixed_instruction_is_read_as_the_english_it_carries(said, english):
    assert to_english(said) == english


ENGLISH = [
    "follow up for Ana to send the deck",
    "remind me to call the vendor tomorrow",
    "who owns the deck",
    "what did we decide",
    "summarise the last ten minutes",
    "what is the risk of delaying the launch",
]


@pytest.mark.parametrize("said", ENGLISH)
def test_an_english_instruction_is_never_rewritten(said):
    """The layer is a lexicon for what the rules cannot read, not a translator for
    everything: a rewrite of English would silently change what the rules act on."""
    assert to_english(said) == said


@pytest.mark.parametrize("said", [
    "kal lunch order karo",
    "meeting notes pampinchu",
    "budget kya hai",
    "client ki feedback ivvu",
])
def test_a_sentence_the_lexicon_does_not_know_is_passed_through(said):
    """Guessing is worse than passing it through: the sentence reaches the brain as the
    person said it, and the brain answers what it can instead of acting on a guess."""
    assert to_english(said) == said


def test_language_is_read_from_distinctive_words_only():
    """ "do" and "ki" are English or shared, so counting them would label an English
    sentence as code-mixed and route it through the wrong path."""
    assert language_of("do we need the deck") == "en"
    assert language_of("what did we decide") == "en"
    assert language_of("deck kis ke paas hai") == "hi"
    assert language_of("deck evari dagara undi") == "te"


def test_a_code_mixed_call_after_the_name_wakes_the_device():
    """Without a comma after the name the gate wants an English cue word in the tail,
    and a Hinglish instruction has none. That refusal made the device deaf to the room
    it is sold for."""
    gate = WakeGate()
    called = gate.check("Red Water Ana ko deck bhejne ke liye follow up karo")
    assert called == (True, "name")
    assert gate.partition("Red Water Ana ko deck bhejne ke liye follow up karo") == (
        "", "Ana ko deck bhejne ke liye follow up karo")


@pytest.mark.parametrize("line", [
    "red water late hai",
    "Ana ko bola tha red water kal aayega",
    "client ki red water gurinchi cheppanu",
    "red water enti anukuntunnaru",
])
def test_a_code_mixed_sentence_about_the_device_still_does_not_wake_it(line):
    """The same acceptance that lets a code-mixed instruction through must not turn a
    sentence about the device into a sentence to it."""
    assert WakeGate().check(line) == (False, "quiet")


def _case(lang: str, said: str) -> Case:
    return Case(lang, said, "answer", marker="Decided:")


def test_a_miss_is_classified_by_the_transcript_the_agent_read():
    english = _case("en", "what did we decide")
    hinglish = _case("hi", "budget kitna hai")
    assert classify(english, "what did we decide", ok=True) == "none"
    # the tail after the name was empty: the agent answered a sentence it never saw
    assert classify(english, "", ok=False) == "transcript"
    # half the sentence was lost on the way to the brain
    assert classify(hinglish, "budget", ok=False) == "transcript"
    # the words arrived intact, and the lexicon did not know them
    assert classify(hinglish, "budget kitna hai", ok=False) == "language"
    # readable English, wrong action
    assert classify(english, "what did we decide", ok=False) == "reasoning"


def test_every_turn_logs_the_transcript_beside_the_outcome():
    """The row is the deliverable: without the transcript column a miss is a number,
    not a bug report."""
    row = run_case(_case("hi", "Red Water, humne kya decide kiya"))
    assert row["consumed"] == "humne kya decide kiya"
    assert row["translated"] == "what did we decide"
    assert row["error_class"] == "none"
    assert row["ok"] is True


def test_the_log_is_written_and_covers_three_languages():
    rows, payload = run()
    assert {r["lang"] for r in rows} == {"en", "hi", "te"}
    assert all({"consumed", "translated", "error_class"} <= set(r) for r in rows)
    # the layer is applied to the code-mixed turns and to nothing else
    for row in rows:
        if row["lang"] == "en":
            assert row["translated"] == row["consumed"], row
        elif row["kind"] != "quiet":
            assert row["translated"] != row["consumed"], row


def test_recall_quotes_the_detail_and_not_the_question():
    """A code-mixed "what did I just say" does not match the English recall pattern, so
    the question itself stayed in the list and was quoted back as the answer."""
    brain = RulesBrain()
    brain.respond("note that the budget moved to Q1")
    reply = brain.respond("maine abhi kya kaha")
    assert "budget moved" in reply.text
    assert "kaha" not in reply.text
