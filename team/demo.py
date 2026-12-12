"""One command that shows the whole loop, including the tasks it refuses.

The backlog is a record of work already merged, so replaying it shows a reviewer nothing
but finished docs. This seeds three throwaway tasks in a scratch clone instead: one that
should land, one that should be stopped by the gate, one that should be stopped by its own
file scope. If any of the three behaves differently, the command says so and exits non-zero,
because then the environment is not doing what this repository claims.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from team.board import Board
from team.runner import Runner

GOOD = "demo: write a note"
BREAKS = "demo: break the build"
OUTSIDE = "demo: reach outside its scope"


def _clone(src: Path, dest: Path) -> Path:
    clone = dest / "repo"
    subprocess.run(["git", "clone", "-q", "--local", str(src), str(clone)],
                   check=True, capture_output=True, text=True)
    return clone


def seed(clone: Path) -> dict[str, str]:
    """Three tasks, and the outcome each one must produce."""
    board = Board(clone / "team" / "board.json")
    board._write({"tasks": [], "version": 1})
    good = board.add(GOOD, "builder", ["docs/demo/note.md"],
                     payload={"write": {"docs/demo/note.md": "# demo note\n\nWritten by a worker.\n"}})
    breaks = board.add(BREAKS, "builder", ["tests/test_demo_broken.py"],
                       payload={"write": {"tests/test_demo_broken.py": "def test_broken(:\n    pass\n"}})
    outside = board.add(OUTSIDE, "builder", ["docs/demo/allowed.md"],
                        payload={"write": {"context/RULES.md": "# overwritten by a careless worker\n"}})
    return {good.id: "review", breaks.id: "blocked", outside.id: "blocked"}


def run(repo: str | Path, checks=None, keep: bool = False, out=None) -> int:
    src = Path(repo).resolve()
    out = out or sys.stdout
    scratch = Path(tempfile.mkdtemp(prefix="teamctl-demo-"))
    try:
        clone = _clone(src, scratch)
        expected = seed(clone)
        runner = Runner(clone, adapter="stub", parallel=3, checks=checks)
        results = runner.drain()
        board = Board(clone / "team" / "board.json")

        print("Three tasks in a scratch clone. Nothing here touches your checkout.\n", file=out)
        head = f"  {'task':<32} {'outcome':<9} why"
        print(head, file=out)
        print("  " + "-" * (len(head) - 2), file=out)
        wrong = []
        for r in results:
            task = board.get(r["id"])
            want = expected.get(r["id"], "?")
            why = task.notes[-1].split(" ", 1)[-1] if task and task.notes else r.get("check", "")
            if r.get("commit"):
                why = f"commit {r['commit']}; {r.get('check', '')}"
            flag = "" if r["status"] == want else f"   <-- expected {want}"
            if r["status"] != want:
                wrong.append(r["id"])
            name = (task.title if task else r["id"])[:32]
            print(f"  {name:<32} {r['status']:<9} {why}{flag}", file=out)

        print("\n  That is the loop: work that lands, work the gate stops, work the scope "
              "stops.", file=out)
        if wrong:
            print(f"  THE ENVIRONMENT DID NOT BEHAVE AS DOCUMENTED for: {', '.join(wrong)}",
                  file=out)
            return 1
        print("  All three behaved as documented. Read the run: "
              f"{runner.logdir.relative_to(clone)}", file=out)
        return 0
    finally:
        if keep:
            print(f"  kept the scratch clone: {scratch}", file=out)
        else:
            shutil.rmtree(scratch, ignore_errors=True)
