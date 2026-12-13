"""The preflight must name the missing thing, and must not pass a broken repo.

A reviewer runs this first. A check that always says ok is decoration; one that fails on a
missing dependency, an unreadable board or a missing worker binary is the point.
"""
from __future__ import annotations

import json
import shlex
from pathlib import Path

from team import doctor
from team.adapters.cli import CliAdapter


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team").mkdir(parents=True)
    (repo / "logs" / "checks").mkdir(parents=True)
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    return repo


def test_a_healthy_repo_passes(tmp_path, monkeypatch):
    # The fixture describes a complete install; host optional packages vary.
    monkeypatch.setattr(doctor, "_module", lambda _name: True)
    repo = _repo(tmp_path)
    (repo / "logs" / "checks" / "check-1.json").write_text(
        json.dumps({"ok": True, "summary": "lint=pass, test=pass, evals=pass"}))

    result = doctor.collect(repo)

    assert result["ok"] is True
    assert result["failed"] == 0
    assert "Nothing blocking" in doctor.render(result)


def test_an_unreadable_board_is_blocking(tmp_path):
    repo = _repo(tmp_path)
    (repo / "team" / "board.json").write_text("{not json")

    result = doctor.collect(repo)

    assert result["ok"] is False
    board = next(c for c in result["checks"] if c["name"] == "board")
    assert board["status"] == doctor.FAIL
    assert "git checkout team/board.json" in board["fix"]


def test_a_failed_check_is_a_warning_not_a_pass(tmp_path):
    repo = _repo(tmp_path)
    (repo / "logs" / "checks" / "check-1.json").write_text(
        json.dumps({"ok": False, "summary": "lint=pass, test=fail, evals=pass"}))

    result = doctor.collect(repo)

    last = next(c for c in result["checks"] if c["name"] == "last make check")
    assert last["status"] == doctor.WARN
    assert "make check" in last["fix"]


def test_the_cli_adapter_says_what_is_missing_instead_of_crashing(tmp_path):
    """A worker binary that is not installed must read as a sentence, not a traceback."""
    adapter = CliAdapter(cmd="definitely-not-a-real-binary {prompt_file}")

    result = adapter.run("builder", {"id": "t1"}, "prompt", tmp_path)

    assert result.ok is False
    assert "TEAM_AGENT_CMD" in result.summary
    assert shlex.split(result.summary)[0] == "could"
