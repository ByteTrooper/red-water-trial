"""Verify a running local preview in an isolated Chrome with remote debugging enabled."""
from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.request
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit

from websockets.sync.client import connect


class Browser:
    def __init__(self, port, origin, output):
        self.output = output
        self.origin = origin
        self.errors = []
        self.external = set()
        self.counter = 0
        self.cdp = f"http://127.0.0.1:{port}/json"
        req = urllib.request.Request(self.cdp + "/new?about:blank", method="PUT")
        with urllib.request.urlopen(req, timeout=5) as response:
            target = json.load(response)
        self.tab = target["id"]
        self.stack = ExitStack()
        self.socket = self.stack.enter_context(connect(
            target["webSocketDebuggerUrl"], origin="http://localhost", max_size=24_000_000,
        ))
        for domain in ("Page", "Runtime", "Network", "Log"):
            self.call(domain + ".enable")

    def call(self, method, **params):
        self.counter += 1
        self.socket.send(json.dumps({"id": self.counter, "method": method, "params": params}))
        while True:
            reply = json.loads(self.socket.recv(timeout=30))
            if reply.get("id") == self.counter:
                if "error" in reply:
                    raise RuntimeError(reply["error"]["message"])
                return reply["result"]
            event = reply.get("method")
            data = reply.get("params", {})
            if event == "Runtime.exceptionThrown":
                detail = data["exceptionDetails"]
                self.errors.append(detail.get("exception", {}).get("description", detail["text"]))
            if event == "Runtime.consoleAPICalled" and data["type"] == "error":
                self.errors.append("console.error")
            if event == "Log.entryAdded" and data["entry"]["level"] == "error":
                self.errors.append(data["entry"]["text"][:180])
            if event in ("Network.requestWillBeSent", "Network.webSocketCreated"):
                url = urlsplit(data.get("request", data)["url"])
                if url.scheme in ("http", "https", "ws", "wss") and url.netloc != urlsplit(self.origin).netloc:
                    self.external.add(url.hostname)
            if event == "Network.responseReceived" and data["response"]["status"] >= 400:
                self.errors.append(urlsplit(data["response"]["url"]).path)

    def js(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True,
                           awaitPromise=True, userGesture=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["result"].get("description", "Evaluation failed"))
        return result["result"].get("value")

    def wait(self, expr, seconds=12):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if self.js(expr):
                return
            time.sleep(0.1)
        state = self.js("[location.pathname,document.querySelector('#local-message')?.textContent,"
                        "document.querySelector('#voice-phase')?.textContent]")
        raise AssertionError(f"Timeout: {expr}, {state}, errors={self.errors}")

    def click(self, selector):
        self.js(f'document.querySelector({json.dumps(selector)}).click()')

    def layout(self, width, height):
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                  deviceScaleFactor=1, mobile=False)
        time.sleep(0.2)

    def screenshot(self, name):
        image = self.call("Page.captureScreenshot", format="png", captureBeyondViewport=False)
        (self.output / f"{name}.png").write_bytes(base64.b64decode(image["data"]))

    def show(self, selector):
        self.js(f"document.querySelector({json.dumps(selector)}).scrollIntoView({{behavior:'instant'}})")
        time.sleep(0.25)

    def open(self):
        self.call("Page.addScriptToEvaluateOnNewDocument", source="""
          window.WebSocket=class extends WebSocket {
            constructor(...args){ super(...args);window.testSocket=this }
            send(message){
              const frame=JSON.parse(message);
              if(frame.playing && frame.browser_aec && frame.ref &&
                 frame.ref.length===frame.pcm.length && /[^A=]/.test(frame.ref)){
                window.sawPlayback=true;
              }
              super.send(message);
            }
          };
        """)
        self.call("Page.navigate", url=self.origin + "/")
        self.wait("location.origin===" + json.dumps(self.origin) +
                  " && document.readyState==='complete' && !!window.signalView", 25)
        self.wait("!!document.getElementById('listen').onclick")

    def close(self):
        self.stack.close()
        with urllib.request.urlopen(self.cdp + "/close/" + self.tab, timeout=5):
            pass


