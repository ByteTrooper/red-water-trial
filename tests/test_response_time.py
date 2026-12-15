"""Response time: the row the device page shows and evidence.md quotes.

It is defined as the speech end to the first sound out, measured by the page's own clock.
Two things can go wrong quietly: measuring from the wrong instant, and measuring the same
turn twice when a second chunk of audio arrives. Both would move a number a reviewer reads.
"""
from __future__ import annotations

import json

import pytest

from redwater.brain import RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def test_it_is_measured_from_the_speech_end_to_the_first_audio(session):
    session.on_speech_end(1000.0)
    events = session.on_first_audio(1400.0)
    assert [e["type"] for e in events] == ["response_measured"]
    assert events[0]["response_ms"] == pytest.approx(400.0, abs=0.1)

    rows = [json.loads(line) for line in session.metrics.path.read_text().splitlines() if line]
    measured = [r for r in rows if r.get("response_ms") is not None]
    assert measured and measured[-1]["response_ms"] == pytest.approx(400.0, abs=0.1)
    assert "speech end 1000ms" in measured[-1]["note"] and "first audio 1400ms" in measured[-1]["note"]


def test_a_second_chunk_of_audio_does_not_measure_the_same_turn_again(session):
    session.on_speech_end(1000.0)
    session.on_first_audio(1400.0)
    assert session.on_first_audio(1500.0) == [], "one turn is one response time"


def test_audio_with_no_speech_end_before_it_measures_nothing(session):
    assert session.on_first_audio(1400.0) == []
    rows = ([json.loads(line) for line in session.metrics.path.read_text().splitlines() if line]
            if session.metrics.path.exists() else [])
    assert not [r for r in rows if r.get("response_ms") is not None]
