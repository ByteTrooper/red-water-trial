"""The tools the model can call: what they refuse, and that they never take a turn down.

This module had no tests at all, and it is the one place a language model gets to run
code. The cases that matter are the refusals (a name it was not given, arguments that do
not fit, arithmetic that is not arithmetic) and the guarantee that a broken tool comes
back as a recorded failure rather than an exception in the middle of a reply.
"""
import pytest

from redwater import assistant_tools as at


def registry(**kw):
    return at.build_registry(**kw)


def test_arithmetic_is_exact_and_reads_like_a_person_wrote_it():
    assert at.calculate("17/100*4800") == "816"
    assert at.calculate("2 x 3") == "6"
    assert at.calculate("1,200 + 300") == "1500"
    assert at.calculate("round(2.345, 2)") == "2.35"
    assert at.calculate("sqrt(9)") == "3"


def test_arithmetic_refuses_anything_that_is_not_arithmetic():
    for bad in ("__import__('os').system('rm -rf /')", "open('/etc/passwd')", "x + 1",
                "9" * (at.MAX_EXPRESSION + 1), "2**10000", ""):
        with pytest.raises(at.ToolError):
            at.calculate(bad)


def test_an_unknown_tool_is_a_recorded_refusal_not_a_crash():
    r = registry()
    entry = r.call("delete_everything", {"path": "/"})
    assert entry.ok is False and "no such tool" in entry.result
    assert r.calls[-1] is entry, "the refusal is in the audit log"


def test_a_known_tool_under_another_name_still_works():
    r = registry()
    assert r.call("calc", {"expression": "6*7"}).result == "42"
    assert r.call("clock", {}).ok is True


def test_bad_arguments_are_reported_with_the_reason():
    r = registry()
    entry = r.call("calculator", {"wrong": "1+1"})
    assert entry.ok is False and "bad arguments" in entry.result


def test_a_tool_that_raises_never_reaches_the_session():
    def explode(**_):
        raise RuntimeError("the network went away")

    r = registry(notes=explode)
    entry = r.call("meeting_notes", {})
    assert entry.ok is False and "the network went away" in entry.result


def test_an_empty_meeting_says_so_instead_of_inventing_notes():
    r = registry()
    assert "Nothing captured yet" in r.call("meeting_notes", {}).result
    assert "Nothing worth summarising" in r.call("summarise_meeting", {}).result


def test_the_proposal_tool_only_proposes():
    made = {}

    def propose(title="", owner=""):
        made.update(title=title, owner=owner)
        return {"summary": f"Proposed follow-up: {title}"}

    r = registry(propose=propose)
    entry = r.call("propose_followup", {"title": "send the deck", "owner": "Ana"})
    assert entry.ok is True
    assert made == {"title": "send the deck", "owner": "Ana"}
    assert entry.result.startswith("Proposed follow-up")


def test_the_proposal_tool_is_absent_when_nothing_can_approve_it():
    assert "propose_followup" not in registry().names()


def test_every_tool_describes_itself_to_the_model():
    r = registry(propose=lambda **_: {"summary": "x"})
    schemas = r.schemas()
    assert len(schemas) == len(r.names())
    for schema in schemas:
        fn = schema["function"]
        assert fn["name"] and fn["description"], fn
        assert fn["parameters"]["type"] == "object"