def check_layout(b):
    b.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    for width, height in [(1440, 1000), (1024, 970), (768, 1024), (390, 844)]:
        b.layout(width, height)
        b.show("#top")
        b.screenshot(f"hero-{width}")
        b.show("#proto")
        b.screenshot(f"voice-{width}")
        for opened in ("true", "false"):
            b.js(f"document.querySelector('#voice-settings').open={opened}")
            overflow = b.js("document.documentElement.scrollWidth-document.documentElement.clientWidth")
            assert overflow == 0, (width, opened, overflow)
        print(f"PASS layout {width}px", flush=True)
    b.layout(1440, 1000)
    b.call("Page.bringToFront")
    b.call("Emulation.setFocusEmulationEnabled", enabled=True)
    b.js("document.getElementById('chat-log').focus()")
    for key in ("keyDown", "keyUp"):
        b.call("Input.dispatchKeyEvent", type=key, key="Tab", code="Tab", windowsVirtualKeyCode=9)
    assert b.js("document.querySelector('#words').matches(':focus-visible')"), b.js(
        "[document.activeElement.id, document.hasFocus(), document.visibilityState]")
    b.click("#preview-tour")
    assert b.js("!$('#simulation').hidden && $('#voice-input').hidden")
    b.click(".actions .btn")
    b.show("#proto")


def check_live(b):
    b.click(".examples button:first-child")
    b.wait("$('#reply-latency').textContent==='No reply'")
    assert b.js("!document.querySelector('.assistant')")
    assert b.js("$('.examples button:nth-child(2)').getAttribute('aria-current')==='step'")
    b.click(".examples button:nth-child(2)")
    b.wait("$('#reply-latency').textContent.includes('ms')")
    assert b.js("['Friday','Ben','Thursday'].every(s=>$('.assistant').textContent.includes(s))")
    assert b.js("!$('#stages').hidden")
    b.screenshot("recap")
    b.click("#silence")
    b.click("#jump-notes")
    b.wait("!!$('#insights').childElementCount")
    assert b.js("$('#insights').textContent.includes('Thursday')&&!$('#insights').textContent.includes('Red Water')")
    b.click("#copy-notes")
    b.wait("$('#copy-status').textContent.includes('Notes')")
    b.click(".examples button:nth-child(3)")
    b.wait("!$('#accept-action').hidden")
    assert b.js("$('#action-summary').textContent.includes('Ana')")
    b.click("#accept-action")
    b.wait("!$('#reverse-action').hidden")
    b.click("#reverse-action")
    b.wait("$('#voice-actions').hidden && $('#chat-log').textContent.includes('Undone')")
    print("PASS typed decision, voiced recap, stop, proposal, approve and undo", flush=True)
    b.click("#clear-live")
    assert b.js("!$('#chat-log').childElementCount&&!$('#insights').childElementCount")
    b.click(".examples button:nth-child(2)")
    b.wait("!!document.querySelector('.assistant')")
    assert b.js("$('.assistant').textContent.includes('Nothing')")
    b.click("#clear-live")
    print("PASS clear removes context", flush=True)


