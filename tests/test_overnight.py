"""One unattended pass, end to end, in a throwaway repo.

This is the claim the brief cares most about: work happens with nobody watching and
leaves a review behind. The test builds a tiny repo, queues two disjoint tasks, runs
them in parallel through the real board, worktrees and runner, and checks the artefacts.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from team import review
from team.board import Board
from team.runner import Runner

# the throwaway repo has no linters or tests of its own, so the gate here is a command
# that always succeeds; the gate's own behaviour is covered in test_gate.py
OK = (("smoke", ["python3", "-c", "print('ok')"]),)
FAIL = (("smoke", ["python3", "-c", "raise SystemExit(1)"]),)

CONTEXT = "# rules\n\nno secrets in the repo\n"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True,
                          check=True).stdout.strip()


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text(CONTEXT)
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles").mkdir(exist_ok=True)
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\nno secrets\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    return repo


def test_an_unattended_pass_leaves_a_review_and_commits(tmp_path):
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write one doc", "builder", ["docs/a.md"],
              payload={"write": {"docs/a.md": "# a\n"}})
    board.add("write another doc", "builder", ["docs/b.md"],
              payload={"write": {"docs/b.md": "# b\n"}})

    runner = Runner(repo, adapter="stub", parallel=2, checks=OK)
    results = runner.drain()

    assert len(results) == 2, results
    assert all(r["status"] == "review" for r in results), results
    assert all(r["commit"] for r in results), "each finished task is a commit"

    text = review.build(repo)
    assert "Morning review" in text
    assert (repo / "MORNING-REVIEW.md").exists()
    assert "docs/a.md" in _git(repo, "show", "--stat", "--oneline", "agent/" + results[0]["id"])


def test_a_task_cannot_write_outside_its_scope(tmp_path):
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("sneaky", "builder", ["docs/a.md"],
              payload={"write": {"context/RULES.md": "overwritten\n"}})

    results = Runner(repo, adapter="stub", parallel=1, checks=OK).drain()

    assert results[0]["status"] == "blocked"
    assert (repo / "context" / "RULES.md").read_text() == CONTEXT, "the file must be untouched"


def test_a_failing_self_check_blocks_the_task(tmp_path):
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("bad doc", "builder", ["docs/a.md"],
              payload={"write": {"docs/a.md": "# a\n"}, "run_check": True})

    results = Runner(repo, adapter="stub", parallel=1, checks=FAIL).drain()

    assert results[0]["status"] == "blocked", results
    assert board.tasks("blocked"), "the board records why"


def test_a_task_that_creates_a_new_directory_is_in_scope(tmp_path):
    """git collapses untracked directories unless told otherwise, which made every new
    folder look like a scope violation."""
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("new folder", "builder", ["notes/deep/file.md"],
              payload={"write": {"notes/deep/file.md": "# hi\n"}})

    results = Runner(repo, adapter="stub", parallel=1, checks=OK).drain()

    assert results[0]["status"] == "review", results


def test_the_review_says_which_worker_ran(tmp_path):
    """A stub run and a model run must never look the same in the log."""
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write a doc", "builder", ["docs/a.md"], payload={"write": {"docs/a.md": "# a\n"}})

    Runner(repo, adapter="stub", parallel=1, checks=OK).drain()
    text = review.build(repo)

    assert "deterministic stub" in text
    assert "nothing about a model's judgement" in text
