"""Pace bundled utterances at 32 ms per packet and time final text at the server."""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import time

import numpy as np

from redwater.endpoint import CHUNK, CHUNK_MS, Endpointer
from redwater.stt import LocalWhisper
from redwater.turns import AudioTurn
from scripts.measure_eval_set import SET_DIR, edit_distance, read_wav, tokens


def frames(filename):
    pcm, rate, _ = read_wav(SET_DIR / filename)
    assert rate == 16000
    audio = np.frombuffer(pcm, "<i2").astype(float) / 32768
    padded = np.pad(audio, (0, -len(audio) % CHUNK)).reshape(-1, CHUNK)
    rms = np.sqrt(np.mean(padded ** 2, axis=1))
    # Use one independent, fixed proxy for speech end across both settings.
    last = int(np.flatnonzero(rms > .01)[-1]) + 1
    blocks = [pcm[i:i + 2 * CHUNK].ljust(2 * CHUNK, b"\0") for i in range(0, len(pcm), 2 * CHUNK)]
    return blocks + [bytes(CHUNK * 2)] * 55, last


async def one(stt, endpoint, item):
    blocks, last = frames(item["file"])
    work = 0

    async def transcribe(data):
        nonlocal work
        work += 1
        return await asyncio.to_thread(stt.transcribe, data)

    turn = AudioTurn(transcribe, endpoint)
    start = time.perf_counter()
    overrun = 0
    for index, block in enumerate(blocks, start=1):
        target = start + index * CHUNK_MS / 1000
        await asyncio.sleep(max(0, target - time.perf_counter()))
        overrun += time.perf_counter() - target >= CHUNK_MS / 1000
        if turn.feed(block):
            break
    quiet = endpoint.quiet_ms
    fallback = not endpoint.paused
    final = await turn.finish()
    elapsed = (time.perf_counter() - start) * 1000 - last * CHUNK_MS
    reference = tokens(item["reference"], True)
    return dict(ready_ms=round(elapsed), cut=index < last, fallback=fallback, attempts=work,
                quiet_ms=round(quiet), edits=edit_distance(reference, tokens(final.text, True)),
                words=len(reference), overruns=overrun)


def report(rows):
    for pause, results in rows.items():
        valid = sorted(r["ready_ms"] for r in results if not r["cut"] and not r["fallback"])
        stats = {key: sum(r[key] for r in results) for key in
                 ("cut", "fallback", "attempts", "overruns", "edits", "words")}
        if valid:
            stats.update(p50_ms=valid[math.ceil(.5 * len(valid)) - 1],
                         p95_ms=valid[math.ceil(.95 * len(valid)) - 1])
        print(f"pause={pause} n={len(results)}", json.dumps(stats), flush=True)


async def run(args):
    import threading

    clips = [item for item in json.loads((SET_DIR / "manifest.json").read_text())["clips"]
             if item["file"].startswith(args.prefix)][args.offset:args.offset+args.count]
    if not clips:
        raise ValueError("No clips in selection")
    # Match the server's single speech worker, including abandoned drafts.
    engine = LocalWhisper()
    lock = threading.Lock()

    class Serial:
        def transcribe(self, data):
            with lock:
                return engine.transcribe(data)

    stt = Serial()
    stt.transcribe(read_wav(SET_DIR / clips[0]["file"])[0])
    endpoint = Endpointer(wake_phrase="red water", punctuated=True)
    rows = {pause: [] for pause in args.pauses}
    for i, item in enumerate(clips, args.offset):
        for pause in (args.pauses if i % 2 == 0 else reversed(args.pauses)):
            endpoint.short_ms = pause
            endpoint.reset()
            result = await one(stt, endpoint, item)
            rows[pause].append(result)
            print(item["file"], pause, json.dumps(result), flush=True)
    report(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pauses", nargs="+", type=int, default=[320, 224])
    parser.add_argument("--prefix", default="synth-")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--count", type=int, default=24)
    args = parser.parse_args()
    if not all(32 <= n <= 896 and n % 32 == 0 for n in args.pauses):
        parser.error("Specify whole 32 ms frame intervals up to 896 ms")
    asyncio.run(run(args))
