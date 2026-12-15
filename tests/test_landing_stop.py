"""The landing page's Stop reply, run for real.

The landing page is the first thing a reviewer opens and its Stop reply is the only control
that proves the reply can be cut short there. Nothing covered it: the device page's version is
tested, the landing page's is a second implementation of the same promise, and two
implementations drift.

The function is lifted out of showcase/js/voice.js and run under node against stubs, so the
code under test is the shipped one.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

VOICE = Path(__file__).resolve().parent.parent / "showcase" / "js" / "voice.js"


def _stop_source() -> str:
    source = VOICE.read_text(encoding="utf-8")
    start = source.index("function stopReply(){")
    start = source.index("{", start)
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError("unclosed stopReply()")


def _run(disabled: bool) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed, so the landing page's handler cannot be run")
    harness = """
const calls = {sent: [], stopped: 0, state: [], phase: [], status: [], idle: 0};
const silence = {disabled: __DISABLED__};
const $ = (sel) => (sel === '#silence' ? silence : {});
const stopAudio = () => { calls.stopped += 1; };
const send = (kind, payload) => calls.sent.push([kind, payload]);
const ui = {state: (name, why) => calls.state.push([name, why])};
const phase = (name) => calls.phase.push(name);
const status = (text) => calls.status.push(text);
const idleSoon = () => { calls.idle += 1; };
globalThis.reply = {something: true};   // the handler assigns a global, not a local
const stopReply = new Function("$", "stopAudio", "send", "ui", "phase", "status", "idleSoon",
                               "return (function () " + __BODY__ + ")")(
  $, stopAudio, send, ui, phase, status, idleSoon);
stopReply();
console.log(JSON.stringify({calls, replyLeft: globalThis.reply}));
""".replace("__DISABLED__", "true" if disabled else "false").replace("__BODY__", json.dumps(_stop_source()))
    import tempfile
    script = Path(tempfile.mkdtemp()) / "stop.js"
    script.write_text(harness, encoding="utf-8")
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_stopping_a_playing_reply_goes_quiet_and_tells_the_server():
    result = _run(disabled=False)
    calls = result["calls"]
    assert calls["stopped"] == 1, "the audio was not stopped"
    assert ["stop", None] in [list(x) for x in calls["sent"]] or ["stop"] in [x[:1] for x in calls["sent"]]
    assert calls["sent"], "the server was never told, so the rest of the answer keeps being made"
    assert calls["state"] and calls["state"][0][0] == "interrupted"
    assert calls["phase"] == ["interrupted"]
    assert result["replyLeft"] is None, "the page kept the reply it just stopped"


def test_the_button_does_nothing_when_there_is_nothing_playing():
    result = _run(disabled=True)
    calls = result["calls"]
    assert calls["sent"] == [], "a disabled Stop reply told the server to stop"
    assert calls["stopped"] == 0
    assert calls["state"] == []
    assert calls["idle"] == 0
