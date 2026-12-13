"""Measure speech end -> first reply audio, over the real socket, on this machine.

The page measures the same number (`response_ms`) in `app.js`, at the moment the
speaker starts. This harness drives the same websocket the page drives, with the same
clock convention, and reports the moment the first audio for the reply reaches the
client socket. It is the page's number minus the browser's own playback start, and
both arms of a comparison are measured here the same way.

    REDWATER_LLM=hosted REDWATER_TTS=sarvam_stream \
    GROQ_API_KEY=... SARVAM_API_KEY=... \
    python scripts/measure_response.py --runs 6 --out logs/response-stream.json

What is real: the recogniser (faster-whisper tiny.en), the model (the configured hosted
engine), the voice (the configured TTS provider), and the clock. What is not: a
microphone, a speaker and a room. The clip is played into the socket as PCM, exactly as
the page sends it.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import statistics
import threading
import time
import wave
from pathlib import Path

import websockets


def boot(port: int, log_path: str):
    import uvicorn

    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config.load()
    cfg.log_path = log_path
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(120):
        if server.started:
            return server
        time.sleep(0.1)
    raise RuntimeError("server did not start")


def read_wav(path: str | Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{path}: need mono 16-bit PCM")
        return w.readframes(w.getnframes()), w.getframerate()


def frames(pcm: bytes, rate: int, frame_ms: int = 20):
    step = int(rate * frame_ms / 1000) * 2
    for i in range(0, len(pcm), step):
        yield pcm[i : i + step]


CONTEXT = ("We decided to move the launch to the second week of January. "
           "Ana will own the pricing page. The vendor quote is still unsigned.")


async def one_run(port: int, pcm: bytes, rate: int, client_id: str,
                  context: str = "", question: str = "") -> dict:
    """One turn over a fresh socket; returns the response time and the stage timings."""
    t0 = time.monotonic()

    def now() -> float:
        return (time.monotonic() - t0) * 1000

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=8_000_000) as ws:
        await ws.send(json.dumps({"type": "hello", "mode": "after", "client_id": client_id}))
        ready = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        if ready.get("type") != "ready":
            raise RuntimeError(f"handshake: {ready}")
        if context:  # meeting talk in the room, before the question: the demo's condition
            await ws.send(json.dumps({"type": "text", "text": context}))
            await asyncio.wait_for(ws.recv(), timeout=20)
        if question:
            # typed input, for tuning which question is measured; it skips the recogniser
            t_speech_end = now()
            await ws.send(json.dumps({"type": "speech_end", "t": t_speech_end}))
            await asyncio.sleep(0.05)
            await ws.send(json.dumps({"type": "text", "text": question}))
        else:
            for chunk in frames(pcm, rate):
                await ws.send(json.dumps({"type": "audio", "playing": False,
                                          "pcm": base64.b64encode(chunk).decode(), "t": now()}))
                await asyncio.sleep(0)  # keep the socket readable between frames
            t_speech_end = now()
            await ws.send(json.dumps({"type": "speech_end", "t": t_speech_end}))
        first_audio_at = None
        sent_first = False
        seen: list[dict] = []
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=45))
            seen.append(msg)
            kind = msg.get("type")
            if first_audio_at is None and kind in ("speak", "audio_chunk") and (
                    msg.get("audio") or kind == "audio_chunk"):
                first_audio_at = now()
                if not sent_first:
                    sent_first = True
                    await ws.send(json.dumps({"type": "first_audio", "t": first_audio_at}))
            if kind == "error":
                break
            if kind in ("speech_done", "audio_end") or (
                    kind == "speak" and not msg.get("stream")):
                # the whole reply is out; the measurement is already in hand
                if first_audio_at is not None:
                    break
            if kind == "no_speech":
                break
        try:  # the stage split arrives just after the audio ends
            seen.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=5)))
        except (asyncio.TimeoutError, Exception):
            pass
        transcript = next((m["text"] for m in seen if m.get("type") == "transcript"), "")
        timing = next((m for m in seen if m.get("type") == "turn_timing"), {})
        reply = " ".join(m.get("text", "") for m in seen
                         if m.get("type") in ("speak", "say"))
        return {"response_ms": None if first_audio_at is None else round(first_audio_at - t_speech_end, 1),
                "brain": timing.get("brain"),
                "transcript": transcript, "reply": reply[:200],
                "tts_ms": timing.get("tts_ms"), "stt_ms": timing.get("stt_ms"),
                "brain_ms": timing.get("brain_ms"), "total_ms": timing.get("total_ms"),
                "events": [m.get("type") for m in seen]}


def stats(values: list[float]) -> dict:
    values = sorted(v for v in values if v is not None)
    if not values:
        return {"n": 0}
    return {"n": len(values), "median": round(statistics.median(values), 1),
            "min": round(values[0], 1), "max": round(values[-1], 1),
            "all": [round(v, 1) for v in values]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="measure_response", description=__doc__)
    ap.add_argument("--clip", default="evals/audio/eval-set/synth-02-wake-phrase.wav")
    ap.add_argument("--runs", type=int, default=6)
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--label", default="response")
    ap.add_argument("--out", default="")
    ap.add_argument("--context", default=CONTEXT,
                    help="meeting talk sent before the question ('' for none)")
    ap.add_argument("--pause", type=float, default=5.0,
                    help="seconds between runs, so a free-tier rate limit is not the story")
    ap.add_argument("--question", default="", help="typed question instead of the clip")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    pcm, rate = read_wav(args.clip)
    log_path = f"/tmp/{args.label}-metrics.jsonl"
    Path(log_path).unlink(missing_ok=True)
    boot(args.port, log_path)
    runs = []
    for i in range(args.runs):
        for attempt in range(4):
            try:
                run = asyncio.run(one_run(args.port, pcm, rate, f"measure-{args.label}-{i}",
                                          args.context, args.question))
            except Exception as exc:  # one bad run must not lose the others
                run = {"response_ms": None, "error": f"{type(exc).__name__}: {exc}"}
            # a free-tier 429 falls back to the rules brain, which is a different model:
            # that run says nothing about the comparison, so wait out the minute and retry
            fell_back = (run.get("brain") or {}).get("fallback_reason")
            if fell_back and attempt < 3:
                print(f"  run {i}: brain fell back ({fell_back}); waiting to retry")
                time.sleep(30)
                continue
            break
        runs.append(run)
        if i < args.runs - 1:
            time.sleep(args.pause)
    report = {"label": args.label, "clip": args.clip, "runs": runs,
              "response_ms": stats([r.get("response_ms") for r in runs]),
              "tts_ms": stats([r.get("tts_ms") for r in runs]),
              "brain_ms": stats([r.get("brain_ms") for r in runs]),
              "stt_ms": stats([r.get("stt_ms") for r in runs])}
    out = Path(args.out or f"logs/{args.label}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        r = report["response_ms"]
        print(f"{args.label}: response median {r.get('median')} ms "
              f"(range {r.get('min')}-{r.get('max')}, n={r.get('n')}) -> {out}")
        for run in runs:
            print("  ", run.get("response_ms"), "|", (run.get("transcript") or "")[:50],
                  "|", (run.get("reply") or "")[:60])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
