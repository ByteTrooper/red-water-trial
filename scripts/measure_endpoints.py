"""Compare pause decisions on matched unfinished and finished requests, offline."""
from __future__ import annotations

import argparse
import io
import time
from pathlib import Path

import numpy as np

from redwater.endpoint import CHUNK, RATE, Endpointer, looks_complete
from redwater.local_voice import espeak
from redwater.stt import LocalWhisper
from scripts.check_speech import load
from scripts.measure_echo_paths import percentile

PAIRS = [
    ("Red Water", "what did we decide"),
    ("Remind me to", "call Sam"),
    ("The next milestone is", "a working prototype"),
    ("Please send the minutes to", "David"),
    ("Follow up with", "the product team"),
    ("Who will own the", "budget review"),
    ("We agreed on", "a Monday launch"),
    ("Do we have a date for", "the next release"),
    ("We need to ship this but", "approval is missing"),
    ("The reason is that", "we need more time"),
    ("Set the timer for two", "minutes"),
    ("Ana will review it by", "Thursday"),
    ("I wanted to ask about", "the launch date"),
    ("We can either wait or", "move ahead"),
    ("Add a reminder at", "four tomorrow"),
    ("Red Water please tell me", "what changed"),
    ("If we push the launch", "who needs to know"),
    ("Please book a meeting", "with the design team"),
    ("We talked about Friday", "and the budget"),
    ("The main risk", "is losing a day"),
]


class AcousticJudge:
    """Optional research-only CPU classifier. The preview never loads this file."""

    def __init__(self, path):
        import onnxruntime as ort
        from faster_whisper.feature_extractor import FeatureExtractor

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
        self.features = FeatureExtractor(chunk_length=8)

    def __call__(self, pcm):
        signal = np.frombuffer(pcm, "<i2")[-8 * RATE:].astype("float32") / 32768
        signal = np.pad(signal, (8 * RATE - len(signal), 0))
        signal = (signal - signal.mean()) / np.sqrt(signal.var() + 1e-7)
        features = self.features(signal, padding=0)[None, :, :]
        probability = self.session.run(None, {"input_features": features})[0].item()
        return probability > .5


def first_pause(ep, data):
    ep.reset()
    framed = np.pad(data, (CHUNK * 8, CHUNK * 52))
    pcm = np.clip(np.rint(framed * 32768), -32768, 32767).astype("<i2").tobytes()
    for i in range(0, len(pcm), CHUNK * 2):
        end = i + CHUNK * 2
        if "pause" in ep.feed(pcm[i:end]):
            return pcm[:end]
    return None


def measure(path=None):
    ep = Endpointer(wake_phrase="red water", punctuated=True)
    stt, voice = LocalWhisper(), espeak()
    acoustic = AcousticJudge(path) if path else None
    samples = []
    for prefix, suffix in PAIRS:
        for complete, text in ((False, prefix + "..."), (True, f"{prefix} {suffix}.")):
            audio, _ = voice.synthesize(text)
            samples.append((complete, first_pause(ep, load(io.BytesIO(audio)))))
    results, scoring = [], []
    for label, pcm in samples:
        if pcm is None:
            continue
        if not results and acoustic:
            acoustic(pcm)
        text = stt.transcribe(pcm)
        rules = looks_complete(text, ep.wake_phrase, ep.punctuated)
        options = {"rules": rules}
        if acoustic:
            start = time.perf_counter()
            decision = acoustic(pcm)
            scoring.append(1000 * (time.perf_counter() - start))
            options.update(acoustic=decision, both=rules and decision)
        results.append((label, options))
    if not results:
        raise RuntimeError("No voice detector pauses")
    print(f"Pauses scored {len(results)}/{len(samples)}")
    for name in results[0][1]:
        incomplete = [votes[name] for label, votes in results if not label]
        complete = [votes[name] for label, votes in results if label]
        print(f"{name} premature={sum(incomplete)}/{len(incomplete)} "
              f"accepted_complete={sum(complete)}/{len(complete)}")
    if scoring:
        print(f"Acoustic judge median={percentile(scoring, .5)} ms p95={percentile(scoring, .95)} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classifier", type=Path, help="Optional local Smart Turn v3.2 CPU ONNX file")
    args = parser.parse_args()
    measure(args.classifier)
