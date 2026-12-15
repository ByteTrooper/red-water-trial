"""Receipts: what the team ran, in files you can read without the machine.

`logs/run-<id>/` is the runner's working directory. It is written while the run
happens - an events file, one log per task, the prompt each worker was given - and
then nobody reads it again. This module turns each executed task into a record under
`team/runs/`: the transcript the worker actually produced, the facts the gate
measured, and the verdict the reviewer reached. `team/runs/INDEX.md` is generated
from the records, so it cannot drift from them.

Nothing here invents text. A task whose adapter produced no output gets a record
that says so, and the index repeats it rather than leaving a blank column.

The reviewer that always runs is the gate: lint, tests, evals, the task's file scope,
and the suppression check. A model reviewer can be configured on top of it; the
record names which one decided, because "approved" means something different coming
from a rule than from a judgement.
"""
from __future__ import annotations

import ast
import json
import subprocess
import time
from pathlib import Path

RECORDS = "team/runs"
MARK = "<!-- record"
END = "-->"
APPROVE, CHANGES = "APPROVE", "CHANGES"


# ---- reading a record back ------------------------------------------------
def parse(path: str | Path) -> dict | None:
    """The facts block at the top of a record, or None if it has none."""
    text = Path(path).read_text(encoding="utf-8")
    if not text.startswith(MARK):
        return None
    block = text.split(END, 1)[0][len(MARK):]
    try:
        return json.loads(block)
    except json.JSONDecodeError:
        return None


def records(repo: str | Path) -> list[Path]:
    root = Path(repo) / RECORDS
    return sorted(p for p in root.glob("run-*/*.md") if p.name != "INDEX.md")


# ---- the verdict ----------------------------------------------------------
def verdict_for(*, status: str, files_changed, out_of_scope, silenced_tests,
                selfcheck: str, reviewer: str | None = None) -> dict:
    """The reviewer's decision on one task, from what the gate measured.

    A green gate is necessary and never sufficient on its own for a merge - a human
    still reads the diff - but a task the gate stopped is a task the reviewer returns.
    """
    reasons = []
    if silenced_tests:
        reasons.append("the worker silenced a failing test: " + silenced_tests[0])
    if out_of_scope:
        reasons.append("the worker wrote outside its scope: " + ", ".join(out_of_scope))
    if not files_changed:
        reasons.append("the worker changed no files")
    if "FAIL" in selfcheck:
        reasons.append("the gate is not green: " + selfcheck)
    if status == "blocked" and not reasons:
        reasons.append("the run marked it blocked")
    by = reviewer or "gate: lint, tests, evals, scope, suppression"
    if reasons:
        return {"verdict": CHANGES, "by": by, "reason": "; ".join(reasons)}
    return {"verdict": APPROVE, "by": by, "reason": "the gate is green: " + selfcheck}


# ---- writing one record ---------------------------------------------------
def path_for(repo: str | Path, run_id: str, task_id: str) -> Path:
    return Path(repo) / RECORDS / run_id / f"{task_id}.md"


def _quote(text: str, limit: int = 20000) -> str:
    if len(text) > limit:
        text = text[:limit] + f"\n[... {len(text) - limit} more characters]"
    return text


