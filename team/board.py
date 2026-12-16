"""The task board.

One JSON file is the queue. Every mutation is a read-modify-write under an
exclusive lock, and every claim carries a *file scope lease*: the globs the task
is allowed to touch. Two live leases may not overlap, which is what stops two
agents from editing the same file at the same time.
"""
from __future__ import annotations

import fnmatch
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

TODO, DOING, REVIEW, DONE, BLOCKED = "todo", "doing", "review", "done", "blocked"
LIVE = (DOING, REVIEW)

# A worker refreshes its claim while it works. If it stops refreshing - the run was
# killed, the machine slept, the worker hung - the claim goes stale and the task goes
# back on the queue instead of holding its file scope forever.
LEASE_TTL_SECONDS = float(os.environ.get("TEAM_LEASE_TTL_MIN", "60")) * 60


@dataclass
class Task:
    id: str
    title: str
    role: str
    files: list[str]
    action: str = "noop"
    payload: dict = field(default_factory=dict)
    status: str = TODO
    owner: str | None = None
    branch: str | None = None
    attempts: int = 0
    notes: list[str] = field(default_factory=list)
    claimed_at: float | None = None
    finished_at: float | None = None
    commit: str | None = None
    lease: str | None = None      # the token that names one claim, and only one

    @classmethod
    def from_dict(cls, d: dict) -> Task:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


def _overlaps(a: list[str], b: list[str]) -> bool:
    """True if any pattern in a could match a path a pattern in b also matches.

    Comparison is literal-glob aware: we test each pattern against the other
    pattern's literal prefix and against the literal pattern itself, which is
    enough for scopes like `redwater/wake.py` and `redwater/*.py`.
    """
    for pa in a:
        for pb in b:
            if pa == pb:
                return True
            # a concrete path inside a directory glob
            if fnmatch.fnmatch(pa, pb) or fnmatch.fnmatch(pb, pa):
                return True
            da, db = pa.rsplit("/", 1)[0], pb.rsplit("/", 1)[0]
            if da == db and ("*" in pa or "*" in pb):
                return True
            if da.startswith(pb.rstrip("*").rstrip("/") + "/") or db.startswith(
                pa.rstrip("*").rstrip("/") + "/"
            ):
                return True
            # a bare directory name scopes everything under it
            if pb.startswith(pa.rstrip("/") + "/") or pa.startswith(pb.rstrip("/") + "/"):
                return True
    return False


def in_scope(rel: str, patterns: list[str]) -> bool:
    """True if a changed path is inside a task's file scope.

    One rule for the three places that read the same list: the board hands out the
    lease, the worker is told what it may touch, and the runner checks what changed.
    A pattern may be an exact path, a glob, or a directory whose whole subtree is in
    scope. A directory match needs the slash, so `docs` does not cover `docsx/`.
    """
    for pat in patterns:
        if not pat:
            continue
        if rel == pat or fnmatch.fnmatch(rel, pat):
            return True
        stem = pat.rstrip("*")
        if stem.endswith("/"):
            if rel.startswith(stem):
                return True
        elif rel.startswith(stem + "/"):
            return True
    return False


