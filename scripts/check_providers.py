"""One tiny call per configured provider: does this key, and this model id, still answer?

Model ids retire without warning. That is not hypothetical here: on 2026-12-12 the Groq
model this code named returned 404, Sarvam had retired its LLM and TTS models, its
successor rejected the old speaker name, and ElevenLabs refused the default voice on a
free key. None of that shows up in `make check`, because the suite must run with no keys.

So this is a separate command, and it never runs in CI:

    make providers          # or: python scripts/check_providers.py

It reads the same env vars the server reads, calls each provider once with the smallest
request that proves the model answers, and prints pass, fail or skipped per provider.
Nothing is printed that could be a key. Exit code is non-zero if a configured provider
fails, so it can gate a demo run.
"""
from __future__ import annotations

import json
import os
import struct
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from redwater.brain import LlmBrain  # noqa: E402
from redwater.config import _load_dotenv  # noqa: E402
from redwater.stt import DeepgramStt, SarvamStt  # noqa: E402
from redwater.tts import (  # noqa: E402
    UA,  # noqa: E402
    ElevenLabsTts,
    SarvamTts,
)

PASS, FAIL, SKIP = "pass", "fail", "skip"
TIMEOUT = 25


def _call(url: str, headers: dict, data: bytes | None = None, method: str = "POST"):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.status, resp.read()


def _silence_wav(path: Path, seconds: float = 0.4) -> Path:
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0) * int(16000 * seconds))
    return path


def _multipart(wav: bytes, field: str = "file") -> tuple[bytes, str]:
    boundary = "----redwaterprobe"
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
        f"filename=\"probe.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode(), wav,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    return body, f"multipart/form-data; boundary={boundary}"


def check_llm(provider: str) -> tuple[str, str, str]:
    """(status, label, detail) for one hosted LLM provider."""
    url, default_model, key_name = LlmBrain.ENDPOINTS[provider]
    key = os.environ.get(key_name, "")
    model = os.environ.get("REDWATER_LLM_MODEL", default_model)
    label = f"{provider} llm ({model})"
    if not key:
        return SKIP, label, f"{key_name} not set"
    body = json.dumps({"model": model, "max_tokens": 1, "temperature": 0,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    try:
        status, _ = _call(url, {"Authorization": f"Bearer {key}",
                                "Content-Type": "application/json", "User-Agent": UA}, body)
        return (PASS if status == 200 else FAIL), label, f"HTTP {status}"
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:160].decode(errors="replace")
        return FAIL, label, f"HTTP {exc.code}: {detail}"
    except Exception as exc:  # network, DNS, timeout
        return FAIL, label, f"{type(exc).__name__}: {exc}"


def check_stt(kind: str, wav: Path) -> tuple[str, str, str]:
    label = f"{kind} stt"
    key_env = "DEEPGRAM_API_KEY" if kind == "deepgram" else "SARVAM_API_KEY"
    if not os.environ.get(key_env):
        return SKIP, label, f"{key_env} not set"
    stt = DeepgramStt() if kind == "deepgram" else SarvamStt()
    try:
        stt.transcribe(wav.read_bytes()[44:])          # the pcm inside the wav
        return PASS, label, "transcribed (silence, so an empty transcript is correct)"
    except Exception as exc:
        return FAIL, label, f"{type(exc).__name__}: {str(exc)[:160]}"


def check_tts(kind: str) -> tuple[str, str, str]:
    voice = SarvamTts() if kind == "sarvam" else ElevenLabsTts()
    key_env = "SARVAM_API_KEY" if kind == "sarvam" else "ELEVENLABS_API_KEY"
    model = getattr(voice, "model", None) or "eleven_turbo_v2_5"
    label = f"{kind} tts ({model}, voice {getattr(voice, 'speaker', None) or voice.voice[:8]})"
    if not os.environ.get(key_env):
        return SKIP, label, f"{key_env} not set"
    try:
        audio = voice.synthesize("ok")
        if not audio or not audio[0]:
            return FAIL, label, "no audio returned"
        return PASS, label, f"{len(audio[0])} bytes of {audio[1]}"
    except Exception as exc:
        detail = str(exc)[:160]
        if isinstance(exc, urllib.error.HTTPError):
            detail = f"HTTP {exc.code}: {exc.read()[:160].decode(errors='replace')}"
        return FAIL, label, detail


def main() -> int:
    _load_dotenv()
    import tempfile

    rows: list[tuple[str, str, str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        wav = _silence_wav(Path(tmp) / "probe.wav")
        rows.append(check_llm("groq"))
        rows.append(check_llm("sarvam"))
        rows.append(check_stt("deepgram", wav))
        rows.append(check_stt("sarvam", wav))
        rows.append(check_tts("sarvam"))
        rows.append(check_tts("elevenlabs"))

    width = max(len(r[1]) for r in rows) + 2
    print("Provider preflight: one small call each, with the ids this code uses.\n")
    for status, label, detail in rows:
        mark = {PASS: "ok  ", FAIL: "FAIL", SKIP: "skip"}[status]
        print(f"  [{mark}] {label:<{width}} {detail}")

    failed = [r for r in rows if r[0] == FAIL]
    skipped = [r for r in rows if r[0] == SKIP]
    print()
    if failed:
        print(f"  {len(failed)} provider(s) failed. The server falls back to the rules brain "
              "or the browser voice, so the demo still runs, but say so rather than pretending.")
        return 1
    if len(skipped) == len(rows):
        print("  No provider was configured, so nothing was tested. Set a key and run it again; "
              "the product still runs on the local path.")
        return 0
    print(f"  Every configured provider answered ({len(skipped)} skipped for want of a key).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
