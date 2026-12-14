"""The two headline rows, from a loopback client against the real server.

`evidence.md` still calls response time and stop time "not measured yet". Both need a
speaker and a microphone, and only the page can time them exactly: it knows when the
first sound was actually scheduled and when the speaker actually went quiet. This
script is the next best thing, and it runs unattended: it boots the same server the
device runs, sends the same frames the page sends, and drives it with real recorded
speech, so the recogniser, the endpointer, the cut-in detector and the reply are the
real ones. The only synthetic part is the microphone.

    python scripts/measure_device.py --runs 10 --json

What each number means, and what it leaves out:

  response   last frame of the question sent -> first audio the client can play.
             With `REDWATER_TTS=browser` (the default) the server sends no audio at
             all, so the number stops at the reply being ready and the browser's own
             synthesis is outside it; the script says which of the two it measured.
             Browser playback start is outside both.
  stop       first frame of the interruption -> the client stops playing, which it
             reports the moment the server says stop. The server's own stop_ms row
             (cut-in -> acknowledgement) is printed beside it. The speaker's buffer
             drain is outside it, because there is no speaker.

Nothing here is written into the repo: the log goes to a temporary folder unless
--log names one.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import platform
import shutil
import socket
import statistics
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import websockets  # noqa: E402

QUESTION = REPO / "evals" / "audio" / "eval-set" / "synth-02-wake-phrase.wav"
CUT_IN = REPO / "evals" / "audio" / "eval-set" / "real-normal-clean.wav"
FRAME_MS = 32                      # the page's frame size
ASK = "Red Water, summarise the meeting"


def read_wav(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{path}: need mono 16-bit PCM")
        return w.readframes(w.getnframes()), w.getframerate()


def frames(pcm: bytes, rate: int, frame_ms: int = FRAME_MS) -> list[bytes]:
    step = int(rate * frame_ms / 1000) * 2
    return [pcm[i:i + step] for i in range(0, len(pcm), step) if len(pcm[i:i + step]) >= step]


def boot(port: int, log_path: str):
    import uvicorn

    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config.load()
    cfg.log_path = log_path
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server, cfg
        time.sleep(0.1)
    raise RuntimeError("server did not start")


def server_voice() -> str | None:
    """A local voice, if this machine has one: without it there is no audio to time."""
    want = os.environ.get("REDWATER_TTS", "browser")
    if want != "browser":
        return want
    if shutil.which("piper"):
        return "piper"
    if shutil.which("espeak-ng") or shutil.which("espeak"):
        return "espeak"
    return None


async def run(port: int, runs: int, question: Path, cut_in: Path) -> dict:
    q_pcm, q_rate = read_wav(question)
    c_pcm, c_rate = read_wav(cut_in)
    q_frames, c_frames = frames(q_pcm, q_rate), frames(c_pcm, c_rate)
    responses: list[float] = []
    stops: list[float] = []
    server_stops: list[float] = []
    missed_wakes = 0
    audio_seen = False

    async def recv_until(ws, kinds: tuple[str, ...], limit: float = 20.0) -> list[dict]:
        out = []
        deadline = time.perf_counter() + limit
        while time.perf_counter() < deadline:
            try:
                ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=1.0))
            except asyncio.TimeoutError:
                continue
            out.append(ev)
            if ev.get("type") in kinds:
                return out
        return out

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=None) as ws:
        await ws.send(json.dumps({"type": "hello", "mode": "after"}))
        await recv_until(ws, ("ready",))
        started = time.perf_counter()

        for _ in range(runs):
            # --- response: the question, in real time, then the person stops talking
            for frame in q_frames:
                await ws.send(json.dumps({"type": "audio", "playing": False,
                                          "pcm": base64.b64encode(frame).decode(),
                                          "t": round((time.perf_counter() - started) * 1000, 1)}))
                await asyncio.sleep(FRAME_MS / 1000)
            t_end = time.perf_counter()
            await ws.send(json.dumps({"type": "speech_end",
                                      "t": round((t_end - started) * 1000, 1)}))
            events = await recv_until(ws, ("speak", "no_speech", "ignored", "error"))
            speak = next((e for e in events if e.get("type") == "speak"), None)
            if speak is None:
                missed_wakes += 1
                await ws.send(json.dumps({"type": "speech_done"}))
                continue
            responses.append(round((time.perf_counter() - t_end) * 1000, 1))
            audio_seen = audio_seen or bool(speak.get("audio"))
            await ws.send(json.dumps({"type": "first_audio",
                                      "t": round((time.perf_counter() - started) * 1000, 1)}))
            await recv_until(ws, ("response_measured",), limit=2.0)

            # --- stop: interrupt it while it is talking
            await ws.send(json.dumps({"type": "text", "text": ASK}))
            await recv_until(ws, ("speak",))
            t_cut = None
            for frame in c_frames:
                if t_cut is None:
                    t_cut = time.perf_counter()
                await ws.send(json.dumps({"type": "audio", "playing": True,
                                          "pcm": base64.b64encode(frame).decode(),
                                          "t": round((time.perf_counter() - started) * 1000, 1)}))
                await asyncio.sleep(FRAME_MS / 1000)
                try:
                    ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=0.001))
                except asyncio.TimeoutError:
                    continue
                if ev.get("type") == "stop":
                    stops.append(round((time.perf_counter() - t_cut) * 1000, 1))
                    break
            if stops and len(stops) > len(server_stops):
                await ws.send(json.dumps({"type": "stop_ack",
                                          "t": round((time.perf_counter() - started) * 1000, 1)}))
                done = await recv_until(ws, ("stopped",), limit=3.0)
                got = next((e for e in done if e.get("type") == "stopped"), None)
                if got is not None and "stop_ms" in got:
                    server_stops.append(got["stop_ms"])
            await ws.send(json.dumps({"type": "speech_done"}))
            await recv_until(ws, ("speech_done",), limit=1.0)

    def median(values: list[float]) -> float | None:
        return round(statistics.median(values), 1) if values else None

    return {"response_ms": median(responses), "response_runs": len(responses),
            "response_all": responses, "stop_ms": median(stops), "stop_runs": len(stops),
            "stop_all": stops, "server_stop_ms": median(server_stops),
            "server_stop_all": server_stops, "wakes_missed": missed_wakes,
            "audio_from_server": audio_seen}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="measure_device", description=__doc__)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--port", type=int, default=8811)
    ap.add_argument("--log", default=None, help="metrics file (default: a temp folder)")
    ap.add_argument("--question", default=str(QUESTION))
    ap.add_argument("--cut-in", default=str(CUT_IN))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    voice = server_voice()
    if voice and os.environ.get("REDWATER_TTS") in (None, "browser"):
        os.environ["REDWATER_TTS"] = voice
    log = Path(args.log) if args.log else Path(tempfile.mkdtemp(prefix="redwater-device-")) \
        / "metrics.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    server, cfg = boot(args.port, str(log))
    try:
        got = asyncio.run(run(args.port, args.runs, Path(args.question), Path(args.cut_in)))
    finally:
        server.should_exit = True

    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    report = {
        "means": {
            "response": ("end of the question -> first audio the client can play; with the"
                         " browser voice the server sends no audio, so it is the reply being"
                         " ready and the browser's synthesis is outside it"),
            "stop": ("voice onset of the cut-in -> the client stops playing, which it reports"
                     " at once; the speaker's buffer drain is outside it"),
            "not_measured": "browser playback start, the room, and a real microphone",
        },
        "machine": {"hostname": socket.gethostname(), "os": platform.platform(),
                    "python": platform.python_version(), "cpu_count": os.cpu_count()},
        "audio": {"question": str(args.question), "cut_in": str(args.cut_in),
                  "source": "loopback WAV files, no microphone, no speaker"},
        "config": {"stt": cfg.stt, "stt_model": cfg.stt_model, "tts": cfg.tts,
                   "endpoint": cfg.endpoint, "voice_on_server": voice},
        "measured": got,
        "metric_rows": {"response_ms": [r.get("response_ms") for r in rows
                                        if "response_ms" in r],
                        "stop_ms": [r.get("stop_ms") for r in rows if "stop_ms" in r]},
        "log": str(log),
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        m = got
        print(f"host {report['machine']['hostname']} ({report['machine']['os']})")
        print(f"stt={cfg.stt}/{cfg.stt_model} tts={cfg.tts} voice_on_server={voice}")
        print(f"response  {m['response_ms']} ms median over {m['response_runs']} turns"
              f"{'' if m['audio_from_server'] else ' (reply ready; the voice is the browser, so no audio here)'}")
        print(f"stop      {m['server_stop_ms']} ms median over {m['stop_runs']} cut-ins"
              f" (voice onset -> playback stopped; the client saw {m['stop_ms']} ms from the"
              f" first frame of the cut-in clip, which includes the clip's own lead-in)")
        if m["wakes_missed"]:
            print(f"missed wakes: {m['wakes_missed']}")
        print(f"log {log}")
    return 0 if got["response_runs"] and got["stop_runs"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
