"""What the landing page says when it will not send something.

A reviewer's first move can be to paste a paragraph, and the voice server refuses more than
2,000 characters in one turn. The page used to pass that refusal on as "the service could not
finish that request. Try again", which is wrong twice: it blames the demo for doing the right
thing, and it advises a retry that cannot work.

These run the page's own submit() and its error branch under node against stubs.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

VOICE = Path(__file__).resolve().parent.parent / "showcase" / "js" / "voice.js"
MARK = "  async function submit(text){"


def _submit_source() -> str:
    source = VOICE.read_text(encoding="utf-8")
    start = source.index(MARK) + len(MARK) - 1
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError("unclosed submit()")


def _run_submit(text: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed, so the page's submit cannot be run")
    harness = """
const out = {status: [], sent: [], cleared: 0};
const TEXT_LIMIT = 2000;
const busy = false;
const status = (t) => out.status.push(t);
const unlock = async () => {};
const connect = async () => {};
const send = (kind, payload) => out.sent.push([kind, payload]);
const done = () => {};
const clearTimeout = () => {};
const remember = () => {};
const newTurn = () => {};
const phase = () => {};
const $ = (sel) => (sel === '#words' ? {value: __TEXT__, focus(){}, setSelectionRange(){}}
  : sel === '#simulation' ? {hidden: true}
  : {disabled: true, hidden: false});
const ready = true, cid = 'c1', simulation = {hidden: true};
let idleTimer = null, editPending = false, previousRequest = '';
const submit = new Function("TEXT_LIMIT", "busy", "status", "unlock", "connect", "send", "done",
                            "clearTimeout", "remember", "newTurn", "phase", "$", "ready", "cid",
                            "idleTimer", "editPending", "previousRequest",
                            "return (async function (text) " + __BODY__ + ")")(
  TEXT_LIMIT, busy, status, unlock, connect, send, done, clearTimeout, remember, newTurn, phase,
  $, ready, cid, idleTimer, editPending, previousRequest);
submit(__TEXT__).then(() => console.log(JSON.stringify(out)));
""".replace("__BODY__", json.dumps(_submit_source())).replace("__TEXT__", json.dumps(text))
    import tempfile
    script = Path(tempfile.mkdtemp()) / "submit.js"
    script.write_text(harness, encoding="utf-8")
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_paragraph_is_refused_before_it_is_sent_and_says_the_limit():
    result = _run_submit("x" * 2500)
    assert result["sent"] == [], "an over-long turn was sent and refused by the server instead"
    assert result["status"], "the page said nothing about a refusal"
    message = result["status"][0]
    assert "2,500" in message and "2,000" in message, message
    assert "try again" not in message.lower(), "the page asked for a retry that cannot work"


def test_a_normal_request_is_still_sent():
    result = _run_submit("Red Water, what did we decide?")
    assert result["sent"] and result["sent"][0][0] == "text"


def test_an_empty_box_says_nothing_was_sent():
    result = _run_submit("")
    assert result["sent"] == []
    assert result["status"] and "Nothing was sent" in result["status"][0]


def test_the_server_reason_is_what_the_page_shows():
    """The error branch must pass the server's own reason through, not replace it."""
    source = VOICE.read_text(encoding="utf-8")
    case = source[source.index("case 'error':"):]
    case = case[:case.index("break;")]
    code = "\n".join(line.split("//")[0] for line in case.splitlines())
    assert "e.message" in code, "the page throws away the reason the server gave"
    assert "could not finish that request. Try again" in code, (
        "keep the generic sentence as the fallback for an error with no message")
    assert "TEXT_LIMIT" in code, "a too-long refusal has to say what the limit is"
