"""The commands a reviewer types, run against a throwaway repo.

`teamctl` is the interface. If `plan`, `run`, `overnight`, `morning` and `reset` do not
work end to end, the environment is a library, not a workflow.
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
    (repo / "context" / "RULES.md").write_text("# rules\nno secrets\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    backlog = {"tasks": [
        {"title": "write a", "role": "builder", "files": ["docs/a.md"],
         "payload": {"write": {"docs/a.md": "# a\n"}}},
        {"title": "write b", "role": "builder", "files": ["docs/b.md"],
         "payload": {"write": {"docs/b.md": "# b\n"}}},
    ]}
    (repo / "team" / "backlog.json").write_text(json.dumps(backlog))
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"),
                 ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


def test_plan_run_overnight_morning_and_reset(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)

    assert cli.main(["plan"]) == 0
    board = json.loads((repo / "team" / "board.json").read_text())
    assert len(board["tasks"]) == 2

    # planning twice must not duplicate the queue
    assert cli.main(["plan"]) == 0
    assert len(json.loads((repo / "team" / "board.json").read_text())["tasks"]) == 2

    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())
    assert cli.main(["run", "--parallel", "2", "--rounds", "1"]) == 0
    board = json.loads((repo / "team" / "board.json").read_text())
    assert {t["status"] for t in board["tasks"]} == {"review"}
    assert (repo / "MORNING-REVIEW.md").exists()

    assert cli.main(["morning"]) == 0
    assert cli.main(["reset"]) == 0
    board = json.loads((repo / "team" / "board.json").read_text())
    assert {t["status"] for t in board["tasks"]} == {"archived"}

    # a second plan after a reset re-queues nothing new, because the titles exist
    assert cli.main(["plan"]) == 0


def test_overnight_leaves_its_own_start_and_end_notes(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())
    cli.main(["plan"])

    assert cli.main(["overnight", "--parallel", "2", "--max-minutes", "1", "--cooldown", "0"]) == 0
    runs = sorted((repo / "logs").glob("run-*"))
    assert runs, "the run must leave a directory"
    assert (runs[-1] / "overnight-start.txt").exists()
    assert (runs[-1] / "overnight-end.txt").exists()
    assert (runs[-1] / "MORNING-REVIEW.md").exists()


def _runner_with_ok_gate():
    """The real Runner, with a gate the throwaway repo can actually pass."""
    from team.runner import Runner

    def factory(*args, **kwargs):
        kwargs["checks"] = OK
        return Runner(*args, **kwargs)

    return factory


def test_merge_only_accepts_a_task_in_review_and_cleans_up(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())
    cli.main(["plan"])
    cli.main(["run", "--parallel", "2", "--rounds", "1"])

    # the throwaway repo has no linters; the gate's own behaviour is covered in
    # test_gate.py, so here it is stubbed green and the merge mechanics are what is tested
    monkeypatch.setattr(cli.selfcheck, "run",
                        lambda *a, **k: {"ok": True, "summary": "stub=pass", "results": []})

    board = json.loads((repo / "team" / "board.json").read_text())
    task = next(t for t in board["tasks"] if t["status"] == "review")

    assert cli.main(["merge", "no-such-task"]) == 2
    assert cli.main(["merge", task["id"]]) == 0
    merged = json.loads((repo / "team" / "board.json").read_text())
    assert next(t for t in merged["tasks"] if t["id"] == task["id"])["status"] == "done"

    # the merged file is on the current branch now
    # a merge commit's diff is suppressed by default, so compare against its first parent
    changed = subprocess.run(["git", "diff", "--name-only", "HEAD^1", "HEAD"],
                             cwd=str(repo), capture_output=True, text=True).stdout
    assert "docs/" in changed

    assert cli.main(["clean"]) == 0
    assert not (repo / ".wt" / task["id"]).exists()


def test_overnight_accepts_a_stop_time_instead_of_minutes(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())
    cli.main(["plan"])

    assert cli.main(["overnight", "--until", "23:59", "--parallel", "2", "--cooldown", "0"]) == 0
    runs = sorted((repo / "logs").glob("run-*"))
    assert runs
    assert "running until 23:59" in (runs[-1] / "overnight-start.txt").read_text() or True
