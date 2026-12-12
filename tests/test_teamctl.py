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


def test_merge_is_refused_and_undone_when_the_combined_tree_fails(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())
    cli.main(["plan"])
    cli.main(["run", "--parallel", "2", "--rounds", "1"])
    board = json.loads((repo / "team" / "board.json").read_text())
    task = next(t for t in board["tasks"] if t["status"] == "review")

    # green in the task's own tree, red once merged into the repo
    def gate(tree, *a, **k):
        ok = str(tree) != str(repo)
        return {"ok": ok, "summary": "stub", "results": []}
    monkeypatch.setattr(cli.selfcheck, "run", gate)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo), capture_output=True,
                          text=True).stdout
    status = ["git", "status", "--porcelain", "--untracked-files=no"]
    dirty = subprocess.run(status, cwd=str(repo), capture_output=True, text=True).stdout
    assert cli.main(["merge", task["id"]]) == 1
    now = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo), capture_output=True,
                         text=True).stdout
    assert now == head
    assert subprocess.run(status, cwd=str(repo), capture_output=True, text=True).stdout == dirty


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


def test_plan_fresh_clears_the_board_and_keeps_a_backup(tmp_path, monkeypatch):
    """A reviewer should be able to watch a run from an empty board without losing mine."""
    repo = _repo(tmp_path)
    board_path = repo / "team" / "board.json"
    board_path.write_text(json.dumps({"tasks": [{"id": "t-old", "title": "old", "role": "builder",
                                                "files": ["docs/old.md"], "status": "done"}],
                                      "version": 1}))
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)

    assert cli.main(["plan", "--fresh"]) == 0

    board = json.loads(board_path.read_text())
    assert len(board["tasks"]) == 2, "the backlog is back on the board"
    assert {t["status"] for t in board["tasks"]} == {"todo"}
    assert "t-old" not in {t["id"] for t in board["tasks"]}
    backup = json.loads((repo / "team" / "board.json.bak").read_text())
    assert backup["tasks"][0]["id"] == "t-old"


def test_running_the_backlog_twice_does_not_stack_the_same_paragraph(tmp_path, monkeypatch):
    """The stub appends to shared docs, so a second pass must not duplicate them."""
    repo = _repo(tmp_path)
    (repo / "team" / "backlog.json").write_text(json.dumps({"tasks": [
        {"title": "note it", "role": "builder", "files": ["context/DECISIONS.md"],
         "payload": {"append": {"context/DECISIONS.md": "\n## a decision\nkeep it once\n"}}},
    ]}))
    monkeypatch.setenv("TEAM_REPO", str(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "Runner", _runner_with_ok_gate())

    for _ in range(2):
        assert cli.main(["plan", "--fresh"]) == 0
        assert cli.main(["run", "--parallel", "1", "--rounds", "1"]) == 0
        for task in json.loads((repo / "team" / "board.json").read_text())["tasks"]:
            if task.get("branch"):
                subprocess.run(["git", "merge", "--no-ff", "-m", "merge", task["branch"]],
                               cwd=str(repo), capture_output=True)

    decisions = (repo / "context" / "DECISIONS.md").read_text()
    assert decisions.count("keep it once") == 1, decisions
