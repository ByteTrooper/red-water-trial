"""Does the gate actually catch anything? Break the repo ten ways and find out.

Every defect below is a real way this code could be wrong: a disabled lease check, an
inverted comparison, a merge that skips the gate. For each one the script applies the
change, runs the same check a human runs, and requires it to go red. Then it restores the
file and moves on. A defect that survives is reported as a miss, not quietly dropped from
the set: the misses are the finding.

    python scripts/gate_selftest.py            # all ten
    python scripts/gate_selftest.py --only 1,2 # a subset, useful when time is short

It refuses to run on a dirty tree, so it cannot overwrite work in progress. Results are
written to logs/gate-selftest.json as it goes.
"""
from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "logs" / "gate-selftest.json"

# (name, file, the exact text to replace, the text to put there, why it matters)
DEFECTS = [
    ("lease scope check disabled", "team/board.py",
     "                if _overlaps(target.files, t.files):",
     "                if False:  # injected",
     "two agents could hold the same file at once"),
    ("wake gate never matches", "redwater/wake.py",
     "                if i + count > len(words):",
     "                if True:  # injected",
     "the device would never wake, or wake on anything"),
    ("barge-in comparison inverted", "redwater/bargein.py",
     "        if rms > effective:",
     "        if rms < effective:  # injected",
     "the device would stop on silence and ignore a real cut-in"),
    ("persona router always secretary", "redwater/personas.py",
     "        if pm_hits and pm_hits >= sec_hits:",
     "        if False and pm_hits >= sec_hits:  # injected",
     "a business question would get the fast secretary's answer"),
    ("summary loses decisions", "redwater/summary.py",
     '    if DECISION.search(text) and not NEGATED.search(text) and text.lower() != "agreed":',
     '    if False and DECISION.search(text):  # injected',
     "the meeting summary would drop what was decided"),
    ("approval never executes the action", "redwater/tools.py",
     "        return self._execute(a)",
     "        return a  # injected",
     "the user approves and nothing happens"),
    ("reconnect loses the conversation", "redwater/server.py",
     "        if client_id in app.state.sessions:",
     "        if False:  # injected",
     "a dropped socket would restart the conversation instead of resuming it"),
    ("merge path skips the gate", "team/cli.py",
     "    check = selfcheck.run(wt)",
     '    check = {"ok": True, "summary": "skipped", "results": []}  # injected',
     "a task that fails the check could be merged anyway"),
    ("stop clock reports zero", "redwater/session.py",
     "        stop_ms = max(0.0, t_ms - self._t_cut_in)",
     "        stop_ms = 0.0  # injected",
     "the headline stop number would be a lie that looks perfect"),
    ("lint is broken", "redwater/config.py",
     "import os",
     "import os\nimport shutil  # injected, unused",
     "style rot nobody notices until the diff is unreadable"),
]


def run_gate(limit: int) -> tuple[int, str]:
    """Run the check a human runs. A check that hangs is not green either, so a timeout
    counts as caught and says so."""
    try:
        proc = subprocess.run([sys.executable, "-m", "team.cli", "check"],
                              cwd=str(REPO), capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return 124, f"check did not finish in {limit}s"
    summary = ""
    for line in (proc.stdout or "").splitlines():
        if line.startswith(("lint=", "report:")):
            summary += line.split("=")[-1].split("/")[-1] + " "
    return proc.returncode, (summary.strip() or (proc.stderr or "").strip().splitlines()[-1:] or [""])[0]


def clean_tree() -> bool:
    # the run logs are the script's own output; anything else modified is somebody's work
    proc = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                          cwd=str(REPO), capture_output=True, text=True)
    dirty = [ln for ln in proc.stdout.splitlines() if " logs/" not in ln]
    return not dirty


def _write(rows: list[dict], chosen) -> None:
    """Write as we go, so a run that is cut short still leaves its evidence."""
    RESULTS.parent.mkdir(exist_ok=True)
    previous = []
    if RESULTS.exists():
        try:
            done = {r["n"] for r in rows}
            previous = [r for r in json.loads(RESULTS.read_text()).get("rows", [])
                        if r["n"] not in done]
        except json.JSONDecodeError:
            previous = []
    payload = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "rows": sorted(previous + rows, key=lambda r: r["n"])}
    RESULTS.write_text(json.dumps(payload, indent=2) + "\n")


def apply(defect) -> None:
    name, rel, old, new, _ = defect
    path = REPO / rel
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"{rel}: expected exactly one match for the anchor, found {text.count(old)}")
    path.write_text(text.replace(old, new))


def restore(rel: str) -> None:
    subprocess.run(["git", "checkout", "--", rel], cwd=str(REPO), check=True,
                   capture_output=True, text=True)


_current: dict = {"file": None}


def _restore_and_exit(signum, frame) -> None:
    """Never leave the tree broken: a killed run puts the file back first."""
    if _current["file"]:
        restore(_current["file"])
    print(f"\n  interrupted (signal {signum}); {_current['file']} restored")
    raise SystemExit(130)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated defect numbers, 1-based")
    ap.add_argument("--timeout", type=int, default=45, help="seconds allowed per check")
    args = ap.parse_args()

    if not clean_tree():
        print("the working tree is dirty; commit or stash first, this script edits files")
        return 2

    chosen = list(enumerate(DEFECTS, start=1))
    if args.only:
        wanted = {int(x) for x in args.only.split(",") if x.strip()}
        chosen = [(i, d) for i, d in chosen if i in wanted]

    signal.signal(signal.SIGTERM, _restore_and_exit)
    signal.signal(signal.SIGINT, _restore_and_exit)

    rows = []
    for number, defect in chosen:
        name, rel = defect[0], defect[1]
        try:
            apply(defect)
        except RuntimeError as exc:
            rows.append({"n": number, "defect": name, "file": rel, "result": "not applied",
                         "detail": str(exc)})
            print(f"  {number:>2}. {name:<36} NOT APPLIED  {exc}")
            continue
        _current["file"] = rel
        t0 = time.time()
        try:
            code, summary = run_gate(args.timeout)
        finally:
            restore(rel)
            _current["file"] = None
        took = round(time.time() - t0, 1)
        caught = code != 0
        rows.append({"n": number, "defect": name, "file": rel,
                     "result": "caught" if caught else "MISSED",
                     "note": "check timed out, which is not green" if code == 124 else "",
                     "exit": code, "summary": summary, "seconds": took})
        print(f"  {number:>2}. {name:<36} {'caught' if caught else 'MISSED':<7} "
              f"{took:>5.1f}s  {summary}", flush=True)
        _write(rows, chosen)

    _write(rows, chosen)

    caught = sum(1 for r in rows if r["result"] == "caught")
    missed = [r for r in rows if r["result"] != "caught"]
    print(f"\n  {caught} injected, {caught} caught, {len(missed)} missed -> {RESULTS.relative_to(REPO)}")
    return 0 if not missed else 1


if __name__ == "__main__":
    sys.exit(main())