class Board:
    def __init__(self, path: str | Path = "team/board.json"):
        self.path = Path(path)

    # ---- storage -------------------------------------------------------
    def _read(self) -> dict:
        if not self.path.exists():
            return {"tasks": [], "version": 1}
        return json.loads(self.path.read_text() or '{"tasks": []}')

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        os.replace(tmp, self.path)

    def _locked(self):
        board = self

        class _Ctx:
            def __enter__(self_inner):
                self_inner.fh = open(str(board.path) + ".lock", "w")
                import fcntl

                fcntl.flock(self_inner.fh, fcntl.LOCK_EX)
                return self_inner

            def __exit__(self_inner, *exc):
                import fcntl

                fcntl.flock(self_inner.fh, fcntl.LOCK_UN)
                self_inner.fh.close()
                return False

        return _Ctx()

    # ---- reads ---------------------------------------------------------
    def tasks(self, status: str | None = None) -> list[Task]:
        ts = [Task.from_dict(d) for d in self._read()["tasks"]]
        return [t for t in ts if status is None or t.status == status]

    def get(self, task_id: str) -> Task | None:
        return next((t for t in self.tasks() if t.id == task_id), None)

    def live_leases(self) -> list[tuple[str, list[str]]]:
        return [(t.id, t.files) for t in self.tasks() if t.status in LIVE]

    # ---- writes --------------------------------------------------------
    def add(self, title: str, role: str, files: list[str], action: str = "noop",
            payload: dict | None = None, task_id: str | None = None) -> Task:
        with self._locked():
            data = self._read()
            tid = task_id or "t-" + uuid.uuid4().hex[:8]
            task = Task(id=tid, title=title, role=role, files=files, action=action,
                        payload=payload or {})
            data["tasks"].append(asdict(task))
            self._write(data)
            return task

    def claim(self, task_id: str, owner: str) -> Task | None:
        """Claim a task if no other live task holds an overlapping file scope."""
        with self._locked():
            data = self._read()
            tasks = [Task.from_dict(d) for d in data["tasks"]]
            target = next((t for t in tasks if t.id == task_id), None)
            if target is None or target.status != TODO:
                return None
            for t in tasks:
                if t.id == task_id or t.status not in LIVE:
                    continue
                if _overlaps(target.files, t.files):
                    return None
            target.status = DOING
            target.owner = owner
            target.branch = f"agent/{target.id}"
            target.attempts += 1
            target.claimed_at = time.time()
            # Every claim gets its own token. The owner name is not enough: after a
            # lease is reclaimed and handed on, the old worker still knows the task id
            # and its own name, and would otherwise be able to finish somebody else's
            # claim and overwrite the verdict on it.
            target.lease = uuid.uuid4().hex[:12]
            self._write({"tasks": [asdict(t) for t in tasks], "version": data.get("version", 1)})
            return target

    @staticmethod
    def _apply(target: Task, fields: dict, note: str | None = None) -> None:
        for k, v in fields.items():
            if hasattr(target, k):
                setattr(target, k, v)
        if fields.get("status") == DONE:
            target.finished_at = time.time()
        # A claim ends when the task leaves `doing`; the token goes with it, so a late
        # finish cannot be mistaken for the live one.
        if fields.get("status") and fields["status"] != DOING:
            target.lease = None
        if note:
            target.notes.append(f"{time.strftime('%H:%M:%S')} {note}")

    def update(self, task_id: str, **fields) -> Task | None:
        with self._locked():
            data = self._read()
            tasks = [Task.from_dict(d) for d in data["tasks"]]
            target = next((t for t in tasks if t.id == task_id), None)
            if target is None:
                return None
            self._apply(target, fields)
            self._write({"tasks": [asdict(t) for t in tasks], "version": data.get("version", 1)})
            return target

    def holds(self, task_id: str, lease: str | None) -> bool:
        """Is this claim still the live one?"""
        task = self.get(task_id)
        return bool(task and lease and task.status == DOING and task.lease == lease)

    def update_owned(self, task_id: str, lease: str | None, note: str | None = None,
                     **fields) -> Task | None:
        """Finish a claim, but only if this token still holds it.

        The handover case: worker A's claim went stale, the queue handed the task to
        worker B, and A then came back and tried to write its verdict. Without the
        token, A's `update(status="review", commit=...)` lands on B's claim and the
        board says the task is finished when B is still working. With it, A's write is
        refused and B's stands.
        """
        with self._locked():
            data = self._read()
            tasks = [Task.from_dict(d) for d in data["tasks"]]
            target = next((t for t in tasks if t.id == task_id), None)
            if target is None or not lease or target.lease != lease:
                return None
            self._apply(target, fields, note)
            self._write({"tasks": [asdict(t) for t in tasks], "version": data.get("version", 1)})
            return target

    def note(self, task_id: str, text: str) -> None:
        with self._locked():
            data = self._read()
            tasks = [Task.from_dict(d) for d in data["tasks"]]
            target = next((t for t in tasks if t.id == task_id), None)
            if target is not None:
                target.notes.append(f"{time.strftime('%H:%M:%S')} {text}")
            self._write({"tasks": [asdict(t) for t in tasks], "version": data.get("version", 1)})

    def touch(self, task_id: str, lease: str | None = None) -> bool:
        """Heartbeat: say the worker holding this task is still alive.

        With a lease, the beat only counts if it comes from the worker that holds the
        claim. A killed run leaves a heartbeat thread behind; without this, that thread
        keeps refreshing whoever holds the task now, so the second worker's death never
        looks stale. A caller with no lease is a local operator, not a worker.
        """
        with self._locked():
            data = self._read()
            tasks = [Task.from_dict(d) for d in data["tasks"]]
            target = next((t for t in tasks if t.id == task_id), None)
            if target is None or target.status != DOING:
                return False
            if lease is not None and target.lease != lease:
                return False
            target.claimed_at = time.time()
            self._write({"tasks": [asdict(t) for t in tasks], "version": data.get("version", 1)})
            return True

    def stale(self, ttl_seconds: float | None = None) -> list[Task]:
        """Claims nobody is refreshing any more."""
        ttl = LEASE_TTL_SECONDS if ttl_seconds is None else ttl_seconds
        cutoff = time.time() - ttl
        return [t for t in self.tasks(DOING) if (t.claimed_at or 0) < cutoff]

    def reclaim_stale(self, ttl_seconds: float | None = None) -> list[str]:
        """Put stale claims back on the queue, with the reason written on the task."""
        ids = []
        for task in self.stale(ttl_seconds):
            self.update(task.id, status=TODO, owner=None, lease=None)
            self.note(task.id, f"lease reclaimed after {int((time.time() - (task.claimed_at or 0)) / 60)} "
                               "min without a heartbeat: the worker holding it is gone")
            ids.append(task.id)
        return ids

    def claimable(self) -> list[Task]:
        """Tasks that could be claimed right now (no live scope overlap)."""
        live = self.live_leases()
        out = []
        for t in self.tasks(TODO):
            if not any(_overlaps(t.files, files) for _, files in live):
                out.append(t)
        return out

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for t in self.tasks():
            counts[t.status] = counts.get(t.status, 0) + 1
        return counts

    def render(self) -> str:
        rows = []
        for t in self.tasks():
            rows.append(f"{t.id:<12} {t.status:<8} {t.role:<9} {t.owner or '-':<12} {t.title}")
        head = f"{'id':<12} {'status':<8} {'role':<9} {'owner':<12} title"
        body = "\n".join([head, "-" * len(head), *rows]) if rows else "board is empty"
        stale = self.stale()
        if stale:
            body += (f"\n\n{len(stale)} claim(s) look abandoned (no heartbeat for "
                     f"{int(LEASE_TTL_SECONDS / 60)} min): {', '.join(t.id for t in stale)}."
                     " `teamctl run` puts them back on the queue.")
        return body
