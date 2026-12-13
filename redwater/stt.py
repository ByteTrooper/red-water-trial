"""Speech to text, behind one interface.

`injected` is for tests and for the replay harness: the transcript is supplied
with the audio, so a measurement of the *rest* of the pipeline is not polluted by
a model we cannot install everywhere. `local` is faster-whisper, which runs on a
laptop and on the Pi 5 with no key. `sherpa` (streaming), `vosk` and `whispercpp` are ARM-friendly local options
(models in models/, see results/stt.md). `deepgram` and `sarvam` are the cloud upgrade.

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

    def preload(self) -> None:
        """Pay any model-load cost now, not on the first turn."""

    @classmethod
    def build(cls, kind: str, model: str = "tiny.en") -> Stt:
        if kind == "injected":
            return InjectedStt()
        if kind == "local":
            return LocalWhisper(model)
        if kind == "sherpa":
            return SherpaStt()
        if kind == "vosk":
            return VoskStt()
        if kind == "whispercpp":
            return WhisperCppStt()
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

    def preload(self) -> None:
        self._load()

    def transcribe(self, pcm: bytes, sample_rate: int = 16000, *, beam_size: int = 1,
                   interrupted: bool = False) -> str:
        import numpy as np

        audio = np.frombuffer(pcm, dtype=np.int16).astype("float32") / 32768.0
        short_cut_in = interrupted and len(audio) <= 2 * sample_rate
        segments, _ = self._load().transcribe(audio, language="en", vad_filter=True,
                                              beam_size=beam_size, without_timestamps=short_cut_in)
        return " ".join(s.text.strip() for s in segments).strip()


def _model_dir(env: str, default: str) -> str:
    # models are downloaded by hand into the git-ignored models/ folder
    return os.environ.get(env, os.path.join("models", default))


def _f32(pcm: bytes):
    import numpy as np

    return np.frombuffer(pcm, dtype=np.int16).astype("float32") / 32768.0


class SherpaStt(Stt):
    """Streaming zipformer (sherpa-onnx). `feed` decodes while the user still talks,
    so only the tail is left to do at end of speech."""
    name = "sherpa"

    def __init__(self, d: str | None = None):
        import glob

        import sherpa_onnx

        d = d or _model_dir("REDWATER_SHERPA_DIR", "sherpa-onnx-streaming-zipformer-en-20M-2023-02-17")
        def one(part: str, q: str) -> str:  # model releases differ only in file suffix
            return glob.glob(f"{d}/{part}-*{q}.onnx")[0] if q else \
                [f for f in glob.glob(f"{d}/{part}-*.onnx") if "int8" not in f][0]

        self._r = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=f"{d}/tokens.txt", encoder=one("encoder", ".int8"),
            decoder=one("decoder", ""), joiner=one("joiner", ".int8"),
            num_threads=2, decoding_method="greedy_search")
        self._s = self._r.create_stream()

    def feed(self, pcm: bytes, sample_rate: int = 16000) -> None:
        self._s.accept_waveform(sample_rate, _f32(pcm))
        while self._r.is_ready(self._s):
            self._r.decode_stream(self._s)

    def finish(self) -> str:
        self._s.accept_waveform(16000, [0.0] * 8000)  # flush the right context
        self._s.input_finished()
        while self._r.is_ready(self._s):
            self._r.decode_stream(self._s)
        text = self._r.get_result(self._s)
        self._s = self._r.create_stream()
        return (text if isinstance(text, str) else text.text).strip()

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        self.feed(pcm, sample_rate)
        return self.finish()


class VoskStt(Stt):
    name = "vosk"

    def __init__(self, d: str | None = None):
        import vosk

        vosk.SetLogLevel(-1)
        self._m = vosk.Model(d or _model_dir("REDWATER_VOSK_DIR", "vosk-model-small-en-us-0.15"))

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        import vosk

        r = vosk.KaldiRecognizer(self._m, sample_rate)
        r.AcceptWaveform(pcm)
        return json.loads(r.FinalResult()).get("text", "").strip()


class WhisperCppStt(Stt):
    name = "whispercpp"

    def __init__(self, path: str | None = None):
        from pywhispercpp.model import Model

        self._m = Model(path or _model_dir("REDWATER_WHISPERCPP_MODEL", "ggml-tiny.en.bin"),
                        n_threads=4, print_progress=False, print_realtime=False)

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        return " ".join(s.text.strip() for s in self._m.transcribe(_f32(pcm))).strip()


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
                     "Content-Type": "audio/wav",
                     "User-Agent": "redwater/0.1 (+https://github.com/ByteTrooper/red-water-trial)"})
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