def check_clips(b):
    for i in range(1, 6):
        b.click("#clear-live")
        b.click(f"#samples button:nth-child({i})")
        b.wait("!$('#audio-file').disabled && !!$('.chat-line')", 30)
        count = b.js("document.querySelectorAll('.chat-line.user').length")
        assert count == 1, (i, count)
        assert b.js("!!$('.chat-line.assistant')") == (i in (1, 3, 4)), i
        if i == 3:
            b.wait("!$('#accept-action').hidden")
            b.show(".voice-session")
            b.screenshot("approval")
            b.layout(390, 844)
            b.show("#voice-actions")
            b.screenshot("approval-390")
            assert b.js("document.documentElement.scrollWidth===document.documentElement.clientWidth")
            b.click("#edit-action")
            b.wait("$('#words').value.includes('deck') && $('#voice-actions').hidden")
            b.layout(1440, 1000)
        if i == 4:
            assert b.js("$('.assistant').textContent.includes('Friday')")
        print(f"PASS sample {i}", flush=True)
    b.click("#clear-live")
    b.js("$('#samples button').click();$('#cancel-file').click()")
    b.wait("!$('#audio-file').disabled")
    assert b.js("!$('#chat-log').childElementCount")
    b.js("""{const d=new DataTransfer(); d.items.add(new File([], 'empty.wav',{type:'audio/wav'}));
       $('#audio-file').files=d.files;$('#audio-file').dispatchEvent(new Event('change'))}""")
    b.wait("$('#upload-msg').textContent.includes('empty')")
    print("PASS clip cancellation and empty input", flush=True)


def check_reconnect(b):
    b.click("#clear-live")
    b.click(".examples button:first-child")
    b.wait("$('#reply-latency').textContent==='No reply'")
    b.js("window.testSocket.close()")
    b.wait("!$('#retry-conn').hidden")
    b.click("#retry-conn")
    b.wait("$('#connection').dataset.state==='online'")
    b.click(".examples button:nth-child(2)")
    b.wait("!!$('.assistant')")
    assert b.js("$('.assistant').textContent.includes('Ben')")
    b.click("#clear-live")
    print("PASS reconnect resumes meeting", flush=True)
    b.click(".examples button:first-child")
    b.wait("$('#reply-latency').textContent==='No reply'")
    b.click("#make-recap")
    b.wait("!!$('#insights').childElementCount")
    assert b.js("$('#insights').textContent.includes('Ben')")
    # Force a missed resume without waiting out the server retention window.
    b.js("window.testSocket.send(JSON.stringify({type:'clear'}))")
    b.wait("!$('#retry-conn').hidden")
    b.click("#retry-conn")
    b.wait("$('#local-message').textContent.includes('expired')")
    assert b.js("!$('#chat-log').childElementCount&&!$('#insights').childElementCount")
    b.click("#clear-live")
    print("PASS expired session removes stale notes", flush=True)


def check_microphone(b):
    # This check is opt-in and only for the isolated fake-device browser.
    def permission(setting):
        b.call("Browser.setPermission", permission={"name": "microphone"},
               setting=setting, origin=b.origin)
    try:
        permission("denied")
        b.click("#listen")
        b.wait("$('#local-message').textContent.includes('blocked')")
        assert b.js("$('#listen').getAttribute('aria-pressed')==='false'")
        b.click("#clear-live")
        print("PASS microphone denied and controls restored", flush=True)
        permission("granted")
        b.show("#proto")
        b.click("#listen")
        b.wait("!$('#mic-indicator').hidden")
        b.wait("!!$('.assistant') && $('#reply-latency').textContent.includes('ms')", 24)
        heard = b.js("$('.chat-line.user').textContent")
        assert heard.lower().count("red water") == 1, heard
        print("Fake microphone:", heard, flush=True)
        b.wait("window.sawPlayback===true")
        b.screenshot("microphone")
        b.click("#listen")
        b.wait("$('#mic-indicator').hidden")
        b.click("#clear-live")
        print("PASS fake microphone, audio worklet, speech decode and browser playback", flush=True)
    finally:
        b.call("Browser.resetPermissions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8795)
    parser.add_argument("--chrome", type=int, default=9237)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fake-mic", action="store_true",
                        help="Use isolated fake-device Chrome with 1-wake-question.wav%%noloop")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    b = Browser(args.chrome, f"http://127.0.0.1:{args.port}", args.out)
    try:
        b.open()
        check_layout(b)
        check_live(b)
        check_clips(b)
        check_reconnect(b)
        if args.fake_mic:
            check_microphone(b)
        assert not b.errors and not b.external, (b.errors, b.external)
        print("PASS no page errors or off-origin traffic")
    finally:
        b.close()


if __name__ == "__main__":
    main()
