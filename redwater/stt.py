"""Speech to text, behind one interface.

`injected` is for tests and for the replay harness: the transcript is supplied
with the audio, so a measurement of the *rest* of the pipeline is not polluted by
a model we cannot install everywhere. `local` is faster-whisper, which runs on a
laptop and on the Pi 5 with no key. `deepgram` and `sarvam` are the cloud upgrade.

Nothing here invents a transcript: if a backend is unavailable, `transcribe`
raises, and the session reports that instead of pretending to have heard you.
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.request
import wave


def pcm_to_wav(pcm: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


class Stt:
    name = "base"

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        raise NotImplementedError

    @classmethod
    def build(cls, kind: str, model: str = "tiny.en") -> Stt:
        if kind == "injected":
            return InjectedStt()
        if kind == "local":
            return LocalWhisper(model)
        if kind == "deepgram":
            return DeepgramStt()
        if kind == "sarvam":
            return SarvamStt()
        raise ValueError(f"unknown stt backend {kind!r}")


class InjectedStt(Stt):
    """Transcript comes from the caller. Used by tests and the replay harness."""
    name = "injected"

    def __init__(self):
        self.next_text = ""

    def feed(self, text: str) -> None:
        self.next_text = text

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        text, self.next_text = self.next_text, ""
        return text


MISSING_LOCAL = (
    "local speech recognition needs the optional extra: "
    'pip install -e ".[stt]"  (faster-whisper + numpy). '
    "Nothing else in Red Water needs it; use REDWATER_STT=deepgram or sarvam, "
    "or type in the page instead."
)


def local_available() -> tuple[bool, str]:
    """Is the local recogniser usable in this environment, and if not, why not."""
    try:
        import faster_whisper  # noqa: F401
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}. {MISSING_LOCAL}"
    try:
        import numpy  # noqa: F401
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}. {MISSING_LOCAL}"
    return True, "ready"


class LocalWhisper(Stt):
    name = "local"

    def __init__(self, model: str = "tiny.en"):
        self.model_name = model
        self._model = None

    def _load(self):
        if self._model is None:
            ok, why = local_available()
            if not ok:
                raise RuntimeError(why)
            from faster_whisper import WhisperModel

            self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
        return self._model

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        import numpy as np

        self._load()
        audio = np.frombuffer(pcm, dtype=np.int16).astype("float32") / 32768.0
        segments, _ = self._load().transcribe(audio, language="en", vad_filter=True,
                                              beam_size=1)
        return " ".join(s.text.strip() for s in segments).strip()


# Some providers sit behind a CDN that refuses Python's default user agent outright.
UA = "redwater/0.1 (+https://github.com/ByteTrooper/red-water-trial)"


class _HttpStt(Stt):
    url = ""
    key_env = ""

    def _post(self, wav: bytes, headers: dict, field: str = "file") -> dict:
        boundary = "----redwater"
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
            f"filename=\"u.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode(), wav, b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])
        headers = dict(headers)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        req = urllib.request.Request(self.url, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())

    def _key(self) -> str:
        key = os.environ.get(self.key_env, "")
        if not key:
            raise RuntimeError(f"{self.key_env} is not set; cannot use {self.name} STT")
        return key


class DeepgramStt(_HttpStt):
    name = "deepgram"
    url = "https://api.deepgram.com/v1/listen?model=nova-3&smart_format=true&language=en"
    key_env = "DEEPGRAM_API_KEY"

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        # Deepgram reads the audio from the body; sent as a multipart file it answers
        # 400 "corrupt or unsupported data", which looks like a bad recording.
        req = urllib.request.Request(
            self.url, data=pcm_to_wav(pcm, sample_rate), method="POST",
            headers={"Authorization": f"Token {self._key()}",
                     "Content-Type": "audio/wav", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        try:
            return data["results"]["channels"][0]["alternatives"][0]["transcript"].strip()
        except (KeyError, IndexError) as exc:
            raise RuntimeError(f"unexpected Deepgram response: {exc}") from exc


class SarvamStt(_HttpStt):
    name = "sarvam"
    url = "https://api.sarvam.ai/speech-to-text"
    key_env = "SARVAM_API_KEY"

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        data = self._post(pcm_to_wav(pcm, sample_rate),
                          {"api-subscription-key": self._key()})
        return (data.get("transcript") or "").strip()


def decode_frames(frames_b64: list[str]) -> bytes:
    return b"".join(base64.b64decode(f) for f in frames_b64)
