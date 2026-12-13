"""Text to speech, behind one interface.

`browser` is the default: the client's own speechSynthesis speaks, so the audio
path, the speaker buffer and the stop time are all real and local, with no key and
no per-character cost. The cloud backends return audio the server streams down;
they exist because a nicer voice matters in a demo, and because the trial asks
which tools you used and what they cost.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import unicodedata
import urllib.request
import wave
from pathlib import Path

# CDNs in front of these APIs refuse Python's default user agent.
UA = "redwater/0.1 (+https://github.com/ByteTrooper/red-water-trial)"


# What a model writes is not what a voice should read out. Curly quotes, arrows, em
# dashes and emoji are typography, and every engine mangles them differently, so they
# are normalised here, at the TTS boundary, whatever the model returned.
SPEAKABLE = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2032": "'", "\u2033": '"',
    "`": "'", "\u00b4": "'",
    "\u2192": " to ", "\u21d2": " to ", "\u2190": " from ", "\u21d0": " from ",
    "\u2194": " and ", "\u21d4": " and ", "\u2261": " equals ", "\u2248": " about ",
    "\u2014": ", ", "\u2013": ", ", "\u2012": ", ", "\u2212": "-",
    "\u2026": "...", "\u2022": " ", "\u00b7": " ", "\u00a0": " ", "\u2028": " ",
    "\u00d7": " by ", "\u00f7": " divided by ", "\u2265": " at least ",
    "\u2264": " at most ", "\u00b1": " plus or minus ", "\u2260": " not equal to ",
    "&": " and ", "\u2192\u2192": " to ",
}


def speakable(text: str) -> str:
    """Text a voice can read: straight quotes, no arrows or symbols, no em dashes."""
    s = text or ""
    for bad, good in SPEAKABLE.items():
        s = s.replace(bad, good)
    # anything else that is a symbol rather than a letter, digit or punctuation the voice
    # can use: drop it instead of letting the engine spell it out
    kept = []
    for ch in s:
        if unicodedata.category(ch) in ("So", "Sk", "Cf", "Cc") and ch not in "\n\t":
            kept.append(" ")
        else:
            kept.append(ch)
    s = "".join(kept)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"([,.;:!?])\1+", r"\1", s)
    return s.strip()


class Tts:
    name = "base"

    def synthesize(self, text: str) -> tuple[bytes, str] | None:
        """Return (audio_bytes, mime) or None when the client speaks it itself."""
        raise NotImplementedError

    KINDS = ("browser", "piper", "espeak", "sarvam", "sarvam_stream", "elevenlabs")

    @classmethod
    def build(cls, kind: str) -> Tts:
        if kind == "browser":
            return BrowserTts()
        if kind == "piper":
            return PiperTts()
        if kind == "espeak":
            from redwater.local_voice import espeak
            return espeak()
        if kind == "sarvam":
            return SarvamTts()
        if kind == "sarvam_stream":
            return SarvamStreamTts()
        if kind == "elevenlabs":
            return ElevenLabsTts()
        known = ", ".join(cls.KINDS)
        raise ValueError(f"unknown tts backend {kind!r}; known voices: {known}")


class BrowserTts(Tts):
    name = "browser"

    def synthesize(self, text: str):
        return None


class PiperTts(Tts):
    """Offline neural voice for a headless device: no browser, no network."""
    name = "piper"

    def __init__(self, model: str | None = None):
        from piper import PiperVoice  # imported here so other backends need no piper

        path = model or os.environ.get("REDWATER_PIPER_MODEL", "models/en_US-lessac-low.onnx")
        self.voice = PiperVoice.load(path)  # loaded once; reloading costs ~0.3s a reply

    def synthesize(self, text: str):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            self.voice.synthesize_wav(text, w)
        return buf.getvalue(), "audio/wav"
def _voice_list(model: str) -> list[str]:
    """The speakers a model accepts, from the list the API itself returned."""
    # the model id has a colon in it, which does not belong in a filename
    path = Path(__file__).with_name("voices") / f"{model.replace(':', '-')}.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text())["speakers"]
    except (json.JSONDecodeError, KeyError):
        return []


class SarvamTts(Tts):
    name = "sarvam"
    url = "https://api.sarvam.ai/text-to-speech"

    def __init__(self, speaker: str | None = None, language: str = "en-IN"):
        # bulbul:v3 does not accept the old speaker names; both are overridable
        self.speaker = speaker or os.environ.get("SARVAM_TTS_SPEAKER", "priya")
        self.language = language
        self.model = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")
        self._check_speaker()

    def _check_speaker(self) -> None:
        """Refuse a speaker the chosen model does not have, instead of failing at the
        first reply and quietly dropping the page back to the browser's own voice."""
        voices = _voice_list(self.model)
        if voices and self.speaker not in voices:
            english = [v for v in voices if v.endswith("_en_conversational")] or voices[:6]
            raise ValueError(
                f"{self.model} does not have a speaker called {self.speaker!r}. "
                f"English options include: {', '.join(sorted(english)[:6])}. "
                f"Set SARVAM_TTS_SPEAKER to one of them, or use the default model.")

    def synthesize(self, text: str):
        key = os.environ.get("SARVAM_API_KEY", "")
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set; cannot use Sarvam TTS")
        body = json.dumps({"text": text[:480], "target_language_code": self.language,
                           "speaker": self.speaker, "model": self.model}).encode()
        req = urllib.request.Request(self.url, data=body,
                                     headers={"api-subscription-key": key,
                                              "Content-Type": "application/json",
                                              "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        audio = base64.b64decode(data["audios"][0])
        return audio, "audio/wav"


class SarvamStreamTts(SarvamTts):
    """Sarvam's streaming endpoint: audio starts arriving while the clip is still being made.

    The REST endpoint answers only once the whole clip exists, so the page waits for all of
    it. This one hands back the first chunk in about half the time, and the server forwards
    each chunk as it lands. Same request fields, different endpoint and a chunked response.
    """
    name = "sarvam_stream"
    url = "https://api.sarvam.ai/text-to-speech/stream"
    streaming = True

    def _open(self, text: str):
        key = os.environ.get("SARVAM_API_KEY", "")
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set; cannot use Sarvam TTS")
        body = json.dumps({"text": text[:480], "target_language_code": self.language,
                           "speaker": self.speaker, "model": self.model}).encode()
        req = urllib.request.Request(self.url, data=body,
                                     headers={"api-subscription-key": key,
                                              "Content-Type": "application/json",
                                              "User-Agent": UA})
        return urllib.request.urlopen(req, timeout=30)

    def synthesize_stream(self, text: str, chunk_size: int = 8192):
        """Yield (bytes, mime) as the audio arrives."""
        with self._open(text) as resp:
            mime = (resp.headers.get("Content-Type") or "audio/mpeg").split(";")[0]
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                yield chunk, mime

    def synthesize(self, text: str):
        blob = b"".join(chunk for chunk, _ in self.synthesize_stream(text))
        return (blob, "audio/mpeg") if blob else None


class ElevenLabsTts(Tts):
    name = "elevenlabs"
    url = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_22050_32"

    def __init__(self, voice: str | None = None):
        # a premade voice: the library voices are refused on a free key
        self.voice = voice or os.environ.get("ELEVENLABS_VOICE", "EXAVITQu4vr4xnSDxMaL")

    def synthesize(self, text: str):
        key = os.environ.get("ELEVENLABS_API_KEY", "")
        if not key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set; cannot use ElevenLabs TTS")
        body = json.dumps({"text": text, "model_id": "eleven_turbo_v2_5"}).encode()
        req = urllib.request.Request(self.url.format(voice=self.voice), data=body,
                                     headers={"xi-api-key": key,
                                              "Content-Type": "application/json",
                                              "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read(), "audio/mpeg"
