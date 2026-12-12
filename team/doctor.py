"""What is missing on this machine, asked before a run instead of during one.

A reviewer clones, installs and runs. When something is missing the failure should name the
missing thing and the command that fixes it, not surface as a traceback in the middle of a
task. Everything here is a check with a verdict and a next step.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

PASS, WARN, FAIL = "ok", "warn", "missing"


def _check(name: str, status: str, detail: str, fix: str = "") -> dict:
    return {"name": name, "status": status, "detail": detail, "fix": fix}


def _module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def collect(repo: str | Path, agent: str = "claude", needs_audio: bool = False) -> dict:
    repo = Path(repo)
    checks: list[dict] = []

    version = sys.version_info
    checks.append(_check(
        "python", PASS if version >= (3, 10) else FAIL,
        f"{version.major}.{version.minor}.{version.micro}",
        "" if version >= (3, 10) else "install Python 3.10 or newer"))

    checks.append(_check("git", PASS if shutil.which("git") else FAIL,
                         shutil.which("git") or "not on PATH",
                         "" if shutil.which("git") else "install git: the worktrees need it"))

    for module, fix in (("fastapi", 'pip install -e ".[server]"'),
                        ("uvicorn", 'pip install -e ".[server]"')):
        present = _module(module)
        checks.append(_check(module, PASS if present else WARN,
                             "importable" if present else "not installed",
                             "" if present else f"{fix} (only needed for make redwater)"))

    whisper = _module("faster_whisper")
    checks.append(_check("faster-whisper", PASS if whisper else WARN,
                         "importable" if whisper else "not installed",
                         "" if whisper else 'pip install -e ".[stt]" (or use the browser mic, '
                                            "or a hosted STT key)"))

    checks.append(_check("pytest", PASS if _module("pytest") else FAIL,
                         "importable" if _module("pytest") else "not installed",
                         "" if _module("pytest") else 'pip install -e ".[dev]"'))
    checks.append(_check("ruff", PASS if _module("ruff") else FAIL,
                         "importable" if _module("ruff") else "not installed",
                         "" if _module("ruff") else 'pip install -e ".[dev]"'))

    from team.adapters.cli import DEFAULT_CMDS

    worker = DEFAULT_CMDS.get(agent, "")
    binary = worker.split(" ")[0] if worker else ""
    found = shutil.which(binary) if binary else None
    checks.append(_check(
        f"worker ({agent})", PASS if found else WARN,
        found or f"{binary or agent} not on PATH",
        "" if found else "the stub adapter needs nothing; for a real worker install "
                         f"{binary or agent} or set TEAM_AGENT_CMD"))

    board = repo / "team" / "board.json"
    try:
        tasks = json.loads(board.read_text() or '{"tasks": []}')["tasks"] if board.exists() else []
        checks.append(_check("board", PASS, f"{len(tasks)} task(s) in {board.name}"))
    except json.JSONDecodeError as exc:
        checks.append(_check("board", FAIL, f"{board.name} is not valid JSON: {exc}",
                             "restore it from git: git checkout team/board.json"))

    logs = repo / "logs"
    writable = logs.exists() and logs.is_dir()
    if writable:
        try:
            probe = logs / ".write-probe"
            probe.write_text("x")
            probe.unlink()
        except OSError:
            writable = False
    checks.append(_check("logs writable", PASS if writable else FAIL,
                         str(logs), "" if writable else "the run log has nowhere to go"))

    recent = sorted((logs / "checks").glob("check-*.json")) if logs.exists() else []
    if recent:
        try:
            last = json.loads(recent[-1].read_text())
            checks.append(_check("last make check", PASS if last.get("ok") else WARN,
                                 f"{recent[-1].name}: {last.get('summary', '')}",
                                 "" if last.get("ok") else "run make check and read the failure"))
        except json.JSONDecodeError:
            checks.append(_check("last make check", WARN, f"{recent[-1].name} is unreadable"))
    else:
        checks.append(_check("last make check", WARN, "no check recorded yet", "run make check"))

    if needs_audio:
        import shutil as _sh

        mic = _sh.which("arecord") or _sh.which("sox")
        checks.append(_check("audio tools", PASS if mic else WARN,
                             mic or "no arecord/sox on PATH",
                             "" if mic else "the browser mic needs nothing; the scripts need sox "
                                            "or arecord"))

    failed = [c for c in checks if c["status"] == FAIL]
    warned = [c for c in checks if c["status"] == WARN]
    return {"ok": not failed, "checks": checks, "failed": len(failed), "warned": len(warned)}


def render(result: dict) -> str:
    lines = ["Preflight: what this machine has, and what to do about the rest", ""]
    for c in result["checks"]:
        mark = {PASS: "ok  ", WARN: "warn", FAIL: "MISS"}[c["status"]]
        lines.append(f"  [{mark}] {c['name']:<18} {c['detail']}")
        if c["fix"]:
            lines.append(f"         -> {c['fix']}")
    lines += ["", ("  Nothing blocking: the stub adapter runs the whole queue with no keys."
                   if result["ok"] else
                   f"  {result['failed']} blocking problem(s); fix those before a run.")]
    return "\n".join(lines)
