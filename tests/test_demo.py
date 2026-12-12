"""The demo has to fail loudly when the environment stops behaving as documented.

It is the first command a reviewer runs, and its whole value is that it checks the three
outcomes itself instead of printing a happy table.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from team import demo

# a gate that fails only when the deliberately broken test file is present
GATE = (("demo-gate", [sys.executable, "-c",
                       "import pathlib,sys; sys.exit(1 if pathlib.Path('tests/test_demo_broken.py').exists() else 0)"]),)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\nno secrets\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    (repo / "tests").mkdir()
    for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"), ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


def test_the_demo_shows_one_landing_and_two_refusals(tmp_path):
    repo = _repo(tmp_path)
    out = []
    code = demo.run(repo, checks=GATE, out=_Collector(out))

    text = "".join(out)
    assert code == 0, text
    assert "review" in text and "blocked" in text
    assert "behaved as documented" in text
    assert not (repo / "context" / "RULES.md").read_text().startswith("# overwritten"), \
        "the demo must never write to the repository it is run from"


def test_the_demo_leaves_the_real_repo_alone(tmp_path):
    repo = _repo(tmp_path)
    before = (repo / "team" / "board.json").read_text()
    rules = (repo / "context" / "RULES.md").read_text()

    demo.run(repo, checks=GATE, out=_Collector([]))

    assert (repo / "team" / "board.json").read_text() == before
    assert (repo / "context" / "RULES.md").read_text() == rules
    assert not (repo / "docs").exists(), "nothing from the scratch clone may leak back"


class _Collector:
    def __init__(self, sink: list[str]):
        self.sink = sink

    def write(self, text: str) -> int:
        self.sink.append(text)
        return len(text)

    def flush(self) -> None:
        return
