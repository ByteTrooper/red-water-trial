"""The device, for the hand-rolled stack: a websocket client that behaves like the page.

It streams a clip into `redwater.server` 20 ms at a time, says when the speech ended,
and stamps the moment the first reply audio arrives. A cut-in is the same clip stream
continued while the reply is playing, which is exactly what the page's microphone does.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time

import websockets

from spike.livekit.measure import audio as audio_mod

FRAME_S = audio_mod.FRAME_MS / 1000


def _now() -> float:
    return time.time() * 1000


async def run_turn(port: int, clip: str, cutin: str | None = None, mode: str = "after",
                   cutin_after_ms: float = 700.0, timeout: float = 25.0) -> dict:
    pcm = audio_mod.load_pcm(clip)
    frames = audio_mod.frames(pcm)
    speech_end_in_clip = audio_mod.speech_end_ms(pcm)
    out: dict = {"stack": "current", "clip": clip, "events": []}

    def ev(name: str, **kw):
        out["events"].append({"event": name, "t": _now(), **kw})

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=8 << 20) as ws:
        await ws.send(json.dumps({"type": "hello", "mode": mode}))
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            if msg.get("type") == "ready":
                break
        ev("ready")

        # speak the clip into the microphone, at real time
        t_first_frame = _now()
        for i, frame in enumerate(frames):
            await ws.send(json.dumps({"type": "audio", "pcm": base64.b64encode(frame).decode(),
                                      "playing": False, "t": i * audio_mod.FRAME_MS}))
            await asyncio.sleep(FRAME_S)
        t_last_frame = _now()
        ev("speech_end", clip_ms=round(speech_end_in_clip, 1))
        await ws.send(json.dumps({"type": "speech_end", "t": 0}))
        t_speech_end = _now()

        deadline = time.monotonic() + timeout
        first_audio = None
        last_audio = None
        cutin_started = None
        stop_seen = None
        cutin_frames = audio_mod.frames(audio_mod.load_pcm(cutin)) if cutin else []
        cutin_task = None

        async def stream_cutin():
            nonlocal cutin_started, last_audio
            cutin_started = _now()
            ev("cutin_start")
            for i, frame in enumerate(cutin_frames):
                if stop_seen:
                    break
                await ws.send(json.dumps({"type": "audio",
                                          "pcm": base64.b64encode(frame).decode(),
                                          "playing": True, "t": i * audio_mod.FRAME_MS}))
                await asyncio.sleep(FRAME_S)

        while time.monotonic() < deadline:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=0.5))
            except asyncio.TimeoutError:
                continue
            kind = msg.get("type")
            if kind in ("speak", "audio_chunk"):
                if msg.get("text"):
                    ev("reply", text=msg.get("text", ""))
                if msg.get("audio"):
                    if first_audio is None:
                        first_audio = _now()
                        ev("first_audio", reply_ms_from_speech_end=round(first_audio - t_speech_end, 1))
                        if cutin_frames and cutin_task is None:
                            cutin_task = asyncio.create_task(_delayed(stream_cutin, cutin_after_ms / 1000))
                    last_audio = _now()
            elif kind == "stop":
                stop_seen = _now()
                ev("stop_event", reply_ms_from_speech_end=round(stop_seen - t_speech_end, 1))
                await ws.send(json.dumps({"type": "stop_ack", "t": 0}))
            elif kind == "stopped":
                ev("stopped", stop_ms=msg.get("stop_ms"))
                break
            elif kind == "error":
                ev("error", message=msg.get("message"))
                break
            elif kind == "speak":
                ev("reply", text=msg.get("text", ""))
            elif kind == "ignored":
                ev("ignored", reason=msg.get("reason"))
            elif kind == "transcript":
                ev("transcript", text=msg.get("text"))
            elif kind == "audio_end":
                # the whole reply has been spoken; a cut-in run keeps going for the stop
                if not cutin_frames:
                    break
            elif kind == "speech_done":
                break

        if cutin_task and not cutin_task.done():
            cutin_task.cancel()

    out["speech_end_ms"] = round(speech_end_in_clip, 1)
    out["t_speech_end"] = t_speech_end
    out["t_first_frame"] = t_first_frame
    out["t_last_frame"] = t_last_frame
    out["first_audio_ms"] = round(first_audio - t_speech_end, 1) if first_audio else None
    out["stop_ms"] = (round(last_audio - cutin_started, 1)
                      if (last_audio and cutin_started) else None)
    out["cutin_start"] = cutin_started
    out["last_audio"] = last_audio
    return out


async def _delayed(fn, delay: float):
    await asyncio.sleep(delay)
    await fn()
