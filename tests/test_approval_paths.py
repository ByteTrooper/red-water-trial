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


class _ToolCallingBrain:
    """A model that answers by calling the propose tool, the way the hosted one does."""

    def __init__(self, session_box: list):
        self.box = session_box
        self.turns = []
        self.heard = []

    def observe(self, speaker, text, t=0.0):
        self.turns.append((speaker, text))

    def respond(self, instruction, summary=None):
        from redwater.brain import Reply

        session = self.box[0]
        call = session.registry.call("propose_followup",
                                  {"title": "send the deck", "owner": "Ana"})
        return Reply(text="Sure, I've proposed a follow-up for Ana. Let me know if you want it.",
                     soul="secretary", used="hosted", provider="groq",
                     tools=[call.as_dict()])


def test_a_proposal_the_model_makes_through_its_tool_still_asks(tmp_path):
    """The model calling the propose tool must produce the same approve/reject step.

    The hosted model sometimes answers by calling the tool instead of writing a proposal
    in its text. Clearing the proposal slot after the model ran threw that proposal away:
    the page heard "I've proposed a follow-up" and showed no Approve button, so a task the
    person never saw could be approved later. Asking is the whole product.
    """
    from redwater.metrics import Metrics

    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    box: list = []
    session = Session(cfg, brain=_ToolCallingBrain(box), metrics=Metrics(cfg.log_path), mode="after")
    box.append(session)
    session.on_speech_done()
    out = session.on_transcript("Red Water, ask Ana to send the deck before Thursday.")

    kinds = types(out)
    assert "tool_proposal" in kinds, f"no approval step was offered: {kinds}"
    action = next(e["action"] for e in out if e["type"] == "tool_proposal")
    assert action["summary"].lower().startswith("proposed") or "send the deck" in action["summary"]
    spoken = next(e["text"] for e in out if e["type"] == "speak")
    assert "say approve or reject" in spoken.lower(), spoken
    assert "let me know if you want it" not in spoken.lower(), "the model's own words must not stand in for the question"
    assert session.tools.tasks == [], "nothing may be written before the person approves"
