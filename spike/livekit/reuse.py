"""LiveKit plugin adapters that wrap what Red Water already has.

This is the whole point of the spike: the recogniser and the voice are not rewritten,
they are wrapped. The framework sees a `stt.STT` and a `tts.TTS`; behind them are
`redwater.stt.LocalWhisper` and `redwater.tts.SarvamStreamTts`, unchanged.
"""
from __future__ import annotations

import asyncio
import io
import time

import numpy as np
import soundfile as sf
import shortuuid
from livekit import rtc
from livekit.agents import stt, tts, utils
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions


class RedWaterSTT(stt.STT):
    """`redwater.stt` behind LiveKit's batch STT interface.

    Batch, not streaming: exactly what the hand-rolled loop does, so the comparison
    measures the framework and not a different recogniser.
    """

    def __init__(self, kind: str = "local", model: str = "tiny.en") -> None:
        super().__init__(
            capabilities=stt.STTCapabilities(streaming=False, interim_results=False)
        )
        from redwater.stt import Stt

        self._impl = Stt.build(kind, model)
        self._kind = kind
        self.last_ms: float | None = None

    @property
    def model(self) -> str:
        return f"redwater-{self._kind}"

    @property
    def provider(self) -> str:
        return "redwater"

    async def _recognize_impl(
        self,
        buffer: utils.AudioBuffer,
        *,
        language: str | None = None,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        pcm = bytes(buffer.data)
        t0 = time.perf_counter()
        text = await asyncio.to_thread(self._impl.transcribe, pcm, buffer.sample_rate)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            request_id=shortuuid.uuid(),
            alternatives=[stt.SpeechData(language="en", text=text or "")],
        )


class RedWaterTTS(tts.TTS):
    """`redwater.tts` behind LiveKit's chunked TTS interface.

    Sarvam's streaming endpoint hands back MP3 as it is made. Each block is decoded
    and pushed the moment it arrives, so first-audio timing is comparable with the
    hand-rolled loop's streaming path.
    """

    SAMPLE_RATE = 22050

    def __init__(self, kind: str = "sarvam_stream", block: int = 1024) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=self.SAMPLE_RATE,
            num_channels=1,
        )
        from redwater.tts import Tts

        self._impl = Tts.build(kind)
        self._kind = kind
        self._block = block
        self.first_chunk_ms: float | None = None

    @property
    def model(self) -> str:
        return f"redwater-{self._kind}"

    @property
    def provider(self) -> str:
        return "redwater"

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return _RedWaterChunkedStream(tts=self, input_text=text, conn_options=conn_options)


class _RedWaterChunkedStream(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        impl = self._tts._impl  # type: ignore[attr-defined]
        block = self._tts._block  # type: ignore[attr-defined]
        output_emitter.initialize(
            request_id=shortuuid.uuid(),
            sample_rate=self._tts.sample_rate,
            num_channels=self._tts.num_channels,
            mime_type="audio/pcm",
        )
        streamer = getattr(impl, "synthesize_stream", None)
        if streamer is None:
            # REST backend: one clip, still pushed as one block
            blob, _mime = await asyncio.to_thread(impl.synthesize, self._input_text)
            output_emitter.push(_decode(blob))
            output_emitter.end_input()
            return

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def worker() -> None:
            try:
                for chunk, _mime in streamer(self._input_text, block):
                    loop.call_soon_threadsafe(queue.put_nowait, chunk)
            except Exception as exc:  # noqa: BLE001 - surfaced to the caller below
                loop.call_soon_threadsafe(queue.put_nowait, exc)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        import threading

        threading.Thread(target=worker, daemon=True, name="sarvam-stream").start()
        buf = b""
        pushed = 0
        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            buf += item
            pcm = _decode(buf)
            if len(pcm) > pushed:
                if self._tts.first_chunk_ms is None:  # type: ignore[attr-defined]
                    self._tts.first_chunk_ms = time.perf_counter()  # type: ignore[attr-defined]
                output_emitter.push(pcm[pushed:])
                pushed = len(pcm)
        tail = _decode(buf)
        if len(tail) > pushed:
            output_emitter.push(tail[pushed:])
        output_emitter.end_input()


def _decode(mp3: bytes) -> bytes:
    """MP3 bytes (possibly a partial clip) to 16-bit mono PCM at the TTS sample rate."""
    try:
        data, rate = sf.read(io.BytesIO(mp3), dtype="int16", always_2d=False)
    except Exception:  # noqa: BLE001 - a truncated tail is expected while streaming
        return b""
    if rate != RedWaterTTS.SAMPLE_RATE:
        # libsndfile reports the file's own rate; resample by asking again is not
        # possible, so refuse rather than play at the wrong speed
        return b""
    if data.ndim > 1:
        data = data.mean(axis=1).astype(np.int16)
    return data.tobytes()
