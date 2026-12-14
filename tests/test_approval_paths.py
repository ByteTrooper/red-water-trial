"""The permission path, at the edges where it can quietly write the wrong thing.

The happy path is covered elsewhere. These are the cases a reviewer asks about
because they are the ones that make an approval meaningless: approving twice,
approving something that was never proposed, undoing something that was rejected,
and being interrupted halfway through the exchange.
"""
import pytest

from redwater.brain import RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.replay import speech_burst
from redwater.session import INTERRUPTED, Session


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def types(events):
    return [e["type"] for e in events]


def propose(session):
    session.on_speech_done()          # the page reports the end of the previous reply
    session.brain.observe("Ana", "Ben will send the budget by Friday.")
    out = session.on_transcript("Red Water, follow up to send the budget")
    return next(e["action"] for e in out if e["type"] == "tool_proposal")


def test_approving_twice_writes_one_task_and_says_so(session):
    action = propose(session)
    assert session.tools.tasks == [], "a proposal must not write anything"
    session.on_approve(action["id"])
    assert len(session.tools.tasks) == 1

    again = session.on_approve(action["id"])
    assert "error" in types(again)
    assert "speak" not in types(again), "a refused approval must not claim it did something"
    assert len(session.tools.tasks) == 1


def test_approving_something_that_was_never_proposed_writes_nothing(session):
    out = session.on_approve("a999")
    assert "error" in types(out)
    assert session.tools.tasks == []


def test_undo_of_a_rejected_action_is_refused_and_changes_nothing(session):
    action = propose(session)
    session.on_reject(action["id"])
    out = session.on_undo(action["id"])
    assert "error" in types(out)
    assert session.tools.tasks == []


def test_undo_twice_does_not_take_something_else_with_it(session):
    first = propose(session)
    session.on_approve(first["id"])
    second = propose(session)
    session.on_approve(second["id"])
    assert len(session.tools.tasks) == 2

    session.on_undo(second["id"])
    assert len(session.tools.tasks) == 1
    again = session.on_undo(second["id"])
    assert "error" in types(again)
    assert len(session.tools.tasks) == 1, "the second undo must not remove the other task"


def test_a_cut_in_with_a_proposal_waiting_executes_nothing(session):
    action = propose(session)
    assert session.state == "speaking"
    for chunk in [speech_burst(16000, 20, 0.3)] * 6:
        session.on_frame(chunk, playing=True, t_ms=100)
    assert session.state == INTERRUPTED

    out = session.on_transcript("what did we decide about the budget?")
    assert "tool_result" not in types(out)
    assert session.tools.tasks == [], "talking over it must never approve the pending action"
    done = session.on_approve(action["id"])
    assert "tool_result" in types(done) and len(session.tools.tasks) == 1


def test_a_second_proposal_gets_its_own_id_and_only_it_is_written(session):
    first = propose(session)
    session.on_reject(first["id"])
    second = propose(session)
    assert second["id"] != first["id"]
    session.on_approve(second["id"])
    assert len(session.tools.tasks) == 1
