"""The adapter that drives a per-token model, tested without a model.

A reviewer will point this at whatever endpoint they already pay for, so the wiring has
to work: the prompt must reach the model, what comes back must land in the task's
worktree, and a reply that tries to write outside it must be refused. A local server
that speaks the same JSON proves all three without a key and without a bill.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from team.adapters.openai import OpenAiAdapter
from team.board import Board
from team.runner import Runner

OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)

REPLY = json.dumps({"files": {"docs/from_model.md": "# written by the model\n"},
                    "note": "one doc"})


class _Handler(BaseHTTPRequestHandler):
    reply = REPLY
    seen: list[dict] = []

    def do_POST(self):  # noqa: N802 - the name is the protocol
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode())
        _Handler.seen.append({"path": self.path, "body": body,
                              "auth": self.headers.get("Authorization")})
        payload = {"choices": [{"message": {"content": _Handler.reply}}],
                   "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        out = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):  # keep the test output clean
        return


@pytest.fixture()
def fake_api():
    _Handler.seen = []
    _Handler.reply = REPLY
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\nno secrets\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"),
                 ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


def test_the_model_gets_the_prompt_and_its_files_are_committed(tmp_path, fake_api):
    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write a doc with the model", "builder", ["docs/from_model.md"])

    results = Runner(repo, adapter="openai", parallel=1, checks=OK,
                     adapter_kwargs={"base_url": fake_api, "model": "test-model",
                                     "api_key": "k-123"}).drain()

    assert results[0]["status"] == "review", results
    assert results[0]["commit"], "what the model wrote must be committed"
    assert (repo / ".wt" / results[0]["id"] / "docs" / "from_model.md").exists()

    call = _Handler.seen[0]
    assert call["path"] == "/v1/chat/completions"
    assert call["body"]["model"] == "test-model"
    assert call["auth"] == "Bearer k-123"
    prompt = "\n".join(m["content"] for m in call["body"]["messages"])
    assert "===== context/RULES.md =====" in prompt, "the model must receive the shared context"


def test_a_reply_that_writes_outside_the_worktree_is_refused(tmp_path, fake_api):
    _Handler.reply = json.dumps({"files": {"../../escape.md": "# nope\n"}})
    adapter = OpenAiAdapter(base_url=fake_api, model="test-model", api_key="k")
    workdir = tmp_path / "wt"
    workdir.mkdir()

    result = adapter.run("builder", {"id": "t1"}, "prompt", workdir)

    assert not result.ok, "a path outside the worktree must not be written"
    assert "outside the worktree" in result.summary
    assert not (tmp_path / "escape.md").exists()


def test_a_reply_with_no_files_is_not_a_finished_task(tmp_path, fake_api):
    _Handler.reply = "I could not do this one."
    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write a doc with the model", "builder", ["docs/from_model.md"])

    results = Runner(repo, adapter="openai", parallel=1, checks=OK,
                     adapter_kwargs={"base_url": fake_api, "model": "test-model",
                                     "api_key": "k"}).drain()

    assert results[0]["status"] == "blocked", "prose with no files has not done the task"
    assert results[0]["commit"] == ""


def test_the_review_names_this_worker(tmp_path, fake_api):
    """A model run and a stub run must never look the same in the log."""
    from team import review

    repo = _repo(tmp_path)
    board = Board(repo / "team" / "board.json")
    board.add("write a doc", "builder", ["docs/from_model.md"])

    Runner(repo, adapter="openai", parallel=1, checks=OK,
           adapter_kwargs={"base_url": fake_api, "model": "test-model"}).drain()

    assert "HTTP model (openai adapter)" in review.build(repo)
