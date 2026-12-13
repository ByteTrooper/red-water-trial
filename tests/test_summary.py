"""A summary must be traceable to a sentence that was actually said."""
from redwater.summary import Turn, summarise

TURNS = [
    Turn("Ana", "We decided to ship the narrow slice on Friday."),
    Turn("Sam", "I will send the numbers to Ana tonight."),
    Turn("Ana", "Do we still need the second vendor?"),
]


def test_finds_the_decision():
    s = summarise(TURNS)
    assert s.decisions and "narrow slice" in s.decisions[0]
    assert s.decisions[0].startswith("Ana:")


def test_finds_the_action():
    s = summarise(TURNS)
    assert any("send the numbers" in a for a in s.actions)


def test_finds_the_open_question():
    s = summarise(TURNS)
    assert any("second vendor" in q for q in s.open_questions)


def test_renders_in_one_breath():
    text = summarise(TURNS).render()
    assert "Decided" in text and len(text) < 400


def test_empty_meeting_says_so():
    assert "Nothing" in summarise([]).render()


def test_no_decisions_in_negations_bare_agreement_or_questions():
    s = summarise([Turn("Ana", "Have we decided yet? We never agreed. Agreed. We disagreed.")])
    assert not s.decisions
    assert len(s.open_questions) == 1


def test_notes_and_voice_agree_on_unpunctuated_questions_and_negations():
    from redwater.summary import meeting_notes

    turns = [Turn("Sam", "Have we decided yet. Ben won’t send the deck. We agreed to ship Friday. "
                         "Ana owns the demo. We are blocked. Approve. Ana owns the demo.")]
    notes = meeting_notes(turns)
    spoken = summarise(turns)
    assert notes["Decisions"] == ["We agreed to ship Friday"]
    assert notes["Follow-ups"] == ["Ana owns the demo"]
    assert notes["Open questions"] == ["Have we decided yet"]
    assert notes["Risks & blockers"] == ["We are blocked"]
    assert notes["Other notes"] == ["Ben won’t send the deck"]
    assert spoken.actions == ["Sam: Ana owns the demo"]
    assert spoken.decisions == ["Sam: We agreed to ship Friday"]
