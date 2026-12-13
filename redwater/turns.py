"""One bounded audio buffer and at most one candidate transcript per socket."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

PCM_SECOND = 16_000 * 2
MAX_BYTES = 62 * PCM_SECOND
PRE_ROLL = PCM_SECOND * 3 // 4


@dataclass
class Decode:
    text: str
    started: float
    elapsed_ms: float


class AudioTurn:
    def __init__(self, transcribe, endpoint=None):
        self.transcribe = transcribe
        self.endpoint = endpoint
        self.pcm = bytearray()
        self.candidate: asyncio.Task | None = None
        self.clip = False
        self.playing = False
        self.interrupted = False

    def _forget(self):
        job, self.candidate = self.candidate, None
        if job is None:
            return
        if job.done() and not job.cancelled():
            job.exception()
        else:
            job.cancel()

    def reset(self):
        self._forget()
        self.pcm.clear()
        self.clip = self.playing = self.interrupted = False
        if self.endpoint:
            self.endpoint.reset()

    async def _decode(self, pcm: bytes) -> Decode:
        start = time.perf_counter()
        text = await self.transcribe(pcm)
        return Decode(text, start, (time.perf_counter() - start) * 1000)

    def feed(self, pcm: bytes, *, playing=False, interrupted=False, clip=False) -> bool:
        if self.pcm and clip != self.clip:
            self.reset()
        self.clip = clip
        if playing and not self.playing:
            self.reset()
        resume = self.playing and not playing and self.interrupted
        if self.playing and not playing and not self.interrupted:
            self.reset()
        self.playing = playing
        self.interrupted |= interrupted
        self.pcm.extend(pcm)
        ep = self.endpoint
        if playing:
            # Retain the onset of a cut-in, never the full reply as the next utterance.
            del self.pcm[:-PRE_ROLL]
            return False
        if len(self.pcm) > MAX_BYTES:
            self.reset()
            raise ValueError("Turn too long. Please send a shorter recording.")
        if clip or ep is None:
            return False
        # A short command can finish before the stop acknowledgement reaches us.
        events = ep.feed(bytes(self.pcm) if resume else pcm, interrupted=self.interrupted)
        if not ep.paused or "pause" in events:
            self._forget()
        if not ep.speaking:
            del self.pcm[:-PRE_ROLL]
        # A buffered packet can contain both the pause and the start of the next word.
        if ep.paused and "pause" in events:
            self.candidate = asyncio.create_task(self._decode(bytes(self.pcm)))
        if ep.paused and "end" in events:
            return True
        if self.candidate and self.candidate.done() and ep.deadline_ms is None:
            # If inference failed, report it once through the normal finalisation path.
            if self.candidate.exception():
                return True
            result = self.candidate.result()
            return ep.judge(result.text) == "end" or ep.quiet_ms >= ep.deadline_ms
        return False

    async def finish(self) -> Decode:
        try:
            if self.playing and not self.interrupted:
                return Decode("", time.perf_counter(), 0.0)
            if self.candidate is not None:
                return await self.candidate
            return await self._decode(bytes(self.pcm))
        finally:
            self.reset()
