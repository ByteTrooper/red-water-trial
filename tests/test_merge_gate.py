"""The merge gate: a task whose check fails must not reach main.

The seeded-defect run found this one uncovered. `teamctl merge` is the last place a bad
task can be stopped, and every other merge test stubs the gate green, so deleting the call
changed nothing. This test fails if the call is removed.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from team import cli

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "backlog.json").write_text(json.dumps({"tasks": [
        {"title": "write a", "role": "builder", "files": ["docs/a.md"],
         "payload": {"write": {"docs/a.md": "# a\n"}}},
    ]}))
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"), ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


def _task_in_review(repo: Path, monkeypatch) -> str:
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli.selfcheck, "CHECKS", OK)
    assert cli.main(["plan"]) == 0
    assert cli.main(["run", "--parallel", "1", "--rounds", "1"]) == 0
    board = json.loads((repo / "team" / "board.json").read_text())
    task = next(t for t in board["tasks"] if t["status"] == "review")
    return task["id"]


def test_a_task_whose_check_fails_is_not_merged(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path)
    task_id = _task_in_review(repo, monkeypatch)

    # the gate is re-run at merge time, so make it fail now
    monkeypatch.setattr(cli.selfcheck, "run",
                        lambda *a, **k: {"ok": False, "summary": "test=fail",
                                         "results": [{"check": "test", "passed": False,
                                                      "tail": ["1 failed"]}]})

    assert cli.main(["merge", task_id]) == 1
    out = capsys.readouterr().out
    assert "refusing to merge" in out
    board = json.loads((repo / "team" / "board.json").read_text())
    assert next(t for t in board["tasks"] if t["id"] == task_id)["status"] == "review", \
        "the task stays in review when the gate says no"
    log = subprocess.run(["git", "log", "--oneline"], cwd=str(repo),
                         capture_output=True, text=True).stdout
    assert "reviewed" not in log, "nothing may be merged"
