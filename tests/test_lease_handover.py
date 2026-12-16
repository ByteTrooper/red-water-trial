"""A lease that was reclaimed must not be usable by the worker that lost it.

The reclaim path already put an abandoned task back on the queue. What it did not do
was end the old claim: the worker that went quiet still knew the task id and its own
name, so when it woke up it could write a verdict onto somebody else's claim, and its
heartbeat thread could keep the new claim looking alive after the new worker died too.
The token is what makes a claim one claim.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from team.adapters.base import Adapter, Result
from team.board import BLOCKED, DOING, REVIEW, TODO, Board
from team.runner import Runner

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def _claimed_board(tmp_path: Path) -> tuple[Board, str]:
    board = Board(tmp_path / "board.json")
    task = board.add("write a doc", "builder", ["docs/a.md"])
    return board, task.id


def _hand_over(board: Board, task_id: str) -> tuple:
    """What a killed run looks like to the queue: stale, reclaimed, claimed again."""
    board.update(task_id, claimed_at=time.time() - 7200)
    assert board.reclaim_stale(ttl_seconds=60) == [task_id]
    return board.get(task_id)


def test_a_worker_that_lost_its_lease_cannot_finish_the_task(tmp_path):
    board, task_id = _claimed_board(tmp_path)
    first = board.claim(task_id, "worker-a")
    _hand_over(board, task_id)
    second = board.claim(task_id, "worker-b")
    assert second is not None and second.lease != first.lease

    assert board.update_owned(task_id, first.lease, status=REVIEW, commit="deadbeef") is None

    live = board.get(task_id)
    assert live.status == DOING, "the old worker's verdict must not land"
    assert live.owner == "worker-b"
    assert live.commit is None

    assert board.update_owned(task_id, second.lease, status=REVIEW, commit="c0ffee") is not None
    assert board.get(task_id).status == REVIEW


def test_the_old_heartbeat_cannot_keep_the_new_claim_alive(tmp_path):
    """A killed run leaves its heartbeat thread behind. Without the token that thread
    refreshes whoever holds the task now, so the second worker's death never looks
    stale and the task is stuck forever."""
    board, task_id = _claimed_board(tmp_path)
    first = board.claim(task_id, "worker-a")
    _hand_over(board, task_id)
    second = board.claim(task_id, "worker-b")
    before = board.get(task_id).claimed_at

    assert board.touch(task_id, first.lease) is False
    assert board.get(task_id).claimed_at == before, "the dead worker's beat was counted"

    assert board.touch(task_id, second.lease) is True
    assert board.get(task_id).claimed_at > before


def test_the_holder_can_finish_and_the_claim_ends_with_the_status(tmp_path):
    board, task_id = _claimed_board(tmp_path)
    held = board.claim(task_id, "worker-a")
    assert board.holds(task_id, held.lease) is True

    finished = board.update_owned(task_id, held.lease, note="done by the holder",
                                  status=BLOCKED)

    assert finished is not None and finished.owner == "worker-a"
    assert board.get(task_id).notes[-1].endswith("done by the holder")
    assert board.holds(task_id, held.lease) is False, "a finished claim is not a live one"
    assert board.update_owned(task_id, held.lease, status=REVIEW) is None, (
        "a second verdict from the same token must be refused")


def test_a_fresh_claim_gets_a_token_that_names_only_itself(tmp_path):
    board, task_id = _claimed_board(tmp_path)
    first = board.claim(task_id, "worker-a")
    board.update(task_id, status=TODO, owner=None)      # the retry path requeues it
    again = board.claim(task_id, "worker-a")
    assert again is not None
    assert first.lease and again.lease and first.lease != again.lease
    assert board.holds(task_id, first.lease) is False


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True,
                          check=True).stdout.strip()


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"), ("add", "-A"), ("commit", "-q", "-m", "seed")):
        _git(repo, *args)
    return repo


class _Takeover(Adapter):
    """A worker that does the work while another worker takes the claim away."""

    name = "takeover"
    worker = "test worker whose lease is handed over mid-run"

    def __init__(self, board: Board, other: str = "worker-b"):
        self.board = board
        self.other = other

    def run(self, role, task, prompt, workdir, timeout: int = 1800) -> Result:
        target = workdir / "docs" / "a.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# a\n")
        self.board.update(task["id"], claimed_at=time.time() - 7200)
        self.board.reclaim_stale(ttl_seconds=60)
        assert self.board.claim(task["id"], self.other) is not None
        return Result(True, "wrote docs/a.md", "worker log", ["docs/a.md"])


def test_the_runner_does_not_finish_a_task_it_no_longer_owns(tmp_path):
    """The end-to-end shape of the bug: a slow worker's verdict landed on the task the
    queue had already handed to somebody else, and the board said review while the new
    owner was still working."""
    repo = _make_repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    task = board.add("write a doc", "builder", ["docs/a.md"],
                     payload={"write": {"docs/a.md": "# a\n"}})

    runner = Runner(repo, adapter="stub", parallel=1, checks=OK)
    runner.adapter = _Takeover(board)
    results = runner.drain()

    assert results and results[0]["status"] == "superseded", results
    live = board.get(task.id)
    assert live.status == DOING and live.owner == "worker-b", live
    assert live.commit is None
    assert _git(repo, "log", "--format=%s", "-1", f"agent/{task.id}") == "seed", (
        "the worker that lost the claim still left a commit on the branch")
