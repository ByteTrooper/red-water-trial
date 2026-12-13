"""Drive the real page in a real browser and time what the user hears.

Two modes, one measurement. Both open the actual page in headless Chrome, let it play
the reply through its own audio stack, sample the page's `playing` state every 250 ms,
read the `response_ms` row the page itself wrote (its clock: speech end -> first sound),
and save a screenshot.

  local:  python scripts/check_browser_playback.py --tts sarvam_stream --out /tmp/run
          boots the app on this machine and drives a turn through the page's socket.

  live:   python scripts/check_browser_playback.py --url https://<service>.onrender.com \\
              --user-file U --password-file P --out /tmp/live
          opens the hosted page behind its shared login and does the same.

The turn is typed through the page's own socket rather than spoken: Chrome's fake capture
device loops its clip, so the server endpointer never sees an end of speech. The
microphone path is still live (frames reach the server) and the page's stop path can be
exercised by leaving the fake mic unmuted.

Needs google-chrome on PATH.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

PROFILE = "/tmp/redwater-chrome-profile"
QUESTION = "Red Water, give me the decisions, the owners and the open questions."
CONTEXT = ["We decided to move the launch to the second week of January.",
           "Ana will own the pricing page.",
           "The vendor quote is still unsigned."]


def boot(repo: str, port: int, tts: str, clip: str):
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
            return cfg.log_path, app, None
        time.sleep(0.1)
    raise RuntimeError("server did not start")


def chrome(url: str, clip: str):
    subprocess.run(["rm", "-rf", PROFILE], check=False)
    return subprocess.Popen([
        "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
        "--autoplay-policy=no-user-gesture-required",
        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={clip}",
        f"--user-data-dir={PROFILE}", "--remote-debugging-port=9333",
        "--window-size=1280,900", url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def cdp_target():
    import urllib.request

    for _ in range(80):
        try:
            pages = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=1).read())
            page = next((p for p in pages if p.get("type") == "page"), None)
            if page:
                return page["webSocketDebuggerUrl"]
        except Exception:
            pass
        await asyncio.sleep(0.25)
    raise RuntimeError("no devtools target")


AUTH: dict[str, str] = {}


async def drive(url: str, target: str, out: str, seconds: float, user: str = "",
                password: str = ""):
    if user:
        AUTH["token"] = base64.b64encode(f"{user}:{password}".encode()).decode()
    import websockets

    async with websockets.connect(url, max_size=20_000_000) as ws:
        pending: dict[int, asyncio.Future] = {}
        counter = {"id": 0}

        async def reader():
            """One reader for the socket: answers the login challenge and resolves calls."""
            while True:
                msg = json.loads(await ws.recv())
                mid = msg.get("id")
                if mid in pending and not pending[mid].done():
                    pending[mid].set_result(msg)
                elif msg.get("method") == "Fetch.requestPaused":
                    counter["id"] += 1
                    params = {"requestId": msg["params"]["requestId"]}
                    if AUTH.get("token"):
                        given = (msg["params"]["request"].get("headers") or {})
                        headers = [{"name": k, "value": v} for k, v in given.items()
                                   if k.lower() != "authorization"]
                        headers.append({"name": "Authorization",
                                        "value": "Basic " + AUTH["token"]})
                        params["headers"] = headers
                    await ws.send(json.dumps({"id": counter["id"],
                                              "method": "Fetch.continueRequest",
                                              "params": params}))
                elif msg.get("method") == "Fetch.authRequired":
                    counter["id"] += 1
                    await ws.send(json.dumps({
                        "id": counter["id"], "method": "Fetch.continueWithAuth",
                        "params": {"requestId": msg["params"]["requestId"],
                                   "authChallengeResponse": {
                                       "response": "ProvideCredentials",
                                       "username": user, "password": password}}}))

        async def call(method, params=None):
            counter["id"] += 1
            mid = counter["id"]
            pending[mid] = asyncio.get_running_loop().create_future()
            await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            try:
                return await asyncio.wait_for(pending[mid], timeout=25)
            except asyncio.TimeoutError:
                print(f"[cdp] {method} timed out", flush=True)
                return {"error": "timeout"}

        async def evaluate(expr, await_promise=False):
            r = await call("Runtime.evaluate", {"expression": expr, "awaitPromise": await_promise,
                                                "returnByValue": True})
            return (r.get("result", {}).get("result") or {}).get("value")

        task = asyncio.ensure_future(reader())
        await call("Page.enable")
        await call("Runtime.enable")
        if user:  # the hosted page sits behind one shared login: add the header ourselves
            await call("Fetch.enable", {"patterns": [{"urlPattern": "*",
                                                      "requestStage": "Request"}]})
        await call("Page.navigate", {"url": target})
        for _ in range(40):                      # wait for the page's own script
            ready = await evaluate("document.readyState === 'complete'"
                                   " && typeof startListening === 'function'")
            print(f"[cdp] page ready={ready!r} href={await evaluate('location.href')!r}",
                  flush=True)
            if ready:
                break
            await asyncio.sleep(0.5)
        await asyncio.sleep(0.5)
        await evaluate("startListening()", await_promise=True)
        script = (
            "(() => { try { state.stream.getAudioTracks()[0].enabled = false; } catch (e) {}"
            "window.__trace = []; window.__t0 = performance.now();"
            "setInterval(() => window.__trace.push([Math.round(performance.now() - window.__t0),"
            "state.playing ? 1 : 0]), 250);"
            "state.lastSpeechEnd = performance.now();"
            f"{json.dumps(CONTEXT)}.forEach((line) => send({{type: 'text', text: line}}));"
            "send({type: 'speech_end', t: performance.now()});"
            f"send({{type: 'text', text: {json.dumps(QUESTION)}}});"
            "return 'turn sent'; })()"
        )
        await evaluate(script)
        await asyncio.sleep(seconds)
        log = await evaluate("document.getElementById('log').innerText")
        trace = await evaluate("JSON.stringify(window.__trace)")
        stack = await evaluate("(document.getElementById('badge-stack')||{}).textContent")
        measured = await evaluate("(document.getElementById('m-response')||{}).textContent")
        shot = await call("Page.captureScreenshot", {"format": "png"})
        data = (shot.get("result") or {}).get("data")
        if data:
            Path(f"{out}.png").write_bytes(base64.b64decode(data))
        task.cancel()
        return {"log": log or "", "trace": trace or "", "stack": stack, "measured": measured}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="", help="live page to open; omit to boot locally")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--tts", default="sarvam_stream")
    ap.add_argument("--clip", default="evals/audio/eval-set/question-decisions.wav")
    ap.add_argument("--out", default="/tmp/redwater-playback")
    ap.add_argument("--seconds", type=float, default=16.0)
    ap.add_argument("--user-file", default="")
    ap.add_argument("--password-file", default="")
    args = ap.parse_args(argv)

    user = password = ""
    if args.user_file:
        user = Path(args.user_file).read_text().strip()
    if args.password_file:
        password = Path(args.password_file).read_text().strip()

    app = None
    log_path = ""
    target = args.url
    if not target:
        log_path, app, _ = boot(args.repo, args.port, args.tts, args.clip)
        target = f"http://127.0.0.1:{args.port}/"
    elif user:
        # credentials in the URL for the first navigation; the auth cache carries them
        scheme, rest = target.split("://", 1)
        target = f"{scheme}://{user}:{password}@{rest}"

    proc = chrome("about:blank", args.clip)
    try:
        url = asyncio.run(cdp_target())
        result = asyncio.run(drive(url, target, args.out, args.seconds, user, password))
    finally:
        proc.terminate()

    print("=== stack badge ===")
    print(result["stack"])
    print("=== page clock (measured now) ===")
    print(result["measured"])
    print("=== page log ===")
    print(result["log"])
    print("=== playback trace (ms, playing) ===")
    print(result["trace"])
    if log_path and Path(log_path).exists():
        print("=== metrics rows written by the page ===")
        for line in Path(log_path).read_text().splitlines():
            if line.strip():
                print(line)
    print(f"=== screenshot: {args.out}.png ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
