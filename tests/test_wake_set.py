"""The shapes of a call, and the shapes that only look like one.

"Speaks only when called" is two claims, and they pull against each other: recall is
easy to raise by waking on more, and silence is easy to get by waking on nothing. These
tests hold both sides of that line at the places it actually broke - a greeting in front
of the name, a bare question mark after it, and the name inside somebody else's sentence.
"""
from __future__ import annotations

import pytest

from evals.wake_set import MENTION, OFF_NAME, WAKE
from redwater.wake import WakeGate


@pytest.fixture()
def gate():
    return WakeGate()


@pytest.mark.parametrize("line", [
    "Red Water?",
    "hey, red water?",
    "so red water, where did we land on pricing",
    "morning red water, what is on today",
    "oi red water, who is doing the deck",
    "and red water, summarise that",
    "right, red water, what is next",
])
def test_a_greeting_or_filler_in_front_of_the_name_is_still_a_call(gate, line):
    assert gate.check(line)[0] is True, line


@pytest.mark.parametrize("line", [
    "I told Ana that red water is late",
    "if red water asks, tell them Friday",
    "does red water work on the Pi",
    "the deck says red water, and the room agreed",
    "we should ask red water about that later",
    "I read that red water only speaks when called",
])
def test_a_clause_in_front_of_the_name_is_not_a_call(gate, line):
    assert gate.check(line)[0] is False, line


def test_the_question_mark_is_punctuation_not_an_instruction(gate):
    """Bare "red water" woke it while "Red Water?" did not: the same call, one keystroke apart."""
    assert gate.check("red water")[0] is True
    assert gate.check("Red Water?")[0] is True


def test_the_sets_are_big_enough_and_have_no_repeats():
    for lines, floor in ((WAKE, 30), (OFF_NAME, 30), (MENTION, 20)):
        assert len(lines) >= floor, (len(lines), floor)
        assert len(set(lines)) == len(lines), "a repeated line is not extra coverage"


def test_every_call_wakes_and_no_other_line_does(gate):
    missed = [line for line in WAKE if not gate.check(line)[0]]
    wrongly_woken = [line for line in OFF_NAME + MENTION if gate.check(line)[0]]
    assert not missed, f"calls it ignored: {missed}"
    assert not wrongly_woken, f"woken without being called: {wrongly_woken}"
