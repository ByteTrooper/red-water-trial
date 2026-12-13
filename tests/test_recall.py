"""The session has to hold what the person said, and a fallback has to say so."""

import pytest

from redwater.brain import ChatBrain, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def _say(session, text):
    events = session.on_transcript(text)
    spoken = [e["text"] for e in events if e["type"] == "speak"]
    session.on_first_audio(40.0)
    for _ in range(20):
        if session.state != "speaking":
            break
        session.on_speech_done(100.0)
    return spoken[0] if spoken else ""


def test_a_detail_survives_three_turns_and_comes_back(session):
    assert _say(session, "Red Water, the gate code is 4417")
    _say(session, "Red Water, we decided to ship on Friday")
    _say(session, "Red Water, what did we decide?")
    answer = _say(session, "Red Water, what was the gate code?")
    assert "4417" in answer, answer


def test_recall_before_anything_was_said_is_honest(session):
    answer = _say(session, "Red Water, what did I just say?")
    assert "Nothing yet" in answer, answer


def test_a_model_failure_is_named_in_the_reply(tmp_path):
    class Broken(ChatBrain):
        engine = "hosted"

        def _call(self, system, user, max_tokens):
            raise RuntimeError("connection reset")

    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    brain = Broken()
    reply = brain.respond("what did we decide?", None)
    assert reply.used == "rules"
    assert reply.engine == "hosted"
    assert reply.fallback
    assert "did not answer" in reply.text and reply.fallback in reply.text
    assert reply.info()["fallback_reason"] == reply.fallback
