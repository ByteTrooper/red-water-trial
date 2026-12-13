"""One action, approve and undo, on a mock tool."""
import pytest

from redwater.tools import EXECUTED, PROPOSED, REJECTED, UNDONE, MockTools


def test_nothing_is_written_before_approval():
    t = MockTools()
    a = t.propose("create_followup", title="send the deck", owner="Ana")
    assert a.state == PROPOSED
    assert t.tasks == []


def test_approve_writes_once_and_undo_restores_exactly():
    t = MockTools()
    t.tasks.append({"id": "t0", "title": "pre-existing", "owner": "Sam"})
    before = [dict(x) for x in t.tasks]
    a = t.propose("create_followup", title="send the deck", owner="Ana")
    t.approve(a.id)
    assert a.state == EXECUTED
    assert len(t.tasks) == 2
    t.undo(a.id)
    assert a.state == UNDONE
    assert t.tasks == before, "undo must restore the list, not just delete the new row"


def test_reject_writes_nothing_and_cannot_be_undone():
    t = MockTools()
    a = t.propose("create_followup", title="x")
    t.reject(a.id)
    assert a.state == REJECTED and t.tasks == []
    with pytest.raises(ValueError):
        t.undo(a.id)


def test_double_approve_is_refused():
    t = MockTools()
    a = t.propose("create_followup", title="x")
    t.approve(a.id)
    with pytest.raises(ValueError):
        t.approve(a.id)


def test_unknown_tool_and_missing_title_are_refused():
    t = MockTools()
    with pytest.raises(ValueError):
        t.propose("delete_everything", title="x")
    with pytest.raises(ValueError):
        t.propose("create_followup")


def test_the_owner_is_not_part_of_the_title():
    """'follow up for Ana to send the deck' must not produce a task called
    'ana to send the deck' owned by Ana."""
    from redwater.brain import RulesBrain

    reply = RulesBrain().respond("follow up for Ana to send the deck")
    assert reply.tool_call is not None
    assert reply.tool_call["args"]["title"].lower() == "send the deck"
    assert reply.tool_call["args"]["owner"] == "Ana"


def test_names_in_a_task_title_do_not_assign_ownership():
    from redwater.brain import RulesBrain

    for title in ("review QA with Ana", "book a room for Friday", "check the draft for Sam"):
        reply = RulesBrain().respond("Red Water, remind me to " + title)
        assert reply.tool_call["args"] == {"title": title, "owner": None}


def test_undo_neither_erases_later_tasks_nor_restores_removed_ones():
    tools = MockTools()
    first, second, third = [tools.propose("create_followup", title=name) for name in ("a", "b", "c")]
    tools.approve(first.id)
    tools.approve(second.id)
    tools.undo(first.id)
    assert [task["title"] for task in tools.tasks] == ["b"]
    tools.approve(third.id)
    assert len({task["id"] for task in tools.tasks}) == 2
    tools.undo(second.id)
    assert [task["title"] for task in tools.tasks] == ["c"]
