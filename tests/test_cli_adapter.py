"""The adapter that drives a real agent CLI, tested without a model.

A reviewer will run `teamctl run --adapter cli --agent <their tool>`, so the wiring has
to work: the prompt file must reach the worker, the worker must run in the task's
worktree, and what it writes must be committed. A fake agent proves all three.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from team.board import Board
from team.runner import Runner

FAKE_AGENT = """
import pathlib, sys
prompt, workdir = sys.argv[1], sys.argv[2]
text = pathlib.Path(prompt).read_text()
assert "===== context/RULES.md =====" in text, "the worker must receive the shared context"
pathlib.Path(workdir, "docs").mkdir(exist_ok=True)
pathlib.Path(workdir, "docs", "from_cli.md").write_text("# written by the worker\\n")
print("done")
"""

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\nno secrets\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"),
                 ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


@pytest.fixture()
def fake_agent(tmp_path):
    script = tmp_path / "fake_agent.py"
    script.write_text(FAKE_AGENT)
    cmd = f"{sys.executable} {script} {{prompt_file}} {{workdir}}"
    os.environ["TEAM_AGENT_CMD"] = cmd
    yield cmd
    os.environ.pop("TEAM_AGENT_CMD", None)


def test_the_cli_adapter_runs_a_worker_in_the_task_worktree(tmp_path, fake_agent):
    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write a doc with the worker", "builder", ["docs/from_cli.md"])

    results = Runner(repo, adapter="cli", parallel=1, checks=OK).drain()

    assert results[0]["status"] == "review", results
    assert results[0]["commit"], "what the worker wrote must be committed"
    assert (repo / ".wt" / results[0]["id"] / "docs" / "from_cli.md").exists()


def test_a_worker_that_writes_nothing_does_not_merge(tmp_path, fake_agent):
    repo = _repo(tmp_path)
    os.environ["TEAM_AGENT_CMD"] = f"{sys.executable} -c pass"
    board = Board(repo / "team" / "board.json")
    board.add("do nothing", "builder", ["docs/never.md"])

    results = Runner(repo, adapter="cli", parallel=1, checks=OK).drain()

    assert results[0]["status"] == "blocked", "a worker that changed nothing has not done the task"
    assert results[0]["commit"] == "", "and it must not create an empty commit"


def test_a_shell_substitution_in_the_command_reaches_the_worker_expanded(tmp_path):
    repo = _repo(tmp_path)
    script = tmp_path / "echo_prompt.py"
    script.write_text("import pathlib, sys\n"
                      "pathlib.Path('docs').mkdir(exist_ok=True)\n"
                      "pathlib.Path('docs/echo.md').write_text(sys.argv[1])\n")
    os.environ["TEAM_AGENT_CMD"] = f'{sys.executable} {script} "$(cat {{prompt_file}})"'
    try:
        board = Board(repo / "team" / "board.json")
        board.add("echo the prompt", "builder", ["docs/echo.md"])
        results = Runner(repo, adapter="cli", parallel=1, checks=OK).drain()
    finally:
        os.environ.pop("TEAM_AGENT_CMD", None)

    assert results[0]["status"] == "review", results
    written = (repo / ".wt" / results[0]["id"] / "docs" / "echo.md").read_text()
    assert "$(cat" not in written and "echo the prompt" in written
