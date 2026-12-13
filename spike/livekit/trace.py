"""Langfuse tracing, plus a local JSONL record so a run can always be read back.

Every turn is one trace: the graph nodes, the tool calls, and the latency of each
stage (recognition, retrieval, first token, first audio, stop). With no keys the same
spans go to `spike/livekit/logs/spans.jsonl` and the report says so.
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

LOG_DIR = Path(__file__).with_name("logs")


class Tracer:
    def __init__(self, run_id: str, session_id: str):
        self.run_id = run_id
        self.session_id = session_id
        self.trace_id: str | None = None
        LOG_DIR.mkdir(exist_ok=True)
        self._local = (LOG_DIR / "spans.jsonl").open("a")
        self._lf = None
        self._root = None
        if os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"):
            try:
                from langfuse import Langfuse

                self._lf = Langfuse(
                    public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
                    secret_key=os.environ["LANGFUSE_SECRET_KEY"],
                    host=os.environ.get("LANGFUSE_HOST", "https://cloud.langfuse.com"),
                )
            except Exception as exc:  # noqa: BLE001 - tracing must not stop the voice loop
                self._write({"event": "langfuse_unavailable", "error": repr(exc)})

    # ---- traces ---------------------------------------------------------
    def start_turn(self, name: str, metadata: dict | None = None) -> None:
        if self._lf:
            self._root = self._lf.start_as_current_span(name=name)
            span = self._root.__enter__()
            self.trace_id = getattr(span, "trace_id", None)
            if metadata:
                span.update(metadata=metadata)
        self._write({"event": "turn_start", "name": name, "metadata": metadata or {}})

    def end_turn(self) -> None:
        if self._root:
            try:
                self._root.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass
            self._root = None
        self._write({"event": "turn_end"})

    @contextmanager
    def span(self, name: str, **data):
        t0 = time.perf_counter()
        handle = None
        if self._lf:
            handle = self._lf.start_as_current_span(name=name)
            handle.__enter__()
        try:
            yield
        finally:
            ms = (time.perf_counter() - t0) * 1000
            if handle:
                try:
                    span = handle.__exit__(None, None, None)
                    if span is not None and data:
                        pass
                except Exception:  # noqa: BLE001
                    pass
            self._write({"event": "span", "name": name, "ms": round(ms, 2), **data})

    def event(self, name: str, **data) -> None:
        self._write({"event": name, **data})

    def langchain_handler(self):
        """Langfuse's LangChain callback, so graph nodes and model calls are spans too."""
        if not self._lf:
            return None
        try:
            from langfuse.langchain import CallbackHandler

            return CallbackHandler()
        except Exception:  # noqa: BLE001
            return None

    def flush(self) -> None:
        try:
            self._local.flush()
            if self._lf:
                self._lf.flush()
        except Exception:  # noqa: BLE001
            pass

    def _write(self, row: dict) -> None:
        row = {"ts": time.time(), "run_id": self.run_id, "session": self.session_id,
               "trace_id": self.trace_id, **row}
        self._local.write(json.dumps(row) + "\n")
