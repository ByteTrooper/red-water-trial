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
import urllib.request
import wave


class Tts:
    name = "base"

    def synthesize(self, text: str) -> tuple[bytes, str] | None:
        """Return (audio_bytes, mime) or None when the client speaks it itself."""
        raise NotImplementedError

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
        if kind == "elevenlabs":
            return ElevenLabsTts()
        raise ValueError(f"unknown tts backend {kind!r}")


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


class SarvamTts(Tts):
    name = "sarvam"
    url = "https://api.sarvam.ai/text-to-speech"

    def __init__(self, speaker: str = "anushka", language: str = "en-IN"):
        self.speaker, self.language = speaker, language

    def synthesize(self, text: str):
        key = os.environ.get("SARVAM_API_KEY", "")
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set; cannot use Sarvam TTS")
        body = json.dumps({"text": text[:480], "target_language_code": self.language,
                           "speaker": self.speaker, "model": "bulbul:v2"}).encode()
        req = urllib.request.Request(self.url, data=body,
                                     headers={"api-subscription-key": key,
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        audio = base64.b64decode(data["audios"][0])
        return audio, "audio/wav"


class ElevenLabsTts(Tts):
    name = "elevenlabs"
    url = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_22050_32"

    def __init__(self, voice: str = "21m00Tcm4TlvDq8ikWAM"):
        self.voice = voice

    def synthesize(self, text: str):
        key = os.environ.get("ELEVENLABS_API_KEY", "")
        if not key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set; cannot use ElevenLabs TTS")
        body = json.dumps({"text": text, "model_id": "eleven_turbo_v2_5"}).encode()
        req = urllib.request.Request(self.url.format(voice=self.voice), data=body,
                                     headers={"xi-api-key": key,
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read(), "audio/mpeg"
