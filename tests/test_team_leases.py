"""The board is the only thing stopping two workers from editing one file.

Every claim carries a file-scope lease. The rules a reviewer relies on: a scope is
held from claim until the task is merged or stopped, two live leases never overlap,
a claim nobody refreshes goes back on the queue with the reason written on the task,
and a retry stops after a fixed number of attempts instead of spinning forever.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from team.board import BLOCKED, DONE, DOING, REVIEW, TODO, Board


def _board(tmp_path: Path) -> Board:
    path = tmp_path / "team" / "board.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"tasks": [], "version": 1}')
    return Board(path)


def test_a_second_task_may_not_take_a_file_the_first_one_holds(tmp_path):
    board = _board(tmp_path)
    first = board.add("write a", "builder", ["docs/a.md"])
    second = board.add("write a again", "builder", ["docs/a.md"])
    assert board.claim(first.id, "worker-1") is not None
    assert board.claim(second.id, "worker-2") is None
    assert [t.id for t in board.claimable()] == []


def test_the_same_rule_reads_globs_both_ways(tmp_path):
    """`docs/*.md` and `docs/a.md` are the same file, whichever one is claimed first."""
    board = _board(tmp_path)
    globbed = board.add("glob", "builder", ["docs/*.md"])
    exact = board.add("exact", "builder", ["docs/a.md"])
    assert board.claim(globbed.id, "w") is not None
    assert board.claim(exact.id, "w") is None

    other = _board(tmp_path / "second")
    exact2 = other.add("exact", "builder", ["docs/a.md"])
    globbed2 = other.add("glob", "builder", ["docs/*.md"])
    assert other.claim(exact2.id, "w") is not None
    assert other.claim(globbed2.id, "w") is None


def test_a_prefix_is_not_a_directory(tmp_path):
    board = _board(tmp_path)
    docs = board.add("docs", "builder", ["docs"])
    sibling = board.add("docsx", "builder", ["docsx/a.md"])
    assert board.claim(docs.id, "w") is not None
    assert board.claim(sibling.id, "w") is not None, "docsx/ is not inside docs/"


def test_disjoint_files_run_in_parallel(tmp_path):
    board = _board(tmp_path)
    a = board.add("a", "builder", ["docs/a.md"])
    b = board.add("b", "builder", ["docs/b.md"])
    assert {t.id for t in board.claimable()} == {a.id, b.id}
    assert board.claim(a.id, "w1") is not None
    assert board.claim(b.id, "w2") is not None


def test_a_scope_is_held_while_the_work_waits_for_review(tmp_path):
    board = _board(tmp_path)
    done = board.add("first", "builder", ["docs/a.md"])
    board.claim(done.id, "w")
    board.update(done.id, status=REVIEW)
    waiting = board.add("second", "builder", ["docs/a.md"])
    assert board.claim(waiting.id, "w") is None, (
        "a task in review still owns its files: merging it and editing it must not race")


def test_a_stopped_task_hands_its_scope_back(tmp_path):
    board = _board(tmp_path)
    first = board.add("first", "builder", ["docs/a.md"])
    board.claim(first.id, "w")
    board.update(first.id, status=BLOCKED)
    second = board.add("second", "builder", ["docs/a.md"])
    assert board.claim(second.id, "w") is not None


def test_a_claim_nobody_refreshes_goes_back_on_the_queue_with_a_reason(tmp_path):
    board = _board(tmp_path)
    task = board.add("slow", "builder", ["docs/a.md"])
    board.claim(task.id, "worker-that-died")
    board.update(task.id, claimed_at=time.time() - 3600)

    assert [t.id for t in board.stale(ttl_seconds=60)] == [task.id]
    assert "look abandoned" in board.render(), "the board says so before anyone reclaims it"
    assert board.reclaim_stale(ttl_seconds=60) == [task.id]

    back = board.get(task.id)
    assert back.status == TODO and back.owner is None
    assert any("lease reclaimed" in note for note in back.notes), back.notes
    assert "look abandoned" not in board.render(), "once reclaimed there is nothing to warn about"


def test_a_heartbeat_keeps_a_slow_task_from_looking_dead(tmp_path):
    board = _board(tmp_path)
    task = board.add("slow but alive", "builder", ["docs/a.md"])
    board.claim(task.id, "w")
    board.update(task.id, claimed_at=time.time() - 3600)
    assert board.touch(task.id) is True
    assert board.stale(ttl_seconds=60) == []
    board.update(task.id, status=REVIEW)
    assert board.touch(task.id) is False, "only a running task can be refreshed"


def test_only_one_of_two_simultaneous_claims_wins(tmp_path):
    board = _board(tmp_path)
    task = board.add("contended", "builder", ["docs/a.md"])
    won = []
    start = threading.Barrier(4)

    def grab(name):
        start.wait()
        if board.claim(task.id, name) is not None:
            won.append(name)

    threads = [threading.Thread(target=grab, args=(f"w{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(won) == 1, won
    assert board.get(task.id).attempts == 1


def test_a_blocked_task_must_be_requeued_before_it_can_be_claimed_again(tmp_path):
    board = _board(tmp_path)
    task = board.add("fails once", "builder", ["docs/a.md"])
    assert board.claim(task.id, "w") is not None
    board.update(task.id, status=BLOCKED)
    assert board.claim(task.id, "w") is None, "a stopped task is not quietly re-run"
    assert board.get(task.id).attempts == 1


def test_a_retry_stops_instead_of_spinning(tmp_path):
    import sys

    from team.runner import MAX_ATTEMPTS, Runner

    board = _board(tmp_path)
    task = board.add("fails every time", "builder", ["docs/a.md"])
    runner = Runner(tmp_path, checks=(("smoke", [sys.executable, "-c", "print('ok')"]),))
    assert board.claim(task.id, "w") is not None          # first attempt
    board.update(task.id, status=BLOCKED)
    assert runner.retry_blocked() == 1, "one attempt left, so it goes back on the queue"
    assert board.claim(task.id, "w") is not None          # second attempt
    board.update(task.id, status=BLOCKED)
    assert board.get(task.id).attempts == MAX_ATTEMPTS
    assert runner.retry_blocked() == 0, "past the limit the task waits for a person"
    assert [t.id for t in board.tasks(BLOCKED)] == [task.id]


def test_a_finished_task_is_stamped_and_leaves_the_queue(tmp_path):
    board = _board(tmp_path)
    task = board.add("done", "builder", ["docs/a.md"])
    board.claim(task.id, "w")
    board.update(task.id, status=DONE, commit="abc1234")
    finished = board.get(task.id)
    assert finished.finished_at is not None and finished.commit == "abc1234"
    assert board.claimable() == []
