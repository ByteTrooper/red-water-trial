"""A task's file scope is a lease, and one rule decides what is inside it.

Three parts of the harness read the same `files` list: the board refuses to hand out
overlapping leases, the worker is told what it may touch, and the runner checks what
actually changed before it will call the task finished. If they disagree about what a
scope means, a task can be leased, worked and then thrown away for touching a file it
was given. These tests pin the meaning in one place and check the gate against it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from team import board as board_module
from team.adapters.base import Adapter, Result
from team.board import Board
from team.runner import Runner

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "keep.md").write_text("# keep\n")
    (repo / "team").mkdir()
    (repo / "team" / "roles").mkdir()
    (repo / "team" / "roles" / "builder.md").write_text("# builder\nwrite what you were given\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"),
                 ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


class Careless(Adapter):
    """A worker that writes what the payload says and never reads its scope.

    The stub refuses an out-of-scope write itself, which is good manners and also why
    the gate has to be tested against something less polite: the runner's job is to
    catch the write after the fact, not to trust that the worker asked.
    """

    name = "careless"
    worker = "a worker that ignores its scope"

    def run(self, role, task, prompt, workdir, timeout: int = 1800) -> Result:
        for rel, text in (task.get("payload", {}).get("write") or {}).items():
            path = Path(workdir) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return Result(True, "wrote everything it was told", "wrote the payload")


def _run_one(repo: Path, files: list[str], write: dict[str, str], adapter=None) -> dict:
    task = Board(repo / "team" / "board.json").add(
        "scope probe", "builder", files, payload={"write": write})
    runner = Runner(repo, checks=OK)
    if adapter is not None:
        runner.adapter = adapter
    return runner.run_task(task)


def test_a_glob_scope_lets_the_task_it_leased_finish(tmp_path):
    """`docs/*.md` is the scope the board and the worker both honour; the gate must too."""
    repo = _repo(tmp_path)
    result = _run_one(repo, ["docs/*.md"], {"docs/guide.md": "# guide\n"})
    assert result["status"] == "review", result
    assert (repo / ".wt" / result["id"] / "docs" / "guide.md").exists()


def test_the_same_glob_still_refuses_a_file_it_does_not_cover(tmp_path):
    """Widening the gate must not turn the scope into decoration."""
    repo = _repo(tmp_path)
    result = _run_one(repo, ["docs/*.md"], {"docs/secret.txt": "no\n"}, Careless())
    assert result["status"] == "blocked", result
    notes = " ".join(Board(repo / "team" / "board.json").get(result["id"]).notes)
    assert "OUT OF SCOPE" in notes and "docs/secret.txt" in notes, notes


def test_in_scope_reads_the_shapes_a_backlog_actually_uses():
    inside = [
        ("docs/a.md", ["docs/a.md"]),          # exact path
        ("docs/a.md", ["docs/*.md"]),          # glob
        ("docs/a/b.md", ["docs/*.md"]),        # glob across one directory level
        ("docs/a/b.md", ["docs"]),             # a bare directory scopes everything under it
        ("docs/a/b.md", ["docs/"]),            # with the slash
        ("docs/a.md", ["docs/*"]),             # trailing star
        ("redwater/wake.py", ["redwater/*.py"]),
    ]
    for rel, patterns in inside:
        assert board_module.in_scope(rel, patterns), (rel, patterns)
    outside = [
        ("docs/secret.txt", ["docs/*.md"]),
        ("redwater/config.py", ["redwater/*.py.bak"]),
        ("docsx/a.md", ["docs"]),              # a prefix is not a directory
        ("tests/test_x.py", ["docs/*.md"]),
    ]
    for rel, patterns in outside:
        assert not board_module.in_scope(rel, patterns), (rel, patterns)


def test_a_scope_of_nothing_matches_nothing():
    """An empty lease is a bug in the planner, not permission for the whole repo."""
    assert not board_module.in_scope("docs/a.md", [])


def test_the_event_log_and_the_note_agree_about_scope(tmp_path):
    repo = _repo(tmp_path)
    result = _run_one(repo, ["docs/*.md"], {"docs/secret.txt": "no\n"}, Careless())
    events = [json.loads(line) for line in
              next((repo / "logs").glob("run-*")).joinpath("events.jsonl").read_text().splitlines()]
    finish = next(e for e in events if e["event"] == "finish" and e["id"] == result["id"])
    assert finish["out_of_scope"] == ["docs/secret.txt"], finish
    assert finish["status"] == "blocked"
