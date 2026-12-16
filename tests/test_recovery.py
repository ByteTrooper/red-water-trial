"""A dropped socket picks the reply up where it stopped.

`test_drop_and_resume_keeps_the_utterance` checks that the conversation survives the
drop. It does not check what is said after the resume, and the failure that matters is
the one a user hears: the first sentence of the answer again, because the session kept
the whole reply and not the part that had not been spoken yet.
"""
from __future__ import annotations

from redwater.brain import Reply
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.personas import SECRETARY, Router
from redwater.session import Session


class _TwoSentence:
    """A brain whose answer is two sentences, so "the rest" is a real remainder."""

    def __init__(self):
        self.router = Router()
        self.turns = []

    def observe(self, speaker, text, t=0.0):
        pass

    def respond(self, instruction, summary=None):
        return Reply("First part of the answer. Second part of the answer.", SECRETARY)


def _session(tmp_path, brain=None) -> Session:
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=brain or _TwoSentence(), metrics=Metrics(cfg.log_path),
                   mode="after")


def test_a_drop_mid_reply_resumes_only_the_sentences_not_yet_spoken(tmp_path):
    session = _session(tmp_path)
    session.on_transcript("Red Water, summarise the meeting")
    assert session.pending.remaining == ["Second part of the answer."]

    session.on_drop()
    events = session.on_resume()

    spoken = [e["text"] for e in events if e["type"] == "speak"]
    assert spoken == ["Second part of the answer."]
    assert "First part" not in spoken[0], "the user heard the first sentence twice"


def test_a_drop_while_thinking_keeps_the_instruction_and_speaks_nothing(tmp_path):
    """The reply never existed, so there is nothing to resume and nothing to say. The
    instruction is kept so the session still knows what it was asked."""
    session = _session(tmp_path)
    session.state = "thinking"
    session.pending.instruction = "what did we decide"

    assert session.on_drop()[0]["type"] == "reconnecting"
    events = session.on_resume()

    assert not [e for e in events if e["type"] == "speak"]
    resumed = next(e for e in events if e["type"] == "resumed")
    assert resumed["restored"] is True
    assert session.pending.instruction == "what did we decide"


def test_a_drop_in_a_quiet_room_restores_nothing_and_claims_nothing(tmp_path):
    session = _session(tmp_path)
    session.state = "listening"

    session.on_drop()
    events = session.on_resume()

    assert not [e for e in events if e["type"] == "speak"]
    resumed = next(e for e in events if e["type"] == "resumed")
    assert resumed["restored"] is False
    assert session.state == "listening"
