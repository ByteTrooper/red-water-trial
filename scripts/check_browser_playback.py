"""Drive the real page in headless Chrome with a fake microphone and speaker.

The point is the thing no unit test can show: a real browser opening the real page,
hearing a real clip through Chrome's fake capture device, and playing the reply audio
through its audio stack while the page times the first sound itself.

    python scripts/check_browser_playback.py <repo> <port> <tts> <out-prefix> [seconds]

Needs google-chrome on PATH. It boots the server itself, opens the page with Chrome's
fake microphone (playing the clip) and fake speaker, drives one turn through the page's
own socket, and prints the page log, the playback trace it sampled, the metrics rows the
page wrote, and saves a screenshot. The turn is typed rather than spoken because Chrome's
fake capture loops the clip, so the server endpointer never sees an end of speech.

Prints the page log lines, the metrics rows the page wrote, and saves a screenshot.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import websockets

CLIP = os.environ.get("REDWATER_CLIP", "evals/audio/eval-set/question-decisions.wav")
PROFILE = "/tmp/redwater-chrome-profile"


def boot(repo: str, port: int, tts: str):
    import uvicorn

    sys.path.insert(0, repo)
    os.chdir(repo)
    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config.load()
    cfg.tts = tts
    cfg.llm = "hosted"
    cfg.stt = "local"
    cfg.log_path = f"/tmp/redwater-page-{tts}.jsonl"
    Path(cfg.log_path).unlink(missing_ok=True)
    app = create_app(cfg)
    app.state.stt.preload()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(150):
        if server.started:
            return server, cfg.log_path, app
        time.sleep(0.1)
    raise RuntimeError("server did not start")


def chrome(port: int):
    subprocess.run(["rm", "-rf", PROFILE], check=False)
    return subprocess.Popen([
        "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
        "--autoplay-policy=no-user-gesture-required",
        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={CLIP}",
        f"--user-data-dir={PROFILE}", "--remote-debugging-port=9333",
        "--window-size=1280,900", f"http://127.0.0.1:{port}/",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def cdp_target():
    for _ in range(80):
        try:
            import urllib.request

            pages = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=1).read())
            page = next((p for p in pages if p.get("type") == "page"), None)
            if page:
                return page["webSocketDebuggerUrl"]
        except Exception:
            pass
        await asyncio.sleep(0.25)
    raise RuntimeError("no devtools target")


async def drive(url: str, out: str, seconds: float):
    async with websockets.connect(url, max_size=20_000_000) as ws:
        counter = {"id": 0}

        async def call(method, params=None):
            counter["id"] += 1
            await ws.send(json.dumps({"id": counter["id"], "method": method,
                                      "params": params or {}}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == counter["id"]:
                    return msg

        async def evaluate(expr, await_promise=False):
            r = await call("Runtime.evaluate", {"expression": expr, "awaitPromise": await_promise,
                                                "returnByValue": True})
            return (r.get("result", {}).get("result") or {}).get("value")

        await call("Page.enable")
        await call("Runtime.enable")
        await asyncio.sleep(1.5)
        await evaluate("startListening()", await_promise=True)
        await evaluate("""(() => { window.__maxrms = 0; window.__frames = 0;
            const n = state.node, orig = n.onaudioprocess;
            n.onaudioprocess = (e) => { const f = e.inputBuffer.getChannelData(0);
              let s = 0; for (let i = 0; i < f.length; i++) s += f[i]*f[i];
              window.__maxrms = Math.max(window.__maxrms, Math.sqrt(s/f.length));
              window.__frames += 1; orig(e); };
            return 'probe installed'; })()""")
        # let the clip play in, the turn end, the reply come back and play out
        await evaluate("""(() => { try { state.stream.getAudioTracks()[0].enabled = false; } catch (e) {}
            window.__trace = []; window.__t0 = performance.now();
            setInterval(() => window.__trace.push([Math.round(performance.now() - window.__t0),
              state.playing ? 1 : 0]), 250);
            state.lastSpeechEnd = performance.now();
            ['We decided to move the launch to the second week of January.',
             'Ana will own the pricing page.',
             'The vendor quote is still unsigned.'].forEach((line) => send({type: 'text', text: line}));
            send({type: 'speech_end', t: performance.now()});
            send({type: 'text', text: 'Red Water, give me the decisions, the owners and the open questions.'});
            return 'turn sent'; })()""")
        await asyncio.sleep(seconds)
        log = await evaluate("document.getElementById('log').innerText")
        probe = await evaluate("'trace=' + JSON.stringify(window.__trace)")
        shot = await call("Page.captureScreenshot", {"format": "png"})
        data = (shot.get("result") or {}).get("data")
        if data:
            Path(f"{out}.png").write_bytes(base64.b64decode(data))
        return (log or ""), (probe or "")


def main() -> int:
    repo, port, tts, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    seconds = float(sys.argv[5]) if len(sys.argv) > 5 else 16.0
    server, log_path, app = boot(repo, port, tts)
    proc = chrome(port)
    try:
        url = asyncio.run(cdp_target())
        log, probe = asyncio.run(drive(url, out, seconds))
    finally:
        proc.terminate()
    rows = []
    p = Path(log_path)
    if p.exists():
        rows = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    print("=== page log ===")
    print(log)
    print("=== page probe:", probe, "| audio frames at server:", app.state.frames, "===")
    print("=== metrics rows ===")
    for row in rows:
        print(json.dumps(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
