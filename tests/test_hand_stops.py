"""Stop reply proves itself on the page, and on its own row.

A reviewer who presses Stop reply and watches the Interruptions row stay at 0 / 0 concludes
the button is inert. So the press gets its own row - and it must not reach the cut-in row,
because a hand stop never went near the microphone detector and counting it there would claim
the detector did work it did not do.

The handler is lifted out of app.js and run under node against stub elements, so what is
counted here is the shipped code, not a copy of it.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "redwater" / "web"
APP = WEB / "app.js"
HTML = WEB / "index.html"
MARK = '$("btn-stop").onclick = () => {'


def _handler_source() -> str:
    source = APP.read_text(encoding="utf-8")
    start = source.index(MARK) + len(MARK) - 1
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError("unclosed stop handler")


def test_the_page_has_a_hand_stops_row_of_its_own():
    html = HTML.read_text(encoding="utf-8")
    assert 'id="m-hand"' in html, "the device page has no row for a hand stop"
    row = next(line for line in html.splitlines() if 'id="m-hand"' in line)
    assert "Hand stops" in row
    assert 'id="m-int"' in html and row != next(line for line in html.splitlines() if 'id="m-int"' in line)


def test_the_stop_handler_counts_a_press_and_leaves_the_cut_in_row_alone():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed, so the handler cannot be run")
    handler = _handler_source()
    code_only = "\n".join(line.split("//")[0] for line in handler.splitlines())
    assert "m-int" not in code_only, "a hand stop writes the microphone cut-in row"
    assert "m-hand" in code_only

    harness = """
const els = {"m-hand": {textContent: "0"}, "m-int": {textContent: "0 / 0"}};
const $ = (id) => els[id];
const state = {playing: true, player: null, sleepTimer: null,
               counts: {intHandled: 0, intTried: 0, handStops: 0}};
const streamState = {audio: null, ms: null, ended: false, queue: [1]};
const log = () => {};
const send = () => {};
const playing = (on) => { state.playing = on; };
const setBadge = () => {};
const win = {speechSynthesis: {cancel() {}}};
const handler = new Function("$", "state", "streamState", "log", "send", "playing", "setBadge",
                             "window", "clearTimeout", "setTimeout",
                             "return (function () " + __HANDLER__ + ")")(
  $, state, streamState, log, send, playing, setBadge, win, () => {}, () => {});
handler();
state.playing = true;               // the next reply is playing, so the button works again
handler();
console.log(JSON.stringify({hand: els["m-hand"].textContent, int: els["m-int"].textContent}));
""".replace("__HANDLER__", json.dumps(handler))
    script = Path(pytest.importorskip("tempfile").mkdtemp()) / "hand.js"
    script.write_text(harness, encoding="utf-8")
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout.strip().splitlines()[-1])
    assert result["hand"] == "2", "two presses did not count twice"
    assert result["int"] == "0 / 0", "a hand stop moved the microphone cut-in row"


def test_clear_resets_the_hand_stops_row():
    source = APP.read_text(encoding="utf-8")
    start = source.index('$("btn-clear").onclick')
    clear = source[start:]
    clear = clear[:clear.index("\n};")]
    assert 'm-hand' in clear, "Clear leaves the hand stops count on screen"
