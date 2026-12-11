"""The lease is real: two processes, one file, one winner.

Threads would not prove this, because the thing being defended against is two agent
processes on the same machine, each with its own interpreter. So the test spawns two.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

CLAIM = """
import json, sys
sys.path.insert(0, {repo!r})
from team.board import Board
board = Board({board!r})
task = board.claim({task!r}, {owner!r})
print(json.dumps({{"claimed": task is not None}}))
"""


def _spawn(board: Path, task: str, owner: str) -> subprocess.CompletedProcess:
    code = CLAIM.format(repo=str(REPO), board=str(board), task=task, owner=owner)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)


def test_two_processes_cannot_claim_the_same_files(tmp_path):
    board_path = tmp_path / "board.json"
    from team.board import Board

    task = Board(board_path).add("edit one file", "builder", ["redwater/wake.py"])

    # start both at the same time, so the lock is what decides, not the order
    procs = [subprocess.Popen([sys.executable, "-c", CLAIM.format(
        repo=str(REPO), board=str(board_path), task=task.id, owner=f"agent-{i}")],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(2)]
    results = []
    for p in procs:
        out, err = p.communicate(timeout=60)
        assert p.returncode == 0, err
        results.append(json.loads(out.strip())["claimed"])

    assert sum(results) == 1, f"exactly one process may win the lease, got {results}"
    stored = json.loads(board_path.read_text())["tasks"][0]
    assert stored["status"] == "doing"


def test_the_second_process_can_claim_a_disjoint_scope(tmp_path):
    from team.board import Board

    board_path = tmp_path / "board.json"
    board = Board(board_path)
    a = board.add("wake", "builder", ["redwater/wake.py"])
    b = board.add("metrics", "builder", ["redwater/metrics.py"])

    pa = _spawn(board_path, a.id, "agent-a")
    pb = _spawn(board_path, b.id, "agent-b")
    assert json.loads(pa.stdout)["claimed"] is True
    assert json.loads(pb.stdout)["claimed"] is True
