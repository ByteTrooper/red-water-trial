"""Red Water on LiveKit Agents: the same job, the framework as the transport.

What the framework now owns: the room, the audio in and out, voice activity, turn
detection, interruption (barge-in), and the stage metrics. What it does not own: the
recogniser, the voice, the brain's graph, the memory, and the wake gate - all reused
from the loop that is already in this repo.

    LIVEKIT_URL=ws://127.0.0.1:7880 LIVEKIT_API_KEY=devkey LIVEKIT_API_SECRET=secret \
    python -m spike.livekit.agent dev
"""
from __future__ import annotations

import asyncio
import os
import time

from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RoomInputOptions,
    StopResponse,
    WorkerOptions,
    cli,
)
from livekit.plugins import silero
from livekit.plugins.langchain import LLMAdapter

from spike.livekit import env, graph as graph_mod, memory as memory_mod, trace
from spike.livekit.reuse import RedWaterSTT, RedWaterTTS
from spike.livekit.tools import make_tools


class Assistant(Agent):
    """The wake gate is the only behaviour added on top of a plain Agent.

    In the hand-rolled loop this is `redwater.wake.WakeGate` called from the session
    state machine. Here the same gate runs in the framework's turn hook and refuses
    the turn, which is what StopResponse means: say nothing, stay listening.
    """

    def __init__(self, wake, tracer, memory, session_id: str, mock):
        super().__init__(instructions=graph_mod.SYSTEM)
        self.wake = wake
        self.tracer = tracer
        self.memory = memory
        self.session_id = session_id
        self.mock = mock

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        text = (new_message.text_content or "").strip()
        woke, why = self.wake.check(text)
        self.tracer.event("wake", text=text, woke=woke, why=why, t_epoch=time.time() * 1000)
        if not woke:
            raise StopResponse()
        instruction = self.wake.strip_wake(text) or text
        if instruction != text:
            try:
                new_message.content = instruction
            except Exception:  # noqa: BLE001 - the model can live with the wake phrase
                pass
        if self.memory is not None:
            await self.memory.add(self.session_id, "user", text)


def _log_metrics(tracer: trace.Tracer):
    def on_metrics(ev) -> None:
        m = ev.metrics
        row = {"kind": type(m).__name__}
        for field in ("ttft", "ttfb", "duration", "end_of_utterance_delay",
                      "transcription_delay", "total_duration", "cancelled",
                      "audio_duration", "tokens_per_second"):
            value = getattr(m, field, None)
            if isinstance(value, (int, float)):
                row[field] = round(float(value), 4)
        tracer.event("metric", t_epoch=time.time() * 1000, **row)

    return on_metrics


async def entrypoint(ctx: JobContext) -> None:
    env.load()
    await ctx.connect()
    session_id = os.environ.get("SPIKE_SESSION_ID") or ctx.room.name
    run_id = os.environ.get("SPIKE_RUN_ID", "dev")

    tracer = trace.Tracer(run_id=run_id, session_id=session_id)
    mem = memory_mod.build(os.environ.get("SPIKE_MEMORY", "pgvector"))
    mock = __import__("redwater.tools", fromlist=["MockTools"]).MockTools()
    tools = make_tools(mock, on_call=lambda a: tracer.event("tool.proposed", **a.as_dict()))
    llm = graph_mod.build_llm()

    def on_first_token(_at, total_ms):
        tracer.event("llm.total", ms=round(total_ms, 2))

    g = graph_mod.build(llm, mem, tools, tracer, session_id, on_first_token=on_first_token)
    handler = tracer.langchain_handler()
    adapter = LLMAdapter(g, config={"callbacks": [handler]} if handler else None)

    from redwater.wake import WakeGate

    wake = WakeGate(tuple(p for p in (os.environ.get("SPIKE_WAKE", "red water"), "redwater") if p))
    vad = silero.VAD.load()
    from livekit.agents import stt as stt_mod

    session = AgentSession(
        stt=stt_mod.StreamAdapter(stt=RedWaterSTT(os.environ.get("REDWATER_STT", "local"),
                                                 os.environ.get("REDWATER_STT_MODEL", "tiny.en")),
                                  vad=vad),
        vad=vad,
        llm=adapter,
        tts=RedWaterTTS(os.environ.get("REDWATER_TTS", "sarvam_stream")),
        allow_interruptions=True,
        min_interruption_duration=float(os.environ.get("SPIKE_MIN_INTERRUPTION", "0.5")),
        min_endpointing_delay=float(os.environ.get("SPIKE_MIN_ENDPOINTING", "0.5")),
        max_endpointing_delay=float(os.environ.get("SPIKE_MAX_ENDPOINTING", "6.0")),
        preemptive_generation=False,
        # LiveKit's own end-of-turn and interruption models run on LiveKit Cloud; with a
        # local server there is no account for them, and the comparison should not depend
        # on cloud inference the hand-rolled loop has no equivalent of.
        turn_detection="vad",
        ivr_detection=False,
        false_interruption_timeout=None,
    )
    session.on("metrics_collected", _log_metrics(tracer))

    def on_item(ev) -> None:
        item = ev.item
        if getattr(item, "role", "") == "assistant":
            text = item.text_content or ""
            tracer.event("reply.text", t_epoch=time.time() * 1000, text=text[:400])
            if mem is not None and text:
                asyncio.create_task(mem.add(session_id, "assistant", text))

    session.on("conversation_item_added", on_item)

    def on_transcript(ev) -> None:
        tracer.event("stt.final", t_epoch=time.time() * 1000,
                     text=getattr(ev, "transcript", "") or "")

    session.on("user_input_transcribed", on_transcript)

    tracer.start_turn("session.start", {"stack": "livekit", "session": session_id})
    await session.start(
        agent=Assistant(wake, tracer, mem, session_id, mock),
        room=ctx.room,
        room_input_options=RoomInputOptions(close_on_disconnect=False),
    )
    tracer.event("session.ready", t_epoch=time.time() * 1000)
    tracer.flush()
    # tell the device the session is listening: a job runs in a fresh process and the
    # room input attaches some seconds after the agent joins
    try:
        await ctx.room.local_participant.publish_data(b"spike-ready", reliable=True,
                                                      topic="spike")
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    # the CLI reads LIVEKIT_URL/KEY/SECRET before the entrypoint runs, so the env has to
    # be loaded first
    env.load()
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))


if __name__ == "__main__":
    main()
