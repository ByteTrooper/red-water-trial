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
    assert b.js("!$('.signal-map').hidden && $('#turn-trace').hidden")
    b.click(".actions .btn")
    assert b.js("$('.signal-map').hidden")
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
    b.wait("$('#turn-picker').options.length===2")
    assert b.js("$('#turn-parts button:nth-child(2) b').textContent==='Skipped'")
    assert b.js("$('#trace-result').textContent.includes('Send to playback')")
    b.js("$('#turn-picker').selectedIndex=1;$('#turn-picker').dispatchEvent(new Event('change'))")
    assert b.js("$('#turn-parts button:nth-child(3) b').textContent==='No match'")
    b.click("#turn-parts button:nth-child(3)")
    assert b.js("$('#turn-detail').textContent.includes('quiet')")
    # Keyboard only: Enter on a focused stage selects it and keeps a visible focus ring.
    b.js("$('#turn-parts button:nth-child(4)').focus()")
    for key in ("keyDown", "keyUp"):
        extra = {"text": "\r"} if key == "keyDown" else {}
        b.call("Input.dispatchKeyEvent", type=key, key="Enter", code="Enter", windowsVirtualKeyCode=13, **extra)
    assert b.js("$('#turn-parts button:nth-child(4)').getAttribute('aria-pressed')==='true'")
    assert b.js("$('#turn-parts button:nth-child(4)').matches(':focus-visible')")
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
    assert b.js("$('#turn-trace').hidden&&!$('#turn-picker').options.length")
    b.click(".examples button:nth-child(2)")
    b.wait("!!document.querySelector('.assistant')")
    assert b.js("$('.assistant').textContent.includes('Nothing')")
    b.click("#clear-live")
    print("PASS clear removes context", flush=True)


