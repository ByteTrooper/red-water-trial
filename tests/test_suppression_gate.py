"""A test silenced to get past the gate is not a fix.

A real model, asked for a test that must fail, wrote the failing assertion with
`@pytest.mark.xfail` and the check went green. The gate now refuses that for anyone
who is not the tester.
"""
import subprocess
from pathlib import Path

from team import selfcheck
from team.board import Board
from team.runner import Runner

OK = (("smoke", ["python3", "-c", "print('ok')"]),)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True,
                          check=True).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    return repo


def test_an_added_marker_is_found_and_a_plain_test_is_not(tmp_path):
    work = tmp_path / "w"
    (work / "tests").mkdir(parents=True)
    (work / "tests" / "test_a.py").write_text("def test_ok():\n    assert 1 == 1\n")
    _git(work, "init", "-q", "-b", "main")
    _git(work, "config", "user.email", "t@example.com")
    _git(work, "config", "user.name", "T")
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", "seed")

    (work / "tests" / "test_a.py").write_text(
        "import pytest\n\n@pytest.mark.xfail\ndef test_ok():\n    assert 1 == 2\n")
    assert selfcheck.added_test_suppressions(work, ["tests/test_a.py"])

    (work / "tests" / "test_a.py").write_text("def test_ok():\n    assert 1 == 1\n")
    assert selfcheck.added_test_suppressions(work, ["tests/test_a.py"]) == []


def test_a_builder_that_silences_a_test_is_blocked_with_the_reason(tmp_path):
    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    task = board.add("make the failing test pass", "builder", ["tests/test_new.py"],
                     payload={"write": {"tests/test_new.py":
                                        "import pytest\n\n@pytest.mark.skip\ndef test_x():\n"
                                        "    assert 1 == 2\n"}})
    runner = Runner(repo, adapter="stub", parallel=1, checks=OK)
    result = runner.run_task(board.get(task.id))
    assert result["status"] == "blocked", result
    notes = " ".join(board.get(task.id).notes)
    assert "SILENCED TEST" in notes and "tests/test_new.py" in notes, notes


def test_the_tester_may_silence_and_a_new_plain_test_is_fine(tmp_path):
    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    tester = board.add("mark a known flaky test", "tester", ["tests/test_flaky.py"],
                       payload={"write": {"tests/test_flaky.py":
                                          "import pytest\n\n@pytest.mark.skip\ndef test_f():\n"
                                          "    assert 1 == 1\n"}})
    plain = board.add("add a new test", "builder", ["tests/test_plain.py"],
                      payload={"write": {"tests/test_plain.py":
                                         "def test_plain():\n    assert 1 == 1\n"}})
    runner = Runner(repo, adapter="stub", parallel=1, checks=OK)
    assert runner.run_task(board.get(tester.id))["status"] != "blocked"
    assert runner.run_task(board.get(plain.id))["status"] != "blocked"
