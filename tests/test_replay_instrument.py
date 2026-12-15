"""The replay harness has to be able to report a failure.

The interruption and reconnect numbers quoted in evidence come from this harness, so the
danger is not that it breaks loudly - it is that it keeps reporting a clean score while the
behaviour underneath is gone. These tests break the behaviour on purpose and require the
harness to say so.
"""
from __future__ import annotations

import pytest

from redwater.config import Config
from redwater.replay import Replay
from redwater.session import Session


@pytest.fixture()
def replay(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Replay(cfg, scenario="test-instrument")


def test_a_detector_that_never_fires_scores_zero(monkeypatch, replay):
    monkeypatch.setattr(Session, "on_frame", lambda self, *a, **k: [])
    res = replay.interruption(5)
    assert res["handled"] == 0, "the harness reported a cut-in that never happened"
    assert res["detect_frames"] == []
    assert res["median_detect_ms"] is None


def test_a_resume_that_never_restores_scores_zero(monkeypatch, replay):
    monkeypatch.setattr(Session, "on_resume", lambda self, *a, **k: [])
    res = replay.reconnect(5)
    assert res["restored"] == 0, "the harness reported a restored utterance that was not restored"


def test_a_working_session_still_scores_clean(replay):
    """The other half: the harness is not simply pessimistic."""
    res = replay.interruption(5)
    assert res["handled"] == 5
    assert res["tries"] == 5
    assert res["median_detect_ms"] is not None and res["median_detect_ms"] >= 0


def test_the_counts_land_in_the_metrics_row_the_page_shows(replay, tmp_path):
    """A number the page shows has to be a number the harness wrote down."""
    import json

    res = replay.interruption(4)
    rows = [json.loads(line) for line in replay.session.metrics.path.read_text().splitlines() if line]
    measured = [r for r in rows if r.get("interruptions_tried")]
    assert measured, "the interruption count never reached the metrics log"
    assert measured[-1]["interruptions_handled"] == res["handled"]
    assert measured[-1]["interruptions_tried"] == res["tries"]
