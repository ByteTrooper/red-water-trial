"""A deterministic worker with no model in it.

It exists so the harness can be tested and so `make check` passes on a clone with
no keys. It performs real, checkable file work described by the task payload:

    {"write": {"docs/example.md": "text"}, "append": {"context/DECISIONS.md": "..."}}
    {"touch_module": "redwater/foo.py"}   # creates a stub module that passes lint

It is *not* an AI agent and the logs say so.
"""
from __future__ import annotations

from pathlib import Path

from .base import Adapter, Result


class StubAdapter(Adapter):
    name = "stub"
    worker = "deterministic stub, no model"

    def run(self, role: str, task: dict, prompt: str, workdir: Path, timeout: int = 1800) -> Result:
        payload = task.get("payload", {}) or {}
        written: list[str] = []
        log = [f"[stub] role={role} task={task['id']} action={task.get('action')}"]
        scope = task.get("files") or ["**"]

        def allowed(rel: str) -> bool:
            from fnmatch import fnmatch

            return any(fnmatch(rel, pat) or rel == pat or rel.startswith(pat.rstrip("*"))
                       for pat in scope)

        for rel, text in (payload.get("write") or {}).items():
            if not allowed(rel):
                return Result(False, f"refused: {rel} is outside the task scope {scope}",
                              "\n".join(log))
            p = workdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            written.append(rel)
            log.append(f"[stub] wrote {rel} ({len(text)} bytes)")

        for rel, text in (payload.get("append") or {}).items():
            if not allowed(rel):
                return Result(False, f"refused: {rel} is outside the task scope {scope}",
                              "\n".join(log))
            p = workdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            existing = p.read_text() if p.exists() else ""
            if text and text in existing:
                # a re-run of the backlog must not stack the same paragraph twice
                log.append(f"[stub] {rel} already has this block; left it alone")
                continue
            with p.open("a") as fh:
                fh.write(text)
            written.append(rel)
            log.append(f"[stub] appended to {rel}")

        if payload.get("run_check"):
            from team import selfcheck

            res = selfcheck.run(workdir)
            log.append(f"[stub] selfcheck: {res['ok']} {res.get('summary', '')}")
            if not res["ok"]:
                return Result(False, "selfcheck failed", "\n".join(log), written)

        return Result(True, f"stub completed {len(written)} file write(s)", "\n".join(log), written)