def check_meeting_tools(b):
    b.click("#reply-mode")
    b.click(".examples button:first-child")
    b.wait("$('#reply-latency').textContent==='No reply'")
    b.click(".examples button:nth-child(2)")
    b.wait("$('#ms-tts').textContent==='Off'")
    assert b.js("$('#reply-latency').textContent==='Text only'")
    b.click("#make-recap")
    b.wait("$('#insights').childElementCount===2")
    b.show("#conversation")
    b.screenshot("notes")
    b.click("#note-filters button:last-child")
    assert b.js("!$('#insights').textContent.includes('Friday')")
    b.click("#note-filters button:first-child")
    b.js("$('#note-search').value='ben';$('#note-search').dispatchEvent(new Event('input'))")
    assert b.js("$('#insights').childElementCount===1 && $('#insights').textContent.includes('Ben')")
    b.js("""window.savedNotes=null;
      const oldCreate=URL.createObjectURL;URL.createObjectURL=function(blob){
        blob.text().then(s=>window.savedNotes=s);return oldCreate(blob)
      };
      const oldClick=HTMLAnchorElement.prototype.click;
      HTMLAnchorElement.prototype.click=function(){if(!this.download)oldClick.call(this)}""")
    b.click("#save-notes")
    b.wait("window.savedNotes?.includes('Ben')")
    assert not b.js("window.savedNotes.includes('Friday')")
    assert not b.js("window.savedNotes.includes('Draft task')")
    b.click("#save-timing")
    b.wait("window.savedNotes?.startsWith('turn,input,gate,engine')")
    assert b.js("window.savedNotes.includes('Text only')&&!/Thursday|Ben|Friday|budget/.test(window.savedNotes)")
    b.js("URL.createObjectURL=oldCreate;HTMLAnchorElement.prototype.click=oldClick")
    b.click("#ask-notes button:nth-of-type(2)")
    b.wait("$('#chat-log').lastElementChild.textContent.includes('Thursday')")
    b.wait("$('#notes-answer p').textContent.includes('Thursday')")
    assert b.js("$('#note-search').value==='ben'&&$('#insights').childElementCount===1")
    b.screenshot("deadline")
    b.click("#answer-dismiss")
    assert b.js("$('#notes-answer').hidden && document.activeElement.dataset.question.includes('deadlines')")
    b.js("$('#words').value='unsent text'")
    b.click(".draft-note")
    assert b.js("$('#words').value==='unsent text'")
    b.js("$('#words').value=''")
    b.click(".draft-note")
    assert b.js("$('#words').value.includes('Ben')&&$('#words').value.includes('Thursday')")
    assert b.js("$('#voice-actions').hidden")
    b.js("$('#say-form').requestSubmit()")
    b.wait("!$('#accept-action').hidden&&$('#action-summary').textContent.includes('Ben')")
    assert b.js("$('#reverse-action').hidden")
    b.click("#reject-action")
    b.wait("$('#voice-actions').hidden")
    b.click("#capture-toggle")
    b.wait("$('#capture-toggle').getAttribute('aria-pressed')==='false'")
    b.js("$('#words').value='We decided to cancel on Wednesday.';$('#say-form').requestSubmit()")
    b.wait("$('#chat-log').textContent.includes('Wednesday')")
    b.click("#make-recap")
    b.wait("!$('#note-search').value && $('#insights').childElementCount===2")
    assert b.js("!$('#insights').textContent.includes('Wednesday')&&$('#insights').textContent.includes('Friday')")
    b.click("#capture-toggle")
    b.wait("$('#capture-toggle').getAttribute('aria-pressed')==='true'")
    b.js("$('#words').value='Red Water, stop.';$('#say-form').requestSubmit()")
    b.wait("$('#local-message').textContent.includes('Quiet until called')")
    assert b.js("$('#silence').disabled && $('#reply-latency').textContent==='No reply'")
    b.click("#clear-live")
    assert b.js("$('#note-browser').hidden&&$('#save-notes').hidden&&!$('#note-search').value")
    b.click("#reply-mode")
    for width in (1440, 1024, 768, 390):
        b.layout(width, 900)
        b.show("#research")
        assert b.js("$('.bench').getBoundingClientRect().height>0")
        for button in range(1, 1 + b.js("document.querySelectorAll('.bench-select button').length")):
            b.click(f".bench-select button:nth-child({button})")
            assert b.js("document.documentElement.scrollWidth<=document.documentElement.clientWidth")
            assert b.js("document.querySelectorAll('.bench article:not([hidden])').length===1")
        b.click("#see-echo")
        assert b.js("!$('#drift-test').hidden")
        b.click("[data-path=isolated]")
        assert b.js("$('#echo-comparison b').textContent==='0 / 48'")
        b.click("[data-path=drift]")
        assert b.js("$('#echo-comparison b').textContent==='26 / 48'")
        b.click("[data-path=change]")
        b.click("#echo-soft")
        assert b.js("$('#echo-hits div:last-child b').textContent==='44 / 48'")
        b.click("#echo-soft")
        b.show("#drift-test")
        b.screenshot(f"research-{width}")
    b.click(".bench-select button:first-child")
    b.click("#try-detailed")
    assert b.js("$('#voice-settings').open")
    b.click("#careful")
    b.layout(1440, 1000)
    b.show("#proto")
    print("PASS text-only, filtered export, deadline lookup and experiments", flush=True)


def check_clips(b):
    for i in range(1, 6):
        b.click("#clear-live")
        b.click(f"#samples button:nth-child({i})")
        b.wait("!$('#audio-file').disabled && !!$('.chat-line')", 30)
        count = b.js("document.querySelectorAll('.chat-line.user').length")
        assert count == 1, (i, count)
        assert b.js("!!$('.chat-line.assistant')") == (i in (1, 3, 4)), i
        assert b.js("$('#turn-picker').options[0].textContent.includes('Recording')")
        assert b.js("$('#turn-parts button:nth-child(2) b').textContent.includes('ms')")
        if i == 1:
            for width in (1440, 1024, 768, 390):
                b.layout(width, 900)
                b.show("#turn-trace")
                b.screenshot(f"timing-{width}")
                assert b.js("document.documentElement.scrollWidth===document.documentElement.clientWidth")
            b.layout(1440, 1000)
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
        b.wait("$('#trace-result').textContent.includes('Speech end to playback')")
        assert b.js("$('#turn-parts button:first-child b').textContent.includes('ms')")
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
        check_meeting_tools(b)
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
