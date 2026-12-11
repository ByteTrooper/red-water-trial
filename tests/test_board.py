"""Concurrency control: two agents may not hold the same file."""
import json
from pathlib import Path

from team.board import DOING, Board, _overlaps


def test_overlap_detection():
    assert _overlaps(["redwater/wake.py"], ["redwater/wake.py"])
    assert _overlaps(["redwater/*.py"], ["redwater/wake.py"])
    assert _overlaps(["redwater"], ["redwater/wake.py"])
    assert not _overlaps(["redwater/wake.py"], ["redwater/bargein.py"])
    assert not _overlaps(["docs/a.md"], ["redwater/*.py"])


def test_two_tasks_on_one_file_cannot_both_run(tmp_path: Path):
    board = Board(tmp_path / "board.json")
    a = board.add("edit wake", "builder", ["redwater/wake.py"])
    b = board.add("edit wake too", "builder", ["redwater/wake.py"])
    assert board.claim(a.id, "agent-1") is not None
    assert board.claim(b.id, "agent-2") is None, "second claim must be refused"
    assert board.get(a.id).status == DOING


def test_independent_files_claim_in_parallel(tmp_path: Path):
    board = Board(tmp_path / "board.json")
    a = board.add("wake", "builder", ["redwater/wake.py"])
    b = board.add("metrics", "builder", ["redwater/metrics.py"])
    assert board.claim(a.id, "agent-1") and board.claim(b.id, "agent-2")


def test_claiming_a_finished_task_is_refused(tmp_path: Path):
    board = Board(tmp_path / "board.json")
    a = board.add("x", "builder", ["a.py"])
    board.claim(a.id, "agent-1")
    board.update(a.id, status="done")
    assert board.claim(a.id, "agent-2") is None


def test_board_file_stays_valid_json(tmp_path: Path):
    board = Board(tmp_path / "board.json")
    board.add("x", "builder", ["a.py"])
    json.loads((tmp_path / "board.json").read_text())
