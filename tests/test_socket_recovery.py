"""The page's socket, run for real against a stub.

The transport in `app.js` is the only thing between a reviewer and a dead page. It has two
failure modes that a grep cannot see: a second socket opened on top of the first, and a
socket that closed while the page was idle never being reopened - which is what a reviewer
hits when they read the page for a minute before pressing Start listening. The retries that
keep an idle page alive must also not touch the Reconnects row, because that row is a number
quoted in the evidence and it only counts a drop in the middle of a session.

So the transport section is lifted out of the file and run under node against a stub
WebSocket and stub timers. The code under test is the shipped code, not a copy.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "redwater" / "web" / "app.js"
# exactly the transport helpers: wsOpen, connect, connectAndWait - nothing that touches the DOM
START = "function wsOpen()"
END = "function send(obj)"

HARNESS = r"""
const fs = require("fs");
const START = __START__;
const END = __END__;
const src = fs.readFileSync(process.argv[2], "utf8");
const start = src.indexOf(START);
const end = src.indexOf(END);
if (start < 0 || end < 0) { console.log(JSON.stringify({error: "transport section not found"})); process.exit(0); }
const code = src.slice(start, end);

const sockets = [];
const timers = [];
const badges = {};
const logs = [];
class StubSocket {
  constructor(url) {
    this.url = url; this.readyState = 0; this.sent = [];
    this.listeners = {open: [], close: []};
    sockets.push(this);
  }
  send(data) { this.sent.push(data); }
  addEventListener(kind, fn) { (this.listeners[kind] = this.listeners[kind] || []).push(fn); }
  removeEventListener(kind, fn) {
    const list = this.listeners[kind] || [];
    const i = list.indexOf(fn);
    if (i >= 0) list.splice(i, 1);
  }
  open() {
    this.readyState = 1;
    if (this.onopen) this.onopen();
    for (const fn of this.listeners.open.slice()) fn();
  }
  close() {
    this.readyState = 3;
    if (this.onclose) this.onclose();
    for (const fn of this.listeners.close.slice()) fn();
  }
}
const state = {reconnects: 0, ws: null, running: false, mode: "after", persona: "secretary",
               clientId: "c1", consecutiveFails: 0};
const deps = {
  state,
  log: (kind, text) => logs.push([kind, text]),
  setBadge: (id, text, on) => { badges[id] = text; },
  handle: () => {},
  WebSocket: StubSocket,
  location: {protocol: "https:", host: "demo.example"},
  setTimeout: (fn, ms) => { timers.push({fn, ms}); return timers.length; },
  clearTimeout: () => {},
};
const factory = new Function(...Object.keys(deps), code + "\nreturn {connect, connectAndWait, wsOpen};");
const api = factory(...Object.values(deps));
const retries = () => timers.filter((t) => t.ms !== 4000);
const result = {};

// one socket at a time, even when the caller asks twice before it has opened
api.connect();
api.connect();
result.socketsAfterTwoConnects = sockets.length;

// an idle page that loses its socket gets a retry scheduled, and the Reconnects row stays 0
const first = sockets[0];
first.close();
result.idleRetryScheduled = retries().length;
result.reconnectsAfterIdleClose = state.reconnects;
result.badgeAfterIdleClose = badges["badge-state"];

// the retry actually reopens, and opening says the page is connected again
retries()[0].fn();
result.socketsAfterRetry = sockets.length;
const second = sockets[sockets.length - 1];
second.open();
result.badgeAfterOpen = badges["badge-state"];
result.helloOnOpen = second.sent.length ? JSON.parse(second.sent[0]).type : null;
result.wsOpenAfterOpen = api.wsOpen();

// a drop in the middle of a session is the Reconnects row, and it is counted
state.running = true;
second.close();
result.reconnectsAfterLiveClose = state.reconnects;

// idle retries give up instead of hammering a sleeping instance
state.running = false;
state.reconnects = 0;
state.idleRetries = 0;
timers.length = 0;
let current = api.connect();
for (let i = 0; i < 12; i++) {
  current.close();
  const pending = retries();
  if (!pending.length) break;
  pending[pending.length - 1].fn();
  current = sockets[sockets.length - 1];
}
result.idleRetriesBeforeGivingUp = state.idleRetries;

// pressing the button waits for an open socket instead of starting the mic on a dead one
state.idleRetries = 0;
sockets.length = 0;
state.ws = null;
timers.length = 0;
const waiting = api.connectAndWait(10000);
const pendingSocket = sockets[sockets.length - 1];
pendingSocket.open();
waiting.then((ok) => {
  result.connectAndWaitResolved = ok;
  result.connectAndWaitSecondCall = null;
  console.log(JSON.stringify(result));
});
"""


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed, so the page's transport cannot be run")
    script = tmp_path_factory.mktemp("js") / "harness.js"
    script.write_text(
        HARNESS.replace("__START__", json.dumps(START)).replace("__END__", json.dumps(END)),
        encoding="utf-8")
    out = subprocess.run([node, str(script), str(APP)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    payload = json.loads(out.stdout.strip().splitlines()[-1])
    assert "error" not in payload, payload
    return payload


def test_it_opens_one_socket_however_often_it_is_asked(results):
    assert results["socketsAfterTwoConnects"] == 1


def test_an_idle_page_reopens_its_socket_without_touching_the_reconnects_row(results):
    assert results["idleRetryScheduled"] == 1
    assert results["reconnectsAfterIdleClose"] == 0, (
        "an idle retry counted as a reconnect would inflate the Reconnects row")
    assert results["badgeAfterIdleClose"] == "disconnected"


def test_the_retry_reopens_and_the_page_says_so(results):
    assert results["socketsAfterRetry"] == 2
    assert results["badgeAfterOpen"] == "connected"
    assert results["helloOnOpen"] == "hello"
    assert results["wsOpenAfterOpen"] is True


def test_a_drop_mid_session_is_what_the_reconnects_row_counts(results):
    assert results["reconnectsAfterLiveClose"] == 1


def test_idle_retries_stop_instead_of_hammering_a_sleeping_instance(results):
    assert results["idleRetriesBeforeGivingUp"] == 6


def test_the_button_waits_for_an_open_socket_before_listening(results):
    assert results["connectAndWaitResolved"] is True
