"""teamctl - the human entrypoint to the team environment."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from team import demo, doctor, records, review, selfcheck, stats
from team.board import Board
from team.runner import Runner

# TEAM_REPO lets you point the CLI at another checkout (and lets the tests use a
# throwaway repo instead of the one they are running in)
REPO = Path(os.environ.get("TEAM_REPO") or Path(__file__).resolve().parent.parent)


def cmd_doctor(args) -> int:
    """What this machine has, and what to do about the rest."""
    result = doctor.collect(REPO, agent=args.agent, needs_audio=args.audio)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(doctor.render(result))
    return 0 if result["ok"] else 1


def cmd_demo(args) -> int:
    """Three tasks in a scratch clone: one lands, one is stopped by the gate, one by its scope."""
    return demo.run(REPO, keep=args.keep)


def cmd_stats(args) -> int:
    """The environment's own numbers, from the logs on disk."""
    data = stats.collect(REPO)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print(stats.render(data))
    return 0


def cmd_board(args) -> int:
    print(Board(REPO / "team" / "board.json").render())
    return 0


def cmd_plan(args) -> int:
    """Seed the board from team/backlog.json (planner's output)."""
    backlog = json.loads((REPO / "team" / "backlog.json").read_text())
    board = Board(REPO / "team" / "board.json")
    if getattr(args, "fresh", False):
        # a reviewer wants to watch a run, not inherit mine; keep the old board beside it
        path = REPO / "team" / "board.json"
        if path.exists():
            (REPO / "team" / "board.json.bak").write_text(path.read_text())
        board._write({"tasks": [], "version": 1})
        print("cleared the board (previous one saved as team/board.json.bak)")
    existing = {t.title for t in board.tasks()}
    added = 0
    for item in backlog["tasks"]:
        if item["title"] in existing:
            continue
        board.add(item["title"], item["role"], item["files"], item.get("action", "noop"),
                  item.get("payload"))
        added += 1
    print(f"planned {added} task(s); board now:")
    print(board.render())
    return 0


def cmd_reset(args) -> int:
    """Archive finished tasks so a reviewer can watch a run from a clean board."""
    board = Board(REPO / "team" / "board.json")
    archived = 0
    for t in board.tasks():
        if t.status in ("review", "done", "blocked"):
            board.update(t.id, status="archived")
            archived += 1
    print(f"archived {archived} finished task(s); {len(board.tasks('todo'))} still queued")
    return 0


def cmd_merge(args) -> int:
    """The reviewer's step: merge one finished task, but only if it still passes."""
    board = Board(REPO / "team" / "board.json")
    task = board.get(args.task_id)
    if task is None:
        print(f"no task {args.task_id}")
        return 2
    if task.status != "review":
        print(f"{task.id} is {task.status}; only a task in review can be merged")
        return 2
    wt = REPO / ".wt" / task.id
    if not wt.exists():
        print(f"worktree for {task.id} is gone; nothing to merge")
        return 2

    check = selfcheck.run(wt)
    if not check["ok"]:
        print(f"refusing to merge {task.id}: {check['summary']}")
        for r in check["results"]:
            print(f"  {r['check']}: {r['passed']} {r['tail'][-1] if r['tail'] else ''}")
        return 1

    merged = subprocess.run(["git", "merge", "--no-ff", "-m",
                             f"Merge {task.branch} (reviewed: check green)", task.branch],
                            cwd=str(REPO), capture_output=True, text=True)
    if merged.returncode != 0:
        print(f"merge failed, resolve by hand:\n{merged.stdout}\n{merged.stderr}")
        return 1
    board.update(task.id, status="done")
    print(f"merged {task.branch} into the current branch; {task.id} is done")
    return 0


def cmd_clean(args) -> int:
    """Remove the worktrees and branches of finished tasks."""
    from team import worktree

    board = Board(REPO / "team" / "board.json")
    removed = 0
    for task in board.tasks():
        if task.status in ("done", "archived", "blocked"):
            worktree.remove(REPO, task.id, delete_branch=task.status in ("done", "archived"))
            removed += 1
    subprocess.run(["git", "worktree", "prune"], cwd=str(REPO), capture_output=True)
    print(f"cleaned {removed} finished task worktree(s)")
    return 0


def _adapter_kwargs(args) -> dict | None:
    """Only pass what the chosen adapter understands."""
    kw = {}
    if getattr(args, "agent", None) and args.adapter == "cli":
        kw["agent"] = args.agent
    if getattr(args, "model", None) and args.adapter == "openai":
        kw["model"] = args.model
    return kw or None


def cmd_run(args) -> int:
    runner = Runner(REPO, adapter=args.adapter, parallel=args.parallel,
                    adapter_kwargs=_adapter_kwargs(args))
    reclaimed = runner.board.reclaim_stale()
    if reclaimed:
        print(f"reclaimed {len(reclaimed)} abandoned claim(s): {', '.join(reclaimed)}")
    print(f"run {runner.run_id} adapter={args.adapter} parallel={args.parallel}")
    for _ in range(args.rounds):
        res = runner.drain()
        if not res:
            # nothing claimable: give the blocked tasks their retry before giving up
            if runner.retry_blocked() == 0:
                break
            continue
        for r in res:
            print(f"  {r['id']:<12} {r['status']:<8} {r.get('commit') or '-':<9} {r.get('check', '')}")
        if runner.retry_blocked() == 0:
            break
    print(review.build(REPO))
    return 0


