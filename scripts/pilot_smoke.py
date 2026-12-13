"""Exercise the device server over loopback with cached models and supplied samples."""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import platform
import socket
import tempfile
import wave
from pathlib import Path

import uvicorn
import websockets

from redwater.config import Config
from redwater.server import create_app

DEFAULT = Path(__file__).resolve().parents[1] / "showcase" / "samples"


async def send(ws, kind, **data):
    await ws.send(json.dumps({"type": kind, **data}))


async def until(ws, wanted):
    events = []
    while True:
        event = json.loads(await asyncio.wait_for(ws.recv(), timeout=240))
        if event["type"] == "error":
            raise RuntimeError(event["message"])
        events.append(event)
        if event["type"] == wanted:
            return events


async def sample(url, path: Path, *, stream=False):
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (16000, 2, 1)
        pcm = w.readframes(w.getnframes())
    async with websockets.connect(url, ping_timeout=None, open_timeout=60) as ws:
        await send(ws, "hello")
        ready = (await until(ws, "ready"))[-1]
        assert ready["endpoint"] == "server" and not ready["stt_note"], ready["stt_note"]
        for i in range(0, len(pcm), 1024):
            part = pcm[i:i + 1024]
            await send(ws, "audio", pcm=base64.b64encode(part).decode(), clip=not stream)
        if stream:
            for _ in range(55):
                await send(ws, "audio", pcm=base64.b64encode(bytes(1024)).decode())
            events = await until(ws, "turn_timing")
        else:
            await send(ws, "speech_end", clip=True)
            events = await until(ws, "clip_done")
        types = [e["type"] for e in events]
        assert types.count("transcript") == 1, types
        should_wake = path.name[0] in "134"
        assert types.count("wake") == types.count("speak") == int(should_wake), types
        assert ("ignored" in types) != should_wake, types
        if path.name.startswith("3"):
            action = next(e["action"] for e in events if e["type"] == "tool_proposal")
            assert action["state"] == "proposed" and "deck" in action["args"]["title"]
            print("Recognised owner:", action["args"]["owner"], "(reference Ana)")
        if path.name.startswith("4"):
            assert "friday" in next(e["text"].lower() for e in events if e["type"] == "speak")
        print("PASS", "VAD" if stream else "clip", path.name, ", ".join(types), flush=True)


async def conversation(url):
    async with websockets.connect(url, ping_timeout=None) as ws:
        await send(ws, "hello", client_id="pilot-smoke")
        await until(ws, "ready")
        await send(ws, "text", text="Ben owns the budget by Thursday.")
        await until(ws, "ignored")
        await send(ws, "text", text="Red Water, who owns the budget?")
        spoken = (await until(ws, "speak"))[-1]
        assert "Ben" in spoken["text"] and "Thursday" in spoken["text"]
        for i in range(3):
            await send(ws, "audio", playing=True, t=100 + 32 * i,
                       pcm=base64.b64encode(b"\x00\x30" * 512).decode())
        await until(ws, "stop")
        await send(ws, "stop_ack", t=200)
        await until(ws, "stopped")
        await send(ws, "text", text="Follow up for Ana to send the deck")
        action = (await until(ws, "tool_proposal"))[-1]["action"]
        assert action["state"] == "proposed" and action["args"]["owner"] == "Ana"
        await send(ws, "approve", id=action["id"])
        assert (await until(ws, "tool_result"))[-1]["action"]["state"] == "executed"
        await send(ws, "undo", id=action["id"])
        assert (await until(ws, "tool_result"))[-1]["action"]["state"] == "undone"
    async with websockets.connect(url, ping_timeout=None) as ws:
        await send(ws, "hello", client_id="pilot-smoke")
        assert (await until(ws, "ready"))[-1]["resumed_session"]
        await send(ws, "clear")
        await ws.wait_closed()
    async with websockets.connect(url, ping_timeout=None) as ws:
        await send(ws, "hello", client_id="pilot-smoke")
        assert not (await until(ws, "ready"))[-1]["resumed_session"]
    print("PASS meeting, interruption, approval, undo, reconnect and clear", flush=True)


async def main(args):
    print(platform.machine(), platform.python_version(), "compatibility only", flush=True)
    if args.arm64 and platform.machine() not in ("aarch64", "arm64"):
        raise SystemExit("Expected an ARM64 interpreter")
    os.environ.setdefault("REDWATER_REVISION", "local-smoke")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        app = create_app(Config(log_path=str(Path(tmp) / "smoke.jsonl")))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws_ping_timeout=None))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("Startup failed")
                await asyncio.sleep(0.05)
            url = f"ws://127.0.0.1:{port}/ws"
            await conversation(url)
            await sample(url, args.samples / "1-wake-question.wav", stream=True)
            if args.all:
                for num in range(1, 6):
                    await sample(url, next(args.samples.glob(f"{num}-*.wav")))
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, default=DEFAULT)
    parser.add_argument("--arm64", action="store_true")
    parser.add_argument("--all", action="store_true", help="Also exercise the five upload examples")
    asyncio.run(main(parser.parse_args()))
