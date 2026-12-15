"""The page says what still works when the paid answers run out.

The server answers an over-ceiling turn from the built-in rules and sends a `limited` frame
first. If the page has no handler for it - and it had none until recently - the notice is
dropped and the page goes quiet, which reads as a broken demo. This runs the page's own
handle() under node against stubs: the notice is logged, the badge says which mode the answer
came from, and nothing is spoken twice.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "redwater" / "web" / "app.js"


def _handle_source() -> str:
    source = APP.read_text(encoding="utf-8")
    start = source.index("function handle(ev)")
    start = source.index("{", start)
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError("unclosed handle()")


def _run(events) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed, so the page's handler cannot be run")
    harness = """
const calls = {log: [], badge: [], speak: [], send: []};
const log = (kind, text) => calls.log.push([kind, text]);
const setBadge = (id, text, on) => calls.badge.push([id, text, !!on]);
const speak = (text) => calls.speak.push(text);
const send = (obj) => calls.send.push(obj);
const state = {counts: {intHandled: 0, intTried: 0, recRestored: 0, recTried: 0}, playing: false};
const $ = () => ({textContent: ""});
const document = {getElementById: () => ({textContent: ""})};
const handle = new Function("log", "setBadge", "speak", "send", "state", "$", "document",
                            "return (function (ev) " + __HANDLE__ + ")")(
  log, setBadge, speak, send, state, $, document);
for (const ev of __EVENTS__) handle(ev);
console.log(JSON.stringify(calls));
""".replace("__HANDLE__", json.dumps(_handle_source())).replace("__EVENTS__", json.dumps(events))
    import tempfile
    script = Path(tempfile.mkdtemp()) / "notice.js"
    script.write_text(harness, encoding="utf-8")
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_free_notice_is_shown_and_says_the_answer_came_from_the_rules():
    calls = _run([{"type": "limited", "free": True, "text": "This demo has spent today's paid answers."}])
    logged = " ".join(text for _, text in calls["log"])
    assert "spent today's paid answers" in logged, "the notice never reached the page's log"
    assert ["badge-state", "rules", False] in calls["badge"], "the badge does not say which mode answered"
    assert calls["speak"] == [], "the notice was spoken as if it were a reply"


def test_a_paused_microphone_is_shown_as_paused_not_as_a_rules_answer():
    calls = _run([{"type": "limited", "free": False, "text": "The microphone is paused; typing still works."}])
    logged = " ".join(text for _, text in calls["log"])
    assert "typing still works" in logged
    assert ["badge-state", "paused", False] in calls["badge"]
    assert calls["speak"] == []


def test_a_notice_with_no_text_still_says_something():
    calls = _run([{"type": "limited", "free": True}])
    assert calls["log"] and calls["log"][0][1].strip(), "an empty notice leaves the page silent"
