"""Parallel dispatch: claim, worktree, run, self-check, commit, hand to review.

The runner never trusts the worker's own claim of success. It asks git what
changed, runs the self-check itself, and only then moves the task to review.
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from team import board, records, selfcheck, worktree
from team.adapters import get_adapter
from team.agents import build_prompt
from team.board import LEASE_TTL_SECONDS, REVIEW, Board

MAX_ATTEMPTS = 2


class Runner:
    def __init__(self, repo: str | Path, adapter: str = "stub", parallel: int = 4,
                 adapter_kwargs: dict | None = None, checks=None):
        self.repo = Path(repo).resolve()
        self.board = Board(self.repo / "team" / "board.json")
        self.adapter = get_adapter(adapter, **(adapter_kwargs or {}))
        self.parallel = parallel
        self.checks = checks or selfcheck.CHECKS
        self.run_id = time.strftime("%Y%m%d-%H%M%S")
        self.logdir = self.repo / "logs" / f"run-{self.run_id}"
        self.logdir.mkdir(parents=True, exist_ok=True)
        self._events = self.logdir / "events.jsonl"
        self.started = time.strftime("%Y-%m-%dT%H:%M:%S")
        (self.logdir / "run.json").write_text(json.dumps({
            "adapter": self.adapter.name,
            "worker": self.adapter.worker,
            "parallel": self.parallel,
            "started": self.started,
        }, indent=2) + "\n")
        # re-entrant: a failure to write a receipt is logged from inside the
        # receipt's own critical section, and a plain Lock deadlocks there.
        self._lock = threading.RLock()

    def _start_heartbeat(self, task_id: str, lease: str | None = None):
        """Refresh the claim while the worker runs, so a slow task is not mistaken for
        a dead one. A worker that dies stops refreshing and its lease goes stale."""
        stop = threading.Event()

        def beat():
            interval = max(5.0, LEASE_TTL_SECONDS / 3)
            while not stop.wait(interval):
                try:
                    if not self.board.touch(task_id, lease):
                        return
                except OSError:
                    return

        threading.Thread(target=beat, daemon=True, name=f"heartbeat-{task_id}").start()
        return stop

    # ---- logging -------------------------------------------------------
    def event(self, **kw) -> None:
        kw["ts"] = time.time()
        with self._lock, self._events.open("a") as fh:
            fh.write(json.dumps(kw) + "\n")

    def _task_log(self, task_id: str, text: str) -> None:
        (self.logdir / f"{task_id}.log").write_text(text)

    # ---- one task ------------------------------------------------------
    def run_task(self, task) -> dict:
        owner = f"{self.adapter.name}-{threading.get_ident() % 1000:03d}"
        claimed = self.board.claim(task.id, owner)
        if claimed is None:
            return {"id": task.id, "status": "skipped", "why": "scope held by another task"}
        self.event(event="claim", id=task.id, owner=owner, files=claimed.files)
        wt = worktree.create(self.repo, task.id)
        prompt = build_prompt(self.repo, claimed.role, {
            "id": claimed.id, "title": claimed.title, "action": claimed.action,
            "files": claimed.files, "payload": claimed.payload,
        })
        (self.logdir / f"{task.id}.prompt.md").write_text(prompt)

        t0 = time.time()
        heartbeat = self._start_heartbeat(claimed.id, claimed.lease)
        result = self.adapter.run(claimed.role, {
            "id": claimed.id, "title": claimed.title, "action": claimed.action,
            "files": claimed.files, "payload": claimed.payload,
        }, prompt, wt)
        heartbeat.set()
        dur = round(time.time() - t0, 1)

        if not self.board.holds(claimed.id, claimed.lease):
            # The claim went stale while the worker ran and the queue handed the task
            # to somebody else. This worker's verdict is about a task it no longer
            # owns: record it and leave the live claim alone.
            self.event(event="lease-lost", id=claimed.id, owner=owner,
                       why="the claim was reclaimed and handed on while this worker ran")
            self._task_log(claimed.id, "\n".join([
                f"task: {claimed.id} {claimed.title}",
                f"role: {claimed.role} owner: {owner} duration: {dur}s",
                "lease: lost while running; the verdict below was discarded",
                "", "--- worker log ---", result.log,
            ]))
            return {"id": claimed.id, "status": "superseded", "commit": "", "check": "",
                    "duration_s": dur}

        changed = worktree.changed_files(wt)
        # a tester may write tests; nobody else may silence one to get past the gate
        suppressed = [] if claimed.role == "tester" else selfcheck.added_test_suppressions(wt, changed)
        outside = [f for f in changed
                   if not f.startswith("logs/")            # evidence is always allowed
                   and not board.in_scope(f, claimed.files)]
        check = selfcheck.run(wt, checks=self.checks)
        commit = ""
        if result.ok and check["ok"] and not outside:
            commit = worktree.commit_all(wt, f"{claimed.title}\n\nrole: {claimed.role}\ntask: {claimed.id}")

        clean = result.ok and check["ok"] and not outside and not suppressed
        if clean and not changed:
            # a worker that changed nothing has not finished a task, it has skipped it
            status = "blocked"
        else:
            status = REVIEW if clean else "blocked"
        note = f"{result.summary}; check: {check['summary']}; {dur}s"
        if clean and not changed:
            note += "; the worker changed no files"
        if outside:
            note += f"; OUT OF SCOPE: {outside}"
        if suppressed:
            note += f"; SILENCED TEST: {suppressed[0]}"
        finished = self.board.update_owned(claimed.id, claimed.lease, note=note,
                                           status=status, commit=commit or None)
        if finished is None:
            self.event(event="lease-lost", id=claimed.id, owner=owner,
                       why="the claim was handed on before the verdict was written")
            return {"id": claimed.id, "status": "superseded", "commit": "", "check": "",
                    "duration_s": dur}
        self._task_log(claimed.id, "\n".join([
            f"task: {claimed.id} {claimed.title}",
            f"role: {claimed.role} owner: {owner} duration: {dur}s",
            f"files changed: {changed}",
            f"out of scope: {outside}",
            f"silenced tests: {suppressed}",
            f"selfcheck: {check['summary']}",
            f"commit: {commit}",
            "", "--- worker log ---", result.log, "",
            "--- selfcheck detail ---", json.dumps(check["results"], indent=2),
        ]))
        self.event(event="finish", id=claimed.id, status=status, commit=commit,
                   duration_s=dur, check=check["summary"], out_of_scope=outside)
        self._record(claimed, result=result, changed=changed, check=check, commit=commit,
                     status=status, dur=dur, outside=outside, suppressed=suppressed, prompt=prompt)
        return {"id": claimed.id, "status": status, "commit": commit, "check": check["summary"],
                "duration_s": dur}

    def _record(self, task, *, result, changed, check, commit, status, dur, outside,
                suppressed, prompt) -> None:
        """Leave a committed receipt for this task in the repo the run belongs to.

        The worktree commit carries the work; this carries what happened - the
        transcript the worker produced and the verdict the gate reached - so a
        reviewer can read the run without the machine that ran it. A receipt that
        cannot be written is an event, not a swallowed exception: records.verify()
        then reports the gap instead of the run looking complete.
        """
        with self._lock:
            try:
                path = records.write_task(
                    self.repo, run_id=f"run-{self.run_id}", adapter=self.adapter.name,
                    worker=self.adapter.worker, task_id=task.id, title=task.title,
                    role=task.role, status=status, duration_s=dur, files_changed=changed,
                    out_of_scope=outside, silenced_tests=suppressed,
                    selfcheck=check["summary"], check_results=check.get("results", []),
                    commit=commit, worker_log=result.log, prompt=prompt,
                    prompt_path=(self.logdir / f"{task.id}.prompt.md").relative_to(self.repo).as_posix())
                index_path = records.index(self.repo)
                records.commit(self.repo, [path, index_path],
                               f"records: {task.id} {task.title}")
            except (OSError, RuntimeError, ValueError) as exc:
                self.event(event="record-failed", id=task.id,
                           error=f"{type(exc).__name__}: {exc}")

    # ---- the queue -----------------------------------------------------
    def drain(self, max_rounds: int = 50) -> list[dict]:
        results: list[dict] = []
        rounds = 0
        while rounds < max_rounds:
            rounds += 1
            batch = self.board.claimable()
            if not batch:
                break
            with ThreadPoolExecutor(max_workers=self.parallel) as pool:
                results.extend(pool.map(self.run_task, batch[: self.parallel * 2]))
        return results

    def retry_blocked(self) -> int:
        n = 0
        for t in self.board.tasks("blocked"):
            if t.attempts < MAX_ATTEMPTS:
                self.board.update(t.id, status="todo", owner=None)
                n += 1
        return n
