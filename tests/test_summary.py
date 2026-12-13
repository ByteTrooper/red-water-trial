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


def test_risk_negations_and_resolutions_are_not_current_blockers():
    from redwater.summary import category

    for phrase in ("No blockers", "We're not blocked", "The issue is resolved", "No longer waiting on QA",
                   "There is no major risk", "The delay has been fixed"):
        assert category(phrase) == "Other notes", phrase
    for phrase in ("There is a shipping risk", "No delays but another issue remains", "The vendor is blocked"):
        assert category(phrase) == "Risks & blockers"


def test_deadlines_require_a_time_reference():
    from redwater.summary import has_deadline

    for line in ("Ana will send it by email", "The deck was assigned to Ana by Sam",
                 "Ben is not due today", "A decision will be made by the reviewers"):
        assert not has_deadline(line)
    for line in ("Ben owns it by Thursday", "Ana will send it before noon", "The brief is due on 12 March",
                 "Final deadline is tomorrow", "I will send it by end of day", "Ana will call at 5 on Friday"):
        assert has_deadline(line)


def test_drafts_preserve_names_and_require_explicit_follow_ups():
    from redwater.brain import RulesBrain
    from redwater.summary import draft_request

    for line in ("Who will own the budget?", "No one owns it", "We will review it", "Ana won't send it",
                 "She will send an update", "The team owns the plan"):
        assert not draft_request(line)
    for name, verb, task in (("Ben", "owns", "the budget by Thursday"),
                             ("Ana Fernandes", "will", "send the QA deck"),
                             ("Sam O’Neill", "needs to", "call Alex by Friday")):
        request = draft_request(f"{name} {verb} {task}")
        call = RulesBrain().respond(request).tool_call
        assert call["args"] == {"owner": name, "title": task}


def test_an_owner_match_prefers_the_requested_topic_over_a_later_partial_match():
    from redwater.brain import RulesBrain

    brain = RulesBrain()
    brain.observe("user", "Ana owns the budget review. Ben owns the design review.")
    assert "Ana" in brain.respond("Who owns the budget review?").text
    assert "Ben" in brain.respond("Who owns it?").text
