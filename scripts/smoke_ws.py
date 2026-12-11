"""End-to-end smoke test over the real websocket, with no microphone and no keys.

It boots the server in a thread, drives a real websocket client through the whole
protocol (wake by name, quiet when not called, button, permission flow, a forced
drop and resume), and fails loudly if any of it breaks. Unit tests do not cover the
transport; this does.

    python scripts/smoke_ws.py            # self-contained, no server needed
    python scripts/smoke_ws.py --port 8799 # against a server you started
"""
from __future__ import annotations

import argparse
import asyncio
import json
import threading
import time

import websockets


def boot_server(port: int):
    import uvicorn

    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config.load()
    cfg.log_path = "logs/smoke/metrics.jsonl"
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(60):
        if server.started:
            return server
        time.sleep(0.1)
    raise RuntimeError("server did not start")


async def main(port: int) -> int:
    seen: list[str] = []

    async def drain(ws, limit: float = 1.0) -> list[dict]:
        out = []
        try:
            while True:
                ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=limit))
                out.append(ev)
                seen.append(ev.get("type", "?"))
        except asyncio.TimeoutError:
            return out

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
        await ws.send(json.dumps({"type": "hello", "mode": "after"}))
        assert any(e["type"] == "ready" for e in await drain(ws, 0.8))

        # 1. room talk must not wake it
        await ws.send(json.dumps({"type": "text", "text": "the water cooler is broken"}))
        assert any(e["type"] == "ignored" for e in await drain(ws, 0.5))

        # 2. called by name: wakes, answers, then finishes speaking
        await ws.send(json.dumps({"type": "text", "text": "Red Water, what did we decide?"}))
        turn = await drain(ws, 1.0)
        assert any(e["type"] == "wake" for e in turn), turn
        said = next(e["text"] for e in turn if e["type"] == "speak")
        await ws.send(json.dumps({"type": "speech_done", "t": 0}))
        await drain(ws, 0.3)

        # 3. the button wakes it
        await ws.send(json.dumps({"type": "button"}))
        assert any(e["type"] == "wake" for e in await drain(ws, 0.5))

        # 4. one action, permission first, then undo
        await ws.send(json.dumps({"type": "text",
                                  "text": "Red Water, follow up for Ana to send the deck"}))
        prop = await drain(ws, 1.0)
        proposal = next(e for e in prop if e["type"] == "tool_proposal")
        assert proposal["action"]["state"] == "proposed"
        await ws.send(json.dumps({"type": "approve", "id": proposal["action"]["id"]}))
        done = await drain(ws, 0.8)
        assert any(e["type"] == "tool_result" and e["action"]["state"] == "executed" for e in done)
        await ws.send(json.dumps({"type": "undo", "id": proposal["action"]["id"]}))
        undone = await drain(ws, 0.8)
        assert any(e["type"] == "tool_result" and e["action"]["state"] == "undone" for e in undone)

        # 5. a dropped socket keeps the conversation
        await ws.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
        await drain(ws, 0.6)
        await ws.send(json.dumps({"type": "drop"}))
        await ws.send(json.dumps({"type": "resume"}))
        resumed = await drain(ws, 0.8)
        assert any(e["type"] == "resumed" for e in resumed), resumed

    print(json.dumps({"ok": True, "first_reply": said, "event_types": seen}, indent=2)[:1400])
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()
    if args.port:
        raise SystemExit(asyncio.run(main(args.port)))
    srv = boot_server(8799)
    try:
        raise SystemExit(asyncio.run(main(8799)))
    finally:
        srv.should_exit = True