def write_task(repo: str | Path, *, run_id: str, adapter: str, worker: str,
               task_id: str, title: str, role: str, status: str, duration_s: float,
               files_changed, out_of_scope, silenced_tests, selfcheck: str,
               check_results, commit: str, worker_log: str, prompt: str = "",
               prompt_path: str = "", reviewer: str | None = None,
               recorded_from: str = "") -> Path:
    """Write the record for one executed task and return its path."""
    facts = {
        "run": run_id,
        "task": task_id,
        "title": title,
        "role": role,
        "adapter": adapter,
        "worker": worker,
        "status": status,
        "duration_s": duration_s,
        "commit": commit or None,
        "files_changed": list(files_changed),
        "out_of_scope": list(out_of_scope),
        "silenced_tests": list(silenced_tests),
        "selfcheck": selfcheck,
        "prompt": prompt_path or None,
        "recorded": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "recorded_from": recorded_from or f"logs/{run_id}",
    }
    log = (worker_log or "").strip("\n")
    facts["transcript"] = "present" if log else "missing"
    if not log:
        facts["transcript_note"] = (f"the {adapter} adapter produced no output for this task, "
                                    "so there is no transcript to show")
    facts["verdict"] = verdict_for(status=status, files_changed=files_changed,
                                   out_of_scope=out_of_scope, silenced_tests=silenced_tests,
                                   selfcheck=selfcheck, reviewer=reviewer)

    out = path_for(repo, run_id, task_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    v = facts["verdict"]
    lines = [
        MARK,
        json.dumps(facts, indent=2, ensure_ascii=False),
        END,
        "",
        f"# {task_id} - {title}",
        "",
        f"**{status}** · {role} · {worker} · {duration_s}s"
        + (f" · commit `{commit}`" if commit else " · no commit"),
        "",
        f"**Verdict: {v['verdict']}** by {v['by']} - {v['reason']}",
        "",
        "## What the worker produced",
        "",
    ]
    if log:
        lines += ["```text", _quote(log), "```"]
    else:
        lines += [f"No transcript. {facts['transcript_note']}."]
    lines += ["", "## What the gate measured", "", f"`{selfcheck}`", ""]
    if check_results:
        lines += ["```json", _quote(json.dumps(check_results, indent=2)), "```", ""]
    lines += ["## What the worker was asked", ""]
    if prompt_path:
        lines += [f"Full prompt: `{prompt_path}` (committed with the run).", ""]
    if prompt:
        lines += ["```text", _quote(prompt), "```", ""]
    elif not prompt_path:
        lines += ["The prompt for this task was not kept.", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


# ---- turning an existing run directory into records -----------------------
def _parse_task_log(text: str) -> tuple[dict, str, str]:
    head, _, rest = text.partition("--- worker log ---")
    body, _, detail = rest.partition("--- selfcheck detail ---")
    facts: dict = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            facts[key.strip()] = value.strip()
    return facts, body.strip("\n"), detail.strip("\n")


def _literal(text: str, fallback):
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return fallback


ADAPTERS = {
    "stub": ("stub", "deterministic stub, no model"),
    "openai": ("openai", "HTTP model (openai adapter)"),
    "cli": ("cli", "external CLI (cli adapter)"),
}


def _who(meta: dict, role_line: str, body: str) -> tuple[str, str]:
    """Which adapter and worker ran this task, from the run file or the log itself.

    The oldest runs predate run.json, so the owner prefix the runner wrote into the
    log ("owner: stub-304") is what says who worked. Naming it wrongly would make the
    index claim a model ran something a stub wrote, which is the one thing a receipt
    must not do.
    """
    if meta.get("adapter"):
        return meta["adapter"], meta.get("worker") or "unknown"
    owner = role_line.split("owner:", 1)[1].strip() if "owner:" in role_line else ""
    key = owner.split("-", 1)[0] if owner else ""
    if key not in ADAPTERS:
        key = "openai" if "[openai]" in body else ("stub" if "[stub]" in body else "")
    return ADAPTERS.get(key, ("unknown", "unknown"))


def _task_block(prompt_path: Path) -> str:
    """The task section of the prompt the worker was given, verbatim."""
    if not prompt_path.exists():
        return ""
    text = prompt_path.read_text(encoding="utf-8")
    marker = "===== your task ====="
    return text.split(marker, 1)[1].strip() if marker in text else ""


def write_run(repo: str | Path, run_dir: str | Path) -> list[Path]:
    """Build records for every task a finished run directory says it executed."""
    repo, run_dir = Path(repo), Path(run_dir)
    events = run_dir / "events.jsonl"
    if not events.exists():
        return []
    meta = {}
    if (run_dir / "run.json").exists():
        meta = json.loads((run_dir / "run.json").read_text())
    finished = [json.loads(line) for line in events.read_text().splitlines()
                if line.strip() and json.loads(line).get("event") == "finish"]
    written = []
    for event in finished:
        task_id = event["id"]
        log_file = run_dir / f"{task_id}.log"
        prompt_file = run_dir / f"{task_id}.prompt.md"
        if not log_file.exists():
            adapter, worker = _who(meta, "", "")
            written.append(write_task(
                repo, run_id=run_dir.name, adapter=adapter, worker=worker, task_id=task_id,
                title="(title not kept)", role="unknown", status=event.get("status", "unknown"),
                duration_s=event.get("duration_s", 0), files_changed=[],
                out_of_scope=event.get("out_of_scope") or [], silenced_tests=[],
                selfcheck=event.get("check", ""), check_results=[], commit=event.get("commit", ""),
                worker_log="", prompt_path=str(prompt_file.relative_to(repo))
                if prompt_file.exists() else "",
                prompt=_task_block(prompt_file),
                recorded_from=f"logs/{run_dir.name} (backfilled)"))
            continue
        facts, body, detail = _parse_task_log(log_file.read_text())
        head = facts.get("task", "")
        title = head.split(" ", 1)[1] if " " in head else head
        role_line = facts.get("role", "")
        adapter, worker = _who(meta, role_line, body)
        written.append(write_task(
            repo, run_id=run_dir.name, adapter=adapter, worker=worker, task_id=task_id,
            title=title or "(no title)", role=role_line.split(" owner:")[0] or "unknown",
            status=event.get("status", "unknown"),
            duration_s=event.get("duration_s", 0),
            files_changed=_literal(facts.get("files changed", "[]"), []),
            out_of_scope=_literal(facts.get("out of scope", "[]"), []),
            silenced_tests=_literal(facts.get("silenced tests", "[]"), []),
            selfcheck=facts.get("selfcheck", event.get("check", "")),
            check_results=_literal(detail, []),
            commit=event.get("commit", ""), worker_log=body,
            prompt_path=str(prompt_file.relative_to(repo)) if prompt_file.exists() else "",
            prompt=_task_block(prompt_file),
            recorded_from=f"logs/{run_dir.name} (backfilled from the run's own log)"))
    return written


def backfill(repo: str | Path) -> list[Path]:
    repo = Path(repo)
    written: list[Path] = []
    for run_dir in sorted((repo / "logs").glob("run-*")):
        written += write_run(repo, run_dir)
    return written


# ---- the index ------------------------------------------------------------
def render(repo: str | Path) -> str:
    """The index text, built from the records on disk."""
    repo = Path(repo)
    found = []
    for path in records(repo):
        facts = parse(path)
        if facts:
            found.append((path, facts))
    found.sort(key=lambda item: (item[1].get("run", ""), item[1].get("task", "")))
    runs = sorted({f["run"] for _, f in found})
    models = {f.get("adapter") for _, f in found if f.get("adapter") not in (None, "stub")}
    approved = sum(1 for _, f in found if (f.get("verdict") or {}).get("verdict") == APPROVE)
    returned = sum(1 for _, f in found if (f.get("verdict") or {}).get("verdict") == CHANGES)
    lines = [
        "# Team runs",
        "",
        "Generated by `python -m team.records --index` from the records in this directory.",
        "Do not edit it by hand: it is rebuilt from the records, so a record that is not",
        "here is not a run that happened.",
        "",
        f"{len(found)} task record(s) across {len(runs)} run(s). "
        f"Gate approved {approved}, returned {returned}. "
        f"{len(models)} run(s) used a model worker; the rest used the deterministic stub.",
        "",
        "| run | task | role | worker | status | verdict | commit | transcript |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for path, f in found:
        v = f.get("verdict") or {}
        transcript = f.get("transcript", "missing")
        if transcript == "missing":
            transcript = "missing (the adapter produced no output)"
        lines.append(
            f"| `{f['run']}` | [`{f['task']}`]({path.parent.name}/{path.name}) {f.get('title', '')} "
            f"| {f.get('role', '')} | {f.get('worker', '')} | {f.get('status', '')} "
            f"| **{v.get('verdict', 'none')}** | {('`' + f['commit'] + '`') if f.get('commit') else '-'} "
            f"| {transcript} |")
    lines += [
        "",
        "A verdict of CHANGES is the environment working, not a failed night: read the",
        "reason in the record before reading it as one. The record for each task holds the",
        "worker's own output and the gate's measurement of it.",
        "",
    ]
    return "\n".join(lines)


def index(repo: str | Path) -> Path:
    """Rewrite team/runs/INDEX.md from the records on disk."""
    repo = Path(repo)
    out = repo / RECORDS / "INDEX.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(repo), encoding="utf-8")
    return out


# ---- the gate -------------------------------------------------------------
def _tracked(repo: Path) -> set[str] | None:
    try:
        proc = subprocess.run(["git", "ls-files", RECORDS], cwd=str(repo),
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return {line.strip() for line in proc.stdout.splitlines() if line.strip()}


def verify(repo: str | Path) -> list[str]:
    """Everything that makes the receipts incomplete. An empty list is the pass."""
    repo = Path(repo)
    problems: list[str] = []
    on_disk = {p.relative_to(repo).as_posix(): p for p in records(repo)}
    by_key: dict[tuple[str, str], Path] = {}
    for rel, path in on_disk.items():
        facts = parse(path)
        if facts is None:
            problems.append(f"{rel}: no facts block, so it is not a record")
            continue
        by_key[(facts.get("run", ""), facts.get("task", ""))] = path
        verdict = (facts.get("verdict") or {}).get("verdict")
        if verdict not in (APPROVE, CHANGES):
            problems.append(f"{rel}: no reviewer verdict")
        if facts.get("transcript") == "missing" and not facts.get("transcript_note"):
            problems.append(f"{rel}: no transcript and no reason given for the gap")

    for events in sorted((repo / "logs").glob("run-*/events.jsonl")):
        run_id = events.parent.name
        for line in events.read_text().splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("event") != "finish":
                continue
            if (run_id, event.get("id")) not in by_key:
                problems.append(f"{run_id}: {event.get('id')} finished but has no record in "
                                f"{RECORDS}/; run `python -m team.records --backfill`")

    index_path = repo / RECORDS / "INDEX.md"
    if on_disk and not index_path.exists():
        problems.append(f"{RECORDS}/INDEX.md is missing; run `python -m team.records --index`")
    elif on_disk and index_path.read_text(encoding="utf-8") != render(repo):
        problems.append(f"{RECORDS}/INDEX.md does not match the records; "
                        "run `python -m team.records --index` and commit it")

    tracked = _tracked(repo)
    if tracked is not None:
        for rel in sorted(on_disk):
            if rel not in tracked:
                problems.append(f"{rel}: not committed. A record nobody committed is not a receipt")
        if index_path.exists() and f"{RECORDS}/INDEX.md" not in tracked:
            problems.append(f"{RECORDS}/INDEX.md: not committed")
    return problems


def commit(repo: str | Path, paths, message: str) -> str:
    """Commit exactly these paths, and nothing else that happens to be staged.

    `git commit -- <paths>` writes the working-tree content of those paths only, so a
    receipt cannot sweep up whatever else the operator has in progress. The index lock
    is retried: two workers finishing at once both want to write a record.
    """
    repo = Path(repo)
    rels = [Path(p).resolve().relative_to(repo).as_posix() for p in paths]
    subprocess.run(["git", "add", "--", *rels], cwd=str(repo), check=True, capture_output=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *rels], cwd=str(repo),
                           capture_output=True, text=True).stdout.strip()
    if not dirty:
        return ""
    for attempt in range(3):
        proc = subprocess.run(["git", "commit", "-m", message, "--", *rels], cwd=str(repo),
                              capture_output=True, text=True)
        if proc.returncode == 0:
            return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(repo),
                                  capture_output=True, text=True).stdout.strip()
        if "index.lock" not in (proc.stderr + proc.stdout):
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
        time.sleep(0.3 * (attempt + 1))
    raise RuntimeError("could not commit the record: the git index stayed locked")


def main(argv=None) -> int:
    import argparse
    import os

    repo = Path(os.environ.get("TEAM_REPO") or Path(__file__).resolve().parent.parent)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backfill", action="store_true", help="write records for runs already in logs/")
    ap.add_argument("--index", action="store_true", help="rebuild team/runs/INDEX.md")
    ap.add_argument("--verify", action="store_true", help="fail if a finished task has no record")
    args = ap.parse_args(argv)
    if args.backfill:
        made = backfill(repo)
        print(f"wrote {len(made)} record(s) from logs/")
    if args.index or args.backfill:
        print(f"index: {index(repo).relative_to(repo)}")
    problems = verify(repo)
    for problem in problems:
        print(f"  {problem}")
    print(f"{len(records(repo))} record(s); {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