def cmd_overnight(args) -> int:
    """Unattended pass: run the queue, then write the morning review."""
    start = time.time()
    if args.until:
        hour, minute = (int(x) for x in args.until.split(":"))
        now = time.localtime(start)
        target = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, hour, minute, 0, 0, 0, -1))
        if target <= start:                       # a time already past today means tomorrow
            target += 24 * 3600
        args.max_minutes = max(1, int((target - start) / 60))
        print(f"running until {args.until} ({args.max_minutes} minutes)")
    runner = Runner(REPO, adapter=args.adapter, parallel=args.parallel,
                    adapter_kwargs=_adapter_kwargs(args))
    (runner.logdir / "overnight-start.txt").write_text(
        f"started {time.strftime('%Y-%m-%d %H:%M:%S')} adapter={args.adapter} "
        f"parallel={args.parallel}\n")
    deadline = start + args.max_minutes * 60
    rounds = 0
    while time.time() < deadline:
        rounds += 1
        reclaimed = runner.board.reclaim_stale()
        if reclaimed:
            print(f"reclaimed {len(reclaimed)} abandoned claim(s): {', '.join(reclaimed)}")
        res = runner.drain()
        if not res and runner.retry_blocked() == 0:
            break
        time.sleep(args.cooldown)
    check = selfcheck.run(REPO, checks=runner.checks)
    selfcheck.write_report(REPO, check)
    text = review.build(REPO, runner.run_id)
    (runner.logdir / "overnight-end.txt").write_text(
        f"finished {time.strftime('%Y-%m-%d %H:%M:%S')} rounds={rounds} "
        f"selfcheck={check['summary']}\n")
    print(text)
    return 0 if check["ok"] else 1


def cmd_morning(args) -> int:
    print(review.build(REPO, args.run))
    return 0


def cmd_records(args) -> int:
    """Receipts: write them for runs already in logs/, rebuild the index, or check them."""
    if args.backfill:
        made = records.backfill(REPO)
        print(f"wrote {len(made)} record(s) from logs/")
    if args.index or args.backfill:
        print(f"index: {records.index(REPO).relative_to(REPO)}")
    problems = records.verify(REPO)
    for problem in problems:
        print(f"  {problem}")
    print(f"{len(records.records(REPO))} record(s); {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_check(args) -> int:
    res = selfcheck.run(REPO)
    path = selfcheck.write_report(REPO, res)
    print(f"{res['summary']}\nreport: {path}")
    return 0 if res["ok"] else 1


def main(argv=None) -> int:
    global REPO
    REPO = Path(os.environ.get("TEAM_REPO") or Path(__file__).resolve().parent.parent)
    ap = argparse.ArgumentParser(prog="teamctl", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    doc_p = sub.add_parser("doctor", help="preflight: what is installed, and what to install")
    doc_p.add_argument("--agent", default="claude", help="which worker CLI to look for")
    doc_p.add_argument("--audio", action="store_true", help="also look for the audio tools")
    doc_p.add_argument("--json", action="store_true", help="machine-readable")
    doc_p.set_defaults(fn=cmd_doctor)

    demo_p = sub.add_parser("demo", help="three tasks in a scratch clone: one lands, two are refused")
    demo_p.add_argument("--keep", action="store_true", help="keep the scratch clone and print its path")
    demo_p.set_defaults(fn=cmd_demo)

    stats_p = sub.add_parser("stats", help="the environment's numbers, read from logs/")
    stats_p.add_argument("--json", action="store_true", help="machine-readable")
    stats_p.set_defaults(fn=cmd_stats)
    sub.add_parser("board", help="show the queue").set_defaults(fn=cmd_board)
    plan_p = sub.add_parser("plan", help="seed the queue from team/backlog.json")
    plan_p.add_argument("--fresh", action="store_true",
                        help="clear the board first, so a reviewer can watch the run from the start")
    plan_p.set_defaults(fn=cmd_plan)
    sub.add_parser("check", help="run lint+tests+evals").set_defaults(fn=cmd_check)
    rec_p = sub.add_parser("records", help="receipts: a record per executed task, and an index")
    rec_p.add_argument("--backfill", action="store_true",
                       help="write records for the runs already sitting in logs/")
    rec_p.add_argument("--index", action="store_true", help="rebuild team/runs/INDEX.md")
    rec_p.set_defaults(fn=cmd_records)
    sub.add_parser("reset", help="archive finished tasks (for a clean demo run)"
                   ).set_defaults(fn=cmd_reset)
    sub.add_parser("clean", help="remove worktrees of finished tasks").set_defaults(fn=cmd_clean)

    p = sub.add_parser("merge", help="merge one task that is in review")
    p.add_argument("task_id")
    p.set_defaults(fn=cmd_merge)

    for name, fn, helptext in (("run", cmd_run, "work the queue now"),
                               ("overnight", cmd_overnight, "unattended pass + morning review")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--adapter", default="stub", choices=["stub", "cli", "openai"])
        p.add_argument("--agent", default=None, help="claude|codex|aider (cli adapter)")
        p.add_argument("--model", default=None, help="model id (openai adapter; else TEAM_MODEL)")
        p.add_argument("--parallel", type=int, default=4)
        p.set_defaults(fn=fn)
        if name == "run":
            p.add_argument("--rounds", type=int, default=6)
        else:
            p.add_argument("--max-minutes", type=int, default=180)
            p.add_argument("--until", default=None,
                           help="stop at this local time instead, e.g. 07:00")
            p.add_argument("--cooldown", type=float, default=5.0)

    p = sub.add_parser("morning", help="print the morning review")
    p.add_argument("--run", default=None)
    p.set_defaults(fn=cmd_morning)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
