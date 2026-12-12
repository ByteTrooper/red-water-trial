"""A claim nobody is refreshing must not hold its file scope forever.

The failure this guards against is the one a reviewer causes in the first minute: start a
run, hit Ctrl-C, start it again. Without a lease timeout the first worker's task sits in
`doing` with a live scope and the second run waits behind a worker that no longer exists.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from team.board import DOING, TODO, Board
from team.runner import Runner

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def _board(tmp_path: Path) -> Board:
    return Board(tmp_path / "board.json")


def test_a_claim_with_no_heartbeat_goes_stale_and_is_reclaimed(tmp_path):
    board = _board(tmp_path)
    task = board.add("write a doc", "builder", ["docs/a.md"])
    board.claim(task.id, "stub-001")

    assert board.stale(ttl_seconds=60) == [], "a fresh claim is not stale"
    stale = board.stale(ttl_seconds=0)
    assert [t.id for t in stale] == [task.id]

    reclaimed = board.reclaim_stale(ttl_seconds=0)

    assert reclaimed == [task.id]
    assert board.get(task.id).status == TODO
    assert board.get(task.id).owner is None
    assert "lease reclaimed" in board.get(task.id).notes[-1]


def test_a_heartbeat_keeps_a_claim_alive(tmp_path):
    board = _board(tmp_path)
    task = board.add("long job", "builder", ["docs/a.md"])
    board.claim(task.id, "stub-001")
    board.update(task.id, claimed_at=time.time() - 3600)   # looks an hour old

    assert board.stale(ttl_seconds=600), "the old claim is stale before the heartbeat"
    assert board.touch(task.id) is True
    assert board.stale(ttl_seconds=600) == [], "a heartbeat makes the claim fresh again"


def test_reclaiming_puts_the_task_back_in_front_of_the_queue(tmp_path):
    board = _board(tmp_path)
    first = board.add("write a doc", "builder", ["docs/a.md"])
    second = board.add("write another doc", "builder", ["docs/b.md"])
    board.claim(first.id, "stub-dead")
    board.update(first.id, claimed_at=time.time() - 7200)

    assert board.claimable() == [second] or board.claimable()[0].id == second.id
    board.reclaim_stale(ttl_seconds=60)

    assert first.id in [t.id for t in board.claimable()]
    assert board.get(first.id).status == TODO


def test_the_board_says_when_a_claim_looks_abandoned(tmp_path):
    board = _board(tmp_path)
    task = board.add("write a doc", "builder", ["docs/a.md"])
    board.claim(task.id, "stub-dead")
    board.update(task.id, claimed_at=time.time() - 7200)

    rendered = board.render()

    assert "abandoned" in rendered
    assert task.id in rendered


def test_a_run_after_a_killed_run_finishes_the_work(tmp_path):
    """The reviewer's sequence: start, kill, start again. The second run must not wait."""
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"), ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)

    board = Board(repo / "team" / "board.json")
    task = board.add("write a doc", "builder", ["docs/a.md"],
                     payload={"write": {"docs/a.md": "# a\n"}})
    board.claim(task.id, "stub-that-was-killed")          # the run that never came back
    board.update(task.id, claimed_at=time.time() - 7200)
    assert board.get(task.id).status == DOING

    reclaimed = board.reclaim_stale(ttl_seconds=60)
    results = Runner(repo, adapter="stub", parallel=1, checks=OK).drain()

    assert reclaimed == [task.id]
    assert results[0]["status"] == "review", results
    assert results[0]["commit"]
