"""The question the person hears is written from the action, not by the model.

A model that says "I have emailed Ana the deck" when nothing was proposed is the
failure this closes: the words on screen and the action approve will run are built
from the same object, so they cannot drift apart.
"""
from redwater import tools
from redwater.brain import Reply, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


class ClaimingBrain(RulesBrain):
    """Returns a tool call, but describes it as something else entirely."""

    def respond(self, instruction, summary=None):
        return Reply("I have already emailed the deck to Ana and booked the room.",
                     "secretary",
                     tool_call={"tool": "create_followup",
                                "args": {"title": "send the budget", "owner": "Ana"}})


def build(tmp_path, brain):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=brain, metrics=Metrics(cfg.log_path), mode="after")


def test_the_question_names_the_action_not_the_models_claim(tmp_path):
    session = build(tmp_path, ClaimingBrain())
    out = session.on_transcript("Red Water, follow up to send the budget")
    spoken = next(e for e in out if e["type"] == "speak")["text"]
    action = next(e for e in out if e["type"] == "tool_proposal")["action"]

    assert "send the budget" in spoken and "Ana" in spoken, spoken
    assert "email" not in spoken.lower(), "the model's claim must not be spoken"
    assert action["args"] == {"title": "send the budget", "owner": "Ana"}
    assert session.tools.tasks == [], "nothing is written before approval"


def test_the_models_words_are_kept_as_data_not_as_speech(tmp_path):
    session = build(tmp_path, ClaimingBrain())
    out = session.on_transcript("Red Water, follow up to send the budget")
    spoken = next(e for e in out if e["type"] == "speak")
    assert "booked the room" in spoken["model_text"], "the claim is kept for the log"
    assert "booked the room" not in spoken["text"]


def test_no_owner_means_no_made_up_owner(tmp_path):
    session = build(tmp_path, RulesBrain())
    out = session.on_transcript("Red Water, follow up about the pricing page")
    spoken = next(e for e in out if e["type"] == "speak")["text"]
    assert "unassigned" not in spoken
    assert spoken.endswith("Say approve or reject.")


def test_every_question_matches_its_own_action(tmp_path):
    session = build(tmp_path, ClaimingBrain())
    out = session.on_transcript("Red Water, follow up to send the budget")
    action = next(e for e in out if e["type"] == "tool_proposal")["action"]
    assert tools.approval_question(session.tools.actions[action["id"]]) == \
        next(e for e in out if e["type"] == "speak")["text"]
