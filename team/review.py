"""Morning review: what the unattended run did, what it got wrong, what to do next."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from team import stats
from team.board import Board


def _git(repo: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=str(repo), capture_output=True,
                              text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError:
        return ""


def build(repo: str | Path, run_id: str | None = None) -> str:
    repo = Path(repo).resolve()
    board = Board(repo / "team" / "board.json")
    runs = sorted((repo / "logs").glob("run-*"), key=lambda p: p.name)
    if not runs:
        return "# Morning review\n\nNo runs in logs/. Nothing to review.\n"
    run = runs[-1] if run_id is None else repo / "logs" / f"run-{run_id}"
    events = []
    if (run / "events.jsonl").exists():
        events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines() if line]
    finishes = [e for e in events if e.get("event") == "finish"]
    ok = [e for e in finishes if e.get("status") == "review"]
    bad = [e for e in finishes if e.get("status") != "review"]

    meta = {}
    if (run / "run.json").exists():
        meta = json.loads((run / "run.json").read_text())
    worker = meta.get("worker", "unknown")

    lines = [
        f"# Morning review - {time.strftime('%Y-%m-%d %H:%M')}",
        "",
        f"Run: `{run.name}`  Worker: **{worker}**  Tasks finished: {len(finishes)}  "
        f"ready for review: {len(ok)}  blocked: {len(bad)}",
        "",
        "> Read the worker line first. A run with the deterministic stub proves the",
        "> machinery and nothing about a model's judgement; a run with an external CLI",
        "> is the one whose work you are judging.",
        "",
        "## What the run produced",
    ]
    for e in finishes:
        flag = "ok  " if e.get("status") == "review" else "FAIL"
        lines.append(f"- [{flag}] `{e['id']}` {e.get('duration_s', '?')}s "
                     f"commit `{e.get('commit') or '-'}` check: {e.get('check', '')}")
        if e.get("out_of_scope"):
            lines.append(f"  - out of scope: {e['out_of_scope']}")
    if bad:
        lines += ["", "## Blocked - read these first"]
        for e in bad:
            lines.append(f"- `{e['id']}`: {e.get('check', 'see log')} -> logs/{run.name}/{e['id']}.log")

    lines += ["", "## Commits on agent branches", ""]
    branches = _git(repo, "branch", "--list", "agent/*")
    for b in [x.strip("* ").strip() for x in branches.splitlines() if x.strip()]:
        stat = _git(repo, "diff", "--stat", f"main...{b}")
        lines.append(f"- `{b}`")
        for line in stat.splitlines()[-3:]:
            lines.append(f"  - {line.strip()}")

    lines += ["", "## The last few runs", "",
              f"| {'run':<22} | tasks | review | stopped | worker |",
              "| --- | --- | --- | --- | --- |"]
    for row in stats.collect(repo)["per_run"][-6:]:
        lines.append(f"| `{row['run']}` | {row['tasks']} | {row['review']} | {row['stopped']} "
                     f"| {row['worker']} |")
    lines += ["", "A stopped task is the environment working: read its reason before reading it "
                  "as a failure."]

    lines += ["", "## Board now", "", "```", board.render(), "```"]
    lines += [
        "",
        "## Do this next (5 minutes)",
        "1. Read the blocked items above; each one names the failing check.",
        "2. Merge what you accept: `git merge agent/<id>` after reading the diff.",
        "3. Re-run `make check` on main. If green, commit.",
        "4. Add anything the run got wrong to `context/DECISIONS.md` so the next run does not repeat it.",
        "",
    ]
    text = "\n".join(lines)
    (run / "MORNING-REVIEW.md").write_text(text)
    (repo / "MORNING-REVIEW.md").write_text(text)
    return text
