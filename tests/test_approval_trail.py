"""A proposal keeps the sentence that caused it.

A permission you cannot explain is not much of a permission. The action carries the
instruction that produced it, so the page, the log and anyone reading the metrics can
see why the device asked instead of taking a modal's word for it.
"""
import pytest

from redwater.brain import RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def test_the_proposal_carries_the_sentence_that_caused_it(session):
    out = session.on_transcript("Red Water, follow up for Ana to send the deck")
    action = next(e["action"] for e in out if e["type"] == "tool_proposal")
    assert action["source"] == "follow up for Ana to send the deck"
    assert session.tools.actions[action["id"]].source == action["source"]


def test_the_trail_survives_approval_and_undo(session):
    out = session.on_transcript("Red Water, follow up for Ana to send the deck")
    action = next(e["action"] for e in out if e["type"] == "tool_proposal")
    session.on_approve(action["id"])
    approved = session.tools.actions[action["id"]]
    assert approved.source == "follow up for Ana to send the deck"
    assert [h["state"] for h in approved.history] == ["proposed", "approved", "executed"]
    session.on_undo(action["id"])
    assert approved.source == "follow up for Ana to send the deck"
    assert approved.history[-1]["state"] == "undone"


def test_an_action_proposed_without_a_sentence_has_an_empty_trail(session):
    action = session.tools.propose("create_followup", title="send the deck")
    assert action.source == ""
    assert action.as_dict()["source"] == ""
