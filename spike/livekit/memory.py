"""Conversation memory for the spike: Postgres + pgvector (Supabase), or Zep.

Both are behind one small interface so the same recall test can run against either
without touching the agent. The point of the test is narrow: after three turns on
something else, can the assistant still answer a question about what was said first.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass


@dataclass
class Turn:
    role: str
    content: str
    ts: float
    score: float | None = None

    def as_dict(self) -> dict:
        return {"role": self.role, "content": self.content, "ts": self.ts, "score": self.score}


class Memory:
    name = "base"

    async def add(self, session_id: str, role: str, content: str) -> None:
        raise NotImplementedError

    async def retrieve(self, session_id: str, query: str, k: int = 4) -> list[Turn]:
        raise NotImplementedError

    async def close(self) -> None:
        return None

    # every backend records what it did, so the report can quote it
    def stats(self) -> dict:
        return {"backend": self.name}


class PgVectorMemory(Memory):
    """Supabase (or any Postgres) with pgvector. One table, one embedding per turn."""

    name = "supabase-pgvector"

    def __init__(self, dsn: str, dim: int = 384, model: str = "BAAI/bge-small-en-v1.5"):
        import psycopg
        from fastembed import TextEmbedding

        self._conn = psycopg.connect(dsn, autocommit=True, connect_timeout=20)
        self._dim = dim
        self._model = TextEmbedding(model_name=model)
        self._embedder_name = model
        self.retrieval_ms: list[float] = []
        self.write_ms: list[float] = []
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn.cursor() as cur:
            cur.execute("create extension if not exists vector")
            cur.execute(
                f"""create table if not exists redwater_turns (
                        id bigserial primary key,
                        session_id text not null,
                        role text not null,
                        content text not null,
                        embedding vector({self._dim}) not null,
                        created_at timestamptz not null default now()
                    )"""
            )
            cur.execute(
                "create index if not exists redwater_turns_session on redwater_turns (session_id)"
            )
            cur.execute(
                "create index if not exists redwater_turns_vec on redwater_turns "
                "using hnsw (embedding vector_cosine_ops)"
            )

    def _embed(self, text: str) -> list[float]:
        return list(next(iter(self._model.embed([text]))))

    def _add_sync(self, session_id: str, role: str, content: str) -> None:
        t0 = time.perf_counter()
        vec = self._embed(content)
        with self._conn.cursor() as cur:
            cur.execute(
                "insert into redwater_turns (session_id, role, content, embedding) "
                "values (%s, %s, %s, %s::vector)",
                (session_id, role, content, json.dumps(vec)),
            )
        self.write_ms.append((time.perf_counter() - t0) * 1000)

    def _retrieve_sync(self, session_id: str, query: str, k: int) -> list[Turn]:
        t0 = time.perf_counter()
        vec = self._embed(query)
        with self._conn.cursor() as cur:
            cur.execute(
                "select role, content, extract(epoch from created_at)::float8, "
                "1 - (embedding <=> %s::vector) as score "
                "from redwater_turns where session_id = %s "
                "order by embedding <=> %s::vector limit %s",
                (json.dumps(vec), session_id, json.dumps(vec), k),
            )
            rows = cur.fetchall()
        self.retrieval_ms.append((time.perf_counter() - t0) * 1000)
        return [Turn(role=r[0], content=r[1], ts=r[2], score=round(r[3], 4)) for r in rows]

    async def add(self, session_id: str, role: str, content: str) -> None:
        await asyncio.to_thread(self._add_sync, session_id, role, content)

    async def retrieve(self, session_id: str, query: str, k: int = 4) -> list[Turn]:
        return await asyncio.to_thread(self._retrieve_sync, session_id, query, k)

    def stats(self) -> dict:
        def p(vals: list[float]) -> dict:
            if not vals:
                return {"n": 0}
            s = sorted(vals)
            return {"n": len(s), "p50": round(s[len(s) // 2], 1), "max": round(s[-1], 1)}

        return {"backend": self.name, "embedder": self._embedder_name,
                "dim": self._dim, "retrieval_ms": p(self.retrieval_ms),
                "write_ms": p(self.write_ms)}


class ZepMemory(Memory):
    """Zep Cloud: the same turns, extracted into Zep's temporal graph, retrieved by search."""

    name = "zep"

    def __init__(self, api_key: str):
        from zep_cloud.client import Zep

        self._client = Zep(api_key=api_key)
        self.retrieval_ms: list[float] = []
        self.write_ms: list[float] = []
        self._sessions: set[str] = set()

    def _ensure_user(self, session_id: str) -> None:
        if session_id in self._sessions:
            return
        user_id = f"user-{session_id}"
        try:
            self._client.user.add(user_id=user_id, first_name="Red Water")
        except Exception:  # noqa: BLE001 - already exists is fine
            pass
        try:
            self._client.memory.add_session(session_id=session_id, user_id=user_id)
        except Exception:  # noqa: BLE001 - already exists is fine
            pass
        self._sessions.add(session_id)

    def _add_sync(self, session_id: str, role: str, content: str) -> None:
        from zep_cloud.types import Message

        self._ensure_user(session_id)
        t0 = time.perf_counter()
        self._client.memory.add(session_id=session_id,
                                messages=[Message(role=role, role_type=role, content=content)])
        self.write_ms.append((time.perf_counter() - t0) * 1000)

    def _retrieve_sync(self, session_id: str, query: str, k: int) -> list[Turn]:
        self._ensure_user(session_id)
        t0 = time.perf_counter()
        res = self._client.memory.search(session_id=session_id, text=query, limit=k)
        self.retrieval_ms.append((time.perf_counter() - t0) * 1000)
        out: list[Turn] = []
        for m in getattr(res, "results", []) or []:
            out.append(Turn(role=getattr(m, "role", "user") or "user",
                            content=getattr(m, "message", "") or getattr(m, "content", ""),
                            ts=getattr(m, "created_at", "") or "",
                            score=getattr(m, "score", None)))
        return out

    async def add(self, session_id: str, role: str, content: str) -> None:
        await asyncio.to_thread(self._add_sync, session_id, role, content)

    async def retrieve(self, session_id: str, query: str, k: int = 4) -> list[Turn]:
        return await asyncio.to_thread(self._retrieve_sync, session_id, query, k)

    def stats(self) -> dict:
        def p(vals: list[float]) -> dict:
            if not vals:
                return {"n": 0}
            s = sorted(vals)
            return {"n": len(s), "p50": round(s[len(s) // 2], 1), "max": round(s[-1], 1)}

        return {"backend": self.name, "retrieval_ms": p(self.retrieval_ms),
                "write_ms": p(self.write_ms)}


class NullMemory(Memory):
    """No memory at all: for a smoke test, and for the control in the recall test."""

    name = "none"

    async def add(self, session_id: str, role: str, content: str) -> None:
        return None

    async def retrieve(self, session_id: str, query: str, k: int = 4) -> list[Turn]:
        return []


def build(kind: str | None = None) -> Memory:
    kind = (kind or os.environ.get("SPIKE_MEMORY", "pgvector")).lower()
    if kind == "none":
        return NullMemory()
    if kind in ("pgvector", "supabase"):
        dsn = os.environ.get("SUPABASE_DB_URL") or os.environ.get("SPIKE_PG_DSN")
        if not dsn:
            raise SystemExit("SUPABASE_DB_URL is not set")
        return PgVectorMemory(dsn)
    if kind == "zep":
        key = os.environ.get("ZEP_API_KEY")
        if not key:
            raise SystemExit("ZEP_API_KEY is not set")
        return ZepMemory(key)
    raise SystemExit(f"unknown memory backend {kind!r}")
