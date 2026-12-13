"""Server-side end-of-utterance detection: Silero VAD plus a hangover that adapts to the words.

The browser's fixed 800 ms of quiet is slow after a finished command and too short after
"remind me to ...". Here a short pause triggers a speculative transcript; if it reads as
complete the turn ends then, if it dangles the turn waits for a longer pause.
"""
from __future__ import annotations

import os
import re

import numpy as np

CHUNK = 512      # samples per VAD step at 16 kHz (32 ms)
CONTEXT = 64     # samples of previous audio the model expects in front of each chunk
RATE = 16000
CHUNK_MS = CHUNK * 1000 / RATE

# a sentence cannot end on these; the speaker is mid-thought
DANGLING = {"a", "an", "and", "the", "to", "for", "of", "on", "in", "at", "with", "about", "that",
            "but", "or", "so", "then", "my", "our", "your", "is", "are", "was", "by", "from",
            "um", "uh", "hmm", "like", "because", "if", "when",
            "too", "two", "end", "four"}  # Whisper hears a trailing "to"/"and"/"for" as these
HESITATION = re.compile(
    r"(?:^| )(?:let me (?:think|see|check)|give me (?:a |one )?(?:second|moment|minute)|"
    r"just a (?:second|moment)|hang on|i mean|i was going to say|what i meant was)$")


def _norm(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower()).split()


def looks_complete(text: str, wake_phrase: str = "", punctuated: bool = False) -> bool:
    """False when the transcript is empty, only the wake phrase, or ends on a dangling word.

    With a punctuating recogniser (Whisper, Deepgram) a missing full stop also means unfinished.
    """
    words = _norm(text)
    if not words or (punctuated and text.rstrip()[-1:] not in ".?!"):
        return False
    if text.rstrip().endswith(("...", "…")) or HESITATION.search(" ".join(words)):
        return False
    wake = _norm(wake_phrase)
    if wake and (words[-len(wake):] == wake or words[-1] == "".join(wake)):
        return False
    if words[-1] in {"two", "four"} and len(words) > 1 and words[-2] in {"at", "by", "until", "before"}:
        return True
    return words[-1] not in DANGLING


class SileroStream:
    """Stateful Silero VAD over the model bundled with faster-whisper (no extra download)."""

    def __init__(self, path: str | None = None):
        import onnxruntime as ort

        if path is None:
            import faster_whisper

            path = os.path.join(os.path.dirname(faster_whisper.__file__), "assets", "silero_vad_v6.onnx")
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = 1
        self._s = ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), np.float32)
        self._c = np.zeros((1, 1, 128), np.float32)
        self._ctx = np.zeros(CONTEXT, np.float32)

    def prob(self, chunk: np.ndarray) -> float:
        x = np.concatenate([self._ctx, chunk]).astype(np.float32)[None, :]
        p, self._h, self._c = self._s.run(None, {"input": x, "h": self._h, "c": self._c})
        self._ctx = chunk[-CONTEXT:]
        return float(p.reshape(-1)[0])


class Endpointer:
    """Feed PCM16 frames; get "start", "pause" (speculate now) or "end" events.

    After a "pause" the caller transcribes and calls judge(text); the turn then ends at once
    (complete) or after the long hangover (dangling). Speech resuming cancels the pause.
    """

    def __init__(self, vad=None, *, on=0.5, off=0.35, min_speech_ms=200, short_ms=256,
                 long_ms=900, cap_ms=1400, wake_phrase="", punctuated=False):
        self.vad = vad or SileroStream()
        self.on, self.off = on, off
        self.min_speech_ms, self.short_ms, self.long_ms, self.cap_ms = min_speech_ms, short_ms, long_ms, cap_ms
        self.wake_phrase, self.punctuated = wake_phrase, punctuated
        self._buf = np.zeros(0, np.float32)
        self.reset()

    def reset(self) -> None:
        self.vad.reset()
        self._buf = np.zeros(0, np.float32)
        self.speaking = False
        self.speech_ms = 0.0
        self.quiet_ms = 0.0
        self.deadline_ms: float | None = None   # quiet needed to end; set by judge()
        self.paused = False                # pause event sent, waiting for judge()
        self.started = False

    def feed(self, pcm: bytes, *, interrupted: bool = False) -> list[str]:
        events: list[str] = []
        self._buf = np.concatenate([self._buf, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768])
        while len(self._buf) >= CHUNK:
            chunk, self._buf = self._buf[:CHUNK], self._buf[CHUNK:]
            events += self._step(self.vad.prob(chunk), interrupted)
        return events

    def _step(self, p: float, interrupted: bool = False) -> list[str]:
        ev: list[str] = []
        voiced = p >= (self.off if self.speaking else self.on)
        if voiced:
            if self.paused:
                self.paused = False
                self.deadline_ms = None
            self.quiet_ms = 0.0
            self.speech_ms += CHUNK_MS
            # A confirmed cut-in already passed the independent level gate.
            minimum = min(self.min_speech_ms, 3 * CHUNK_MS) if interrupted else self.min_speech_ms
            if not self.speaking and self.speech_ms >= minimum:
                self.speaking = True
                if not self.started:
                    self.started = True
                    ev.append("start")
        elif self.speaking:
            self.quiet_ms += CHUNK_MS
            if not self.paused and self.quiet_ms >= self.short_ms:
                self.paused = True
                ev.append("pause")
            elif self.paused and self.quiet_ms >= (self.deadline_ms or self.cap_ms):
                ev.append("end")
        else:
            self.speech_ms = 0.0   # a blip that never reached min_speech_ms
        return ev

    def judge(self, text: str) -> str:
        """Call with the speculative transcript after a "pause"; returns "end" or "wait"."""
        if looks_complete(text, self.wake_phrase, self.punctuated):
            self.deadline_ms = self.short_ms
            return "end"
        self.deadline_ms = min(self.long_ms, self.cap_ms)
        return "wait"
