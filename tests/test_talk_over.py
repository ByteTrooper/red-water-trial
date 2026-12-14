"""Talking over the device while it is still composing has to stop the answer.

On the live page on 15 Dec, saying something while the device was thinking left it
silent: the sentence was ignored as "not called", and the answer the model had been
composing was then spoken over the user. The server runs each turn in a worker thread
(`asyncio.to_thread` in redwater/server.py), so "thinking" is a real window, not a
theoretical one. This test reproduces that shape with a brain that blocks until the test
lets it go.
"""
from __future__ import annotations

import threading

from redwater import personas
from redwater.brain import Reply, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import LISTENING, SPEAKING, THINKING, Session


class SlowBrain(RulesBrain):
    """The first question is answered only when the test opens the gate."""

    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()
        self.questions: list[str] = []

    def respond(self, instruction, summary=None):
        self.questions.append(instruction)
        if len(self.questions) == 1:
            self.started.set()
            assert self.release.wait(10), "the first turn was never released"
            return Reply("The stale answer that must never be spoken.", personas.SECRETARY)
        return super().respond(instruction, summary)


def _session(tmp_path, brain):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=brain, metrics=Metrics(cfg.log_path), mode="after")


def test_a_cut_in_while_thinking_drops_the_answer_and_answers_the_user(tmp_path):
    brain = SlowBrain()
    session = _session(tmp_path, brain)

    first: list[dict] = []
    worker = threading.Thread(target=lambda: first.extend(
        session.on_transcript("Red Water, summarise the meeting")))
    worker.start()
    assert brain.started.wait(5), "the first turn never started"
    assert session.state == THINKING

    try:
        second = session.on_transcript("what about the budget instead?")
    finally:                                   # never leave the worker blocked on a failure
        brain.release.set()
        worker.join(10)

    assert not worker.is_alive()
    assert any(e["type"] == "stop" for e in second), "the cut-in has to stop the answer"
    assert any(e["type"] == "speak" for e in second), "and it has to answer the new sentence"
    assert [e["type"] for e in first].count("speak") == 0, "the stale answer was spoken anyway"
    assert any(e["type"] == "dropped" for e in first)
    assert "stale answer" not in " ".join(e.get("text", "") for e in second)
    assert brain.questions == ["summarise the meeting", "what about the budget instead?"]
    assert session.state == SPEAKING


def test_a_cut_in_while_thinking_by_name_only_just_stops(tmp_path):
    """Called by name with nothing after it: stop, stay awake, wait for the question."""
    brain = SlowBrain()
    session = _session(tmp_path, brain)

    worker = threading.Thread(target=session.on_transcript, args=("Red Water, summarise",))
    worker.start()
    assert brain.started.wait(5)
    try:
        out = session.on_transcript("Red Water.")
    finally:
        brain.release.set()
        worker.join(10)

    assert any(e["type"] == "stop" for e in out)
    assert any(e["type"] == "wake" for e in out)
    assert not any(e["type"] == "speak" for e in out)
    assert session.state == LISTENING


def test_the_session_does_not_stop_answering_after_a_dropped_turn(tmp_path):
    """The generation counter must not leave the next ordinary turn unable to speak."""
    brain = SlowBrain()
    session = _session(tmp_path, brain)
    worker = threading.Thread(target=session.on_transcript, args=("Red Water, summarise",))
    worker.start()
    assert brain.started.wait(5)
    try:
        session.on_transcript("what about the budget instead?")
    finally:
        brain.release.set()
        worker.join(10)

    session.on_speech_done()
    out = session.on_transcript("Red Water, who owns the deck?")
    assert any(e["type"] == "speak" for e in out)
    assert session.state == SPEAKING
