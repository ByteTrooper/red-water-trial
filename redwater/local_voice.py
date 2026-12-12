"""Offline speech for a preview host with the optional eSpeak NG library."""
from __future__ import annotations

import ctypes as c
import threading
from functools import lru_cache

from redwater.stt import pcm_to_wav
from redwater.tts import Tts


class EspeakTts(Tts):
    name = "espeak"

    def __init__(self):
        self.engine = c.CDLL("libespeak-ng.so.1")
        self.rate = self.engine.espeak_Initialize(2, 0, None, 0)
        if self.rate <= 0 or self.engine.espeak_SetVoiceByName(b"en-us"):
            raise RuntimeError("Missing English speech data")
        self.engine.espeak_SetParameter(1, 155, 0)
        self.chunks = []
        self.lock = threading.Lock()
        callback = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
        self.collect = callback(self._collect)
        self.engine.espeak_SetSynthCallback(self.collect)

    def _collect(self, samples, count, events):
        if samples and count:
            self.chunks.append(c.string_at(samples, count * 2))
        return 0

    def synthesize(self, text: str):
        data = text.replace("\x00", "").encode("utf-8")
        # The native callback belongs to the process. Keep concurrent replies separate.
        with self.lock:
            try:
                if self.engine.espeak_Synth(data, c.c_size_t(len(data) + 1), 0, 1, 0, 1, None, None):
                    raise RuntimeError("Local voice failed")
                if not self.chunks:
                    raise RuntimeError("Empty speech")
                return pcm_to_wav(b"".join(self.chunks), self.rate), "audio/wav"
            finally:
                self.chunks.clear()


@lru_cache(maxsize=1)
def espeak():
    return EspeakTts()
