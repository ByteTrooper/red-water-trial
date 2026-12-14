"""Headless harness: replay real audio through the real session, and measure.

This is what makes the numbers repeatable without a microphone. It drives the same
`Session` the device runs, in real time, from WAV files:

    python -m redwater.replay --user evals/audio/ask_decisions.wav --mode before

What it measures honestly:
  * brain_ms      - user speech end -> reply decided (the part the server owns)
  * detect_ms     - cut-in -> detector fires, in frames and milliseconds
  * resumes       - cut-in, then the conversation carries on (correct or not)
  * reconnect     - a dropped socket, then the utterance survives

What it does NOT measure, and evidence.md says so: stop time at the speaker and
response time to the first audible sound. Those need a speaker and a microphone,
so they are measured in the browser client (`redwater/web/app.js`) on a device.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import time
import wave
from pathlib import Path

from redwater.brain import build as build_brain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


def read_wav(path: str | Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{path}: need mono 16-bit PCM")
        return w.readframes(w.getnframes()), w.getframerate()


def frames(pcm: bytes, rate: int, frame_ms: int = 20):
    step = int(rate * frame_ms / 1000) * 2
    for i in range(0, len(pcm), step):
        yield pcm[i : i + step]


def rms(pcm: bytes) -> float:
    n = len(pcm) // 2
    if n == 0:
        return 0.0
    s = struct.unpack("<" + "h" * n, pcm[: n * 2])
    return math.sqrt(sum(x * x for x in s) / n) / 32768.0


def speech_burst(rate: int, ms: int, amplitude: float = 0.25) -> bytes:
    """A voiced-sounding burst for the cut-in tests (not speech, just level)."""
    n = int(rate * ms / 1000)
    out = bytearray()
    for i in range(n):
        t = i / rate
        env = min(1.0, i / (rate * 0.02), (n - i) / (rate * 0.02))
        v = amplitude * env * (math.sin(2 * math.pi * 180 * t) + 0.4 * math.sin(2 * math.pi * 620 * t))
        out += struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767))
    return bytes(out)


class Replay:
    def __init__(self, cfg: Config, mode: str = "after", scenario: str = "replay",
                 rate: int = 16000):
        self.cfg = cfg
        self.mode = mode
        self.rate = rate
        self.metrics = Metrics(cfg.log_path, cfg.db_path)
        self.session = Session(cfg, brain=build_brain("rules"), metrics=self.metrics,
                               mode=mode, source="harness", scenario=scenario)
        self.now = 0.0

    def tick(self, ms: float) -> list[dict]:
        self.now += ms
        return []

    # ---- scenarios -----------------------------------------------------
    def wake_and_ask(self, user_pcm: bytes, text: str) -> dict:
        """One turn: room utterance -> wake gate -> reply decided."""
        out = []
        for chunk in frames(user_pcm, self.rate):
            self.now += 20
            out += self.session.on_frame(chunk, playing=False, t_ms=self.now)
        out += self.session.on_speech_end(self.now)
        t0 = time.perf_counter()
        out += self.session.on_transcript(text, t_ms=self.now)
        brain_ms = round((time.perf_counter() - t0) * 1000, 2)
        spoke = [e for e in out if e.get("type") == "speak"]
        return {"woke": any(e.get("type") == "wake" for e in out),
                "spoke": bool(spoke), "reply": spoke[0]["text"] if spoke else "",
                "brain_ms": brain_ms, "events": out}

    def interruption(self, tries: int, reply_text: str = "x") -> dict:
        """Cut in while the device is talking; count how many carry on correctly."""
        handled = 0
        detect_frames: list[int] = []
        silence = b"\x00\x00" * int(self.rate * 0.02)
        for i in range(tries):
            # the device was quiet, then starts talking again: reset the detector the
            # same way a real session does, with quiet frames while not playing
            for _ in range(8):
                self.now += 20
                self.session.on_frame(silence, playing=False, t_ms=self.now)
            self.session.state = "speaking"
            self.session.pending.remaining = ["Second sentence of the reply."]
            burst = speech_burst(self.rate, 300)
            n = 0
            fired = None
            for chunk in frames(burst, self.rate):
                n += 1
                self.now += 20
                evs = self.session.on_frame(chunk, playing=True, t_ms=self.now)
                if any(e.get("type") == "stop" for e in evs):
                    fired = n
                    break
            if fired is None:
                continue
            detect_frames.append(fired)
            # the user's follow-up, which must be answered as a continuation
            evs = self.session.on_transcript("go on then", t_ms=self.now)
            resumed = any(e.get("type") in ("resumed", "speak") for e in evs)
            if resumed:
                handled += 1
        self.session.finalise(interruptions=(handled, tries))
        return {"handled": handled, "tries": tries,
                "detect_frames": detect_frames,
                "detect_ms": [round(f * 20, 1) for f in detect_frames],
                "median_detect_ms": (sorted(detect_frames)[len(detect_frames) // 2] * 20
                                     if detect_frames else None)}

    def reconnect(self, tries: int) -> dict:
        restored = 0
        for _ in range(tries):
            self.session.state = "speaking"
            self.session.pending.reply_text = "A reply that was in flight."
            self.session.pending.remaining = ["and the rest of it."]
            self.session.on_drop(t_ms=self.now)
            evs = self.session.on_resume(t_ms=self.now + 1200)
            if any(e.get("type") == "resumed" and e.get("restored") for e in evs):
                restored += 1
        self.session.finalise(reconnects=(restored, tries))
        return {"restored": restored, "tries": tries}

    def room_noise(self, tries: int = 5) -> dict:
        """Two questions at once: does a noisy room stop it, and does a voice still reach it."""
        false_stops = 0
        detected = 0
        silence = b"\x00\x00" * int(self.rate * 0.02)
        for _ in range(tries):
            for _ in range(8):
                self.now += 20
                self.session.on_frame(silence, playing=False, t_ms=self.now)
            room = make_room(self.rate, 1500, 0.06)
            chunks = list(frames(room, self.rate))
            for chunk in chunks[:25]:          # 500 ms of room before the device speaks
                self.now += 20
                self.session.on_frame(chunk, playing=False, t_ms=self.now)
            for chunk in chunks[25:]:          # same room, device now talking
                self.now += 20
                if any(e.get("type") == "stop" for e in
                       self.session.on_frame(chunk, playing=True, t_ms=self.now)):
                    false_stops += 1
                    break
            for _ in range(8):
                self.now += 20
                self.session.on_frame(silence, playing=False, t_ms=self.now)
            mixed = make_room(self.rate, 800, 0.06)
            voice = speech_burst(self.rate, 400, amplitude=0.25)
            chunks = list(frames(mixed + voice, self.rate))
            for chunk in chunks[:25]:
                self.now += 20
                self.session.on_frame(chunk, playing=False, t_ms=self.now)
            for chunk in chunks[25:]:
                self.now += 20
                if any(e.get("type") == "stop" for e in
                       self.session.on_frame(chunk, playing=True, t_ms=self.now)):
                    detected += 1
                    break
        return {"false_stops": false_stops, "voice_detected": detected, "tries": tries}

    def idle(self, texts: list[str]) -> dict:
        """Ambient meeting talk must not wake the device."""
        wakes = 0
        for t in texts:
            evs = self.session.on_transcript(t, t_ms=self.now)
            wakes += sum(1 for e in evs if e.get("type") == "wake")
            self.now += 500
        self.session._idle_utterances += len(texts)
        self.session._false_wakes += wakes
        return {"false_wakes": wakes, "utterances": len(texts)}


def make_room(rate: int, ms: int, amplitude: float, seed: int = 7) -> bytes:
    """Steady room noise: the thing that makes a naive detector stop at the wrong time."""
    import random

    rnd = random.Random(seed)
    n = int(rate * ms / 1000)
    out = bytearray()
    for _ in range(n):
        out += struct.pack("<h", int(rnd.uniform(-amplitude, amplitude) * 32767))
    return bytes(out)


IDLE_TALK = [
    "so the deploy went out at six and the dashboard looked fine",
    "I think we should water the plants before we leave",
    "can you pass me the red marker",
    "the water cooler is broken again",
    "let's take that offline and come back to it",
    "the speaker on my laptop is broken",
    # the name in somebody else's sentence. Each of these woke the device on
    # 15 Dec: the gate matched "red water" and treated the rest as an instruction,
    # so the idle lines above only looked clean because none of them said the name.
    "Red Water's notes need work",
    "Red Water pricing page needs work",
    "Red Water is a project name",
    "I said, Red Water.",
    "Red Water needs a better microphone",
    "Red Water demo went fine in the review",
    "we should rename Red Water before the pitch",
    "Red Water's wake word is too loose",
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="redwater.replay", description=__doc__)
    ap.add_argument("--user", help="WAV of the user speaking (mono 16-bit)")
    ap.add_argument("--text", default="red water, what did we decide",
                    help="reference transcript for the user audio")
    ap.add_argument("--mode", default="after", choices=["before", "after"])
    ap.add_argument("--tries", type=int, default=20)
    ap.add_argument("--scenario", default="replay")
    ap.add_argument("--log", default=None, help="metrics file (default: from config)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    cfg = Config.load()
    if args.log:
        cfg.log_path = args.log
    rp = Replay(cfg, mode=args.mode, scenario=args.scenario)
    report: dict = {"mode": args.mode, "scenario": args.scenario}

    if args.user:
        pcm, rate = read_wav(args.user)
        rp.rate = rate
        turn = rp.wake_and_ask(pcm, args.text)
        report["turn"] = {k: v for k, v in turn.items() if k != "events"}
    report["room_noise"] = rp.room_noise(5)
    report["idle"] = rp.idle(IDLE_TALK)
    report["interruptions"] = rp.interruption(args.tries)
    report["reconnects"] = rp.reconnect(10)
    report["metrics_summary"] = rp.metrics.summary()

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"mode={args.mode} scenario={args.scenario}")
        if "turn" in report:
            print(f"  woke={report['turn']['woke']} spoke={report['turn']['spoke']} "
                  f"brain_ms={report['turn']['brain_ms']}")
        print(f"  idle talk: {report['idle']['false_wakes']} false wakes in "
              f"{report['idle']['utterances']} utterances")
        i = report["interruptions"]
        print(f"  interruptions: {i['handled']}/{i['tries']} carried on, "
              f"median detect {i['median_detect_ms']} ms")
        rn = report["room_noise"]
        print(f"  room noise: {rn['false_stops']}/{rn['tries']} false stops, "
              f"{rn['voice_detected']}/{rn['tries']} voices still detected")
        r = report["reconnects"]
        print(f"  reconnects: {r['restored']}/{r['tries']} restored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
