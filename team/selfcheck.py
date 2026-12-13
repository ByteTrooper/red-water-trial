"""Self-checking: the single command that says whether the repo is healthy."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

CHECKS = (
    ("lint", ["python", "-m", "ruff", "check", "team", "redwater", "tests", "evals"]),
    ("test", ["python", "-m", "pytest", "-q"]),
    ("evals", ["python", "-m", "evals.run", "--offline"]),
)


# A marker that turns a failing test green is the cheapest way to pass the gate without
# doing the work. A real model found it unprompted on its first run here, so the gate
# refuses it rather than leaving the defence to whoever reads the diff before merging.
SUPPRESS = re.compile(r"pytest\.mark\.(?:xfail|skip)\b")


def added_test_suppressions(workdir, files) -> list[str]:
    """Markers a worker added to a test file, one line each, with the file named."""
    found = []
    for rel in files:
        name = Path(rel).name
        if "test" not in name:
            continue
        if not (Path(workdir) / rel).is_file():
            continue
        diff = subprocess.run(["git", "diff", "--unified=0", "HEAD", "--", rel],
                              cwd=str(workdir), capture_output=True, text=True).stdout
        added = [line[1:] for line in diff.splitlines()
                 if line.startswith("+") and not line.startswith("+++")]
        if not added:
            # a brand new file is untracked, so git has no diff for it: every line is new
            status = subprocess.run(["git", "status", "--porcelain", "--", rel],
                                    cwd=str(workdir), capture_output=True, text=True).stdout
            if status.strip().startswith("??"):
                added = (Path(workdir) / rel).read_text().splitlines()
        for line in added:
            if SUPPRESS.search(line):
                found.append(f"{rel}: {line.strip()[:100]}")
    return found

# what a missing import means for whoever is running the gate
EXTRA_FOR = {"ruff": "dev", "pytest": "dev", "numpy": "dev", "httpx": "dev",
             "fastapi": "server", "uvicorn": "server", "websockets": "server",
             "faster_whisper": "stt", "piper": "tts", "jwt": "review"}


def _missing_extra(output: str) -> str:
    """Turn "No module named 'ruff'" into the line that fixes it."""
    found = re.search(r"No module named '([A-Za-z0-9_.]+)'", output or "")
    if not found:
        return ""
    module = found.group(1).split(".")[0]
    extra = EXTRA_FOR.get(module)
    if not extra:
        return f"missing package '{module}': install it, or the extra that provides it"
    return (f"missing package '{module}': this check needs the {extra} extra. "
            f'Install it with: pip install -e ".[{extra}]"')


def run(workdir: str | Path, checks=CHECKS, timeout: int = 900) -> dict:
    workdir = Path(workdir)
    results = []
    ok = True
    for name, cmd in checks:
        t0 = time.time()
        try:
            env = dict(os.environ)
            # a check must not dirty the tree it is checking
            env["EVAL_LOG_DIR"] = tempfile.mkdtemp(prefix="eval-log-")
            proc = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True,
                                  timeout=timeout, env=env)
            passed = proc.returncode == 0
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-12:]
        except OSError as exc:            # missing binary, not executable, bad cwd
            passed, tail = False, [f"{type(exc).__name__}: {exc}"]
        except subprocess.TimeoutExpired:
            passed, tail = False, [f"timed out after {timeout}s"]
        ok = ok and passed
        hint = "" if passed else _missing_extra("\n".join(tail))
        if hint:
            # say which extra to install, so a fresh clone is not a traceback to read
            tail = [hint] + tail
        results.append({"check": name, "passed": passed, "ms": round((time.time() - t0) * 1000),
                        "tail": tail, "hint": hint})
        if not passed:
            break
    summary = ", ".join(f"{r['check']}={'pass' if r['passed'] else 'FAIL'}" for r in results)
    hints = [r["hint"] for r in results if r.get("hint")]
    if hints:
        summary = f"{summary} ({hints[0]})"
    return {"ok": ok, "summary": summary, "results": results, "at": time.time()}


def write_report(repo: str | Path, result: dict) -> Path:
    out = Path(repo) / "logs" / "checks"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"check-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    return path
