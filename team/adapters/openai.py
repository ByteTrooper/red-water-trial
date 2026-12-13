"""Drive a per-token model over an OpenAI-compatible endpoint.

The cli adapter hands the task to a tool that can edit files itself. A model behind an
HTTP endpoint cannot, so this adapter asks for whole files back and writes them. That is
a smaller contract on purpose: there is no tool loop to audit, the model's answer is
data, and the same gate decides whether the result is good.

    export TEAM_API_BASE=https://openrouter.ai/api/v1
    export TEAM_MODEL=meta/muse-ember-1.1:free
    export TEAM_API_KEY=...
    teamctl run --adapter openai

Anything OpenAI-compatible works: Meta Model API, OpenRouter, Groq, a local server.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from .base import Adapter, Result

SYSTEM = """You are a worker on a software task. You cannot run commands; you return files.

Reply with one JSON object and nothing else:

    {"files": {"relative/path.py": "whole file contents", "other.md": "..."},
     "note": "one line on what you did"}

Rules:
- Paths are relative to the repository root and must stay inside it.
- Return the whole file, not a diff.
- Only touch the files the task allows. Anything else is thrown away.
"""


def _extract_json(text: str) -> dict:
    """The model may wrap the object in prose or a fence. Take the first parseable object."""
    candidates = [text]
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidates.extend(fenced)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("no JSON object in the reply")


def _inside(workdir: Path, rel: str) -> Path:
    """A model-supplied path is untrusted: refuse anything that leaves the worktree."""
    target = (workdir / rel).resolve()
    root = workdir.resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise ValueError(f"{rel!r} is outside the worktree")
    return target


class OpenAiAdapter(Adapter):
    name = "openai"
    worker = "HTTP model (openai adapter)"

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 api_key: str | None = None):
        self.model = model or os.environ.get("TEAM_MODEL", "meta/muse-ember-1.1:free")
        self.base_url = (base_url or os.environ.get("TEAM_API_BASE",
                                                    "https://openrouter.ai/api/v1")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("TEAM_API_KEY", "")

    def _call(self, prompt: str, timeout: int) -> tuple[str, dict]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        # Some gateways (Cloudflare in front of Groq, for one) answer the bare
        # urllib user agent with a 403 that looks like a bad key. Name ourselves.
        headers = {"Content-Type": "application/json", "User-Agent": "teamctl/1.0"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(f"{self.base_url}/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode())
        text = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        usage = payload.get("usage") or {}
        return text, usage

    def run(self, role: str, task: dict, prompt: str, workdir: Path, timeout: int = 1800) -> Result:
        try:
            text, usage = self._call(prompt, timeout)
        except urllib.error.HTTPError as exc:
            # a blocked task must say why it was blocked: keep the gateway's own words
            body = b""
            try:
                body = exc.read()
            except Exception:
                pass
            detail = body[:400].decode("utf-8", "replace")
            return Result(False, f"model call failed: HTTP {exc.code}",
                          f"[openai] model={self.model}\n[openai] HTTP {exc.code}\n"
                          f"[openai] response: {detail}")
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            return Result(False, f"model call failed: {exc}",
                          f"[openai] model={self.model}\n[openai] {type(exc).__name__}: {exc}")
        log = [f"[openai] model={self.model} role={role} task={task['id']}",
               f"[openai] usage={usage}"]
        try:
            answer = _extract_json(text)
        except ValueError as exc:
            return Result(False, str(exc), "\n".join(log + ["--- reply ---", text]))

        files = answer.get("files") or {}
        if not isinstance(files, dict) or not files:
            return Result(False, "the reply listed no files", "\n".join(log + ["--- reply ---", text]))

        written = []
        for rel, content in files.items():
            try:
                target = _inside(workdir, rel)
            except ValueError as exc:
                return Result(False, f"refused: {exc}", "\n".join(log))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content if isinstance(content, str) else json.dumps(content))
            written.append(rel)
        log.append(f"[openai] wrote {written}")
        if answer.get("note"):
            log.append(f"[openai] note: {answer['note']}")
        return Result(True, f"{len(written)} file(s) from {self.model}", "\n".join(log))
