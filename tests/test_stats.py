"""The environment's numbers must come from the logs, and must survive missing logs.

A stats command that crashes on a fresh clone, or that quietly reports zeros as if they
were measurements, is worse than no stats command: the reviewer reads it as evidence.
"""
from __future__ import annotations

import json
from pathlib import Path

from team import stats


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_an_empty_clone_reports_nothing_rather_than_zero(tmp_path):
    data = stats.collect(tmp_path)

    assert data["runs"] == 0
    assert data["tasks_finished"] == 0
    assert data["gate_pass_rate_pct"] is None
    assert data["task_seconds_median"] is None
    assert "no finished tasks yet" in stats.render(data)


def test_it_counts_what_the_logs_record(tmp_path):
    _write(tmp_path / "logs" / "run-1" / "run.json",
           json.dumps({"adapter": "stub", "worker": "deterministic stub, no model"}))
    events = [
        {"event": "claim", "id": "t-1"},
        {"event": "finish", "id": "t-1", "status": "review", "commit": "abc", "duration_s": 2.0,
         "check": "lint=pass, test=pass, evals=pass", "out_of_scope": []},
        {"event": "finish", "id": "t-2", "status": "blocked", "duration_s": 4.0,
         "check": "lint=fail", "out_of_scope": ["docs/other.md"]},
    ]
    _write(tmp_path / "logs" / "run-1" / "events.jsonl",
           "\n".join(json.dumps(e) for e in events) + "\n")
    _write(tmp_path / "logs" / "checks" / "check-1.json",
           json.dumps({"ok": True, "results": [{"check": "lint", "passed": True, "ms": 100}]}))
    _write(tmp_path / "team" / "board.json", json.dumps({"tasks": [{"status": "done"}]}))

    data = stats.collect(tmp_path)

    assert data["runs"] == 1
    assert data["tasks_finished"] == 2
    assert data["tasks_ready_for_review"] == 1
    assert data["tasks_stopped_by_the_gate"] == 1
    assert data["stopped_for_out_of_scope"] == 1
    assert data["gate_pass_rate_pct"] == 50.0
    assert data["task_seconds_median"] == 3.0
    assert data["checks_recorded"] == 1 and data["checks_green"] == 1
    assert data["queue"] == {"done": 1}


def test_the_render_names_the_worker_of_each_run(tmp_path):
    _write(tmp_path / "logs" / "run-1" / "run.json",
           json.dumps({"worker": "HTTP model (openai adapter)"}))
    _write(tmp_path / "logs" / "run-1" / "events.jsonl",
           json.dumps({"event": "finish", "id": "t-1", "status": "review",
                       "duration_s": 1.0}) + "\n")

    text = stats.render(stats.collect(tmp_path))

    assert "HTTP model (openai adapter)" in text
    assert "deterministic stub" in text, "the note about what a stub run proves must stay"
