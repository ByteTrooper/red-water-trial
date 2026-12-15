"""The websocket server the browser client talks to.

Protocol (JSON both ways, one session per socket):

client -> server
  {"type":"hello","mode":"before"|"after","persona":"secretary"}
  {"type":"audio","pcm":"<b64 int16 mono>","playing":bool,"t":<ms>,"ref":"<b64 playback, optional>"}
  {"type":"speech_end","t":<ms>}          client VAD says the user stopped
  {"type":"first_audio","t":<ms>}         first reply sound actually played
  {"type":"stop_ack","t":<ms>}            speaker is quiet
  {"type":"button"} {"type":"persona","name":"pm"}
  {"type":"approve"|"reject"|"undo","id":"a1"}
  {"type":"drop"} {"type":"resume"}       harness only: force a reconnect
  {"type":"text","text":"..."}            typed input (keyless mode)

server -> client
  wake, ignored, thinking, dropped, speak, stop, stopped, resumed, persona,
  tool_proposal, tool_result, response_measured, error
  speak with "stream":true is followed by audio_chunk messages and one audio_end
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import math
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from redwater import providers
from redwater.brain import ENGINES, HostedBrain, OllamaBrain
from redwater.brain import build as build_brain
from redwater.config import Config
from redwater.metrics import Metrics, Row
from redwater.session import Session
from redwater.stt import Stt, local_available
from redwater.summary import meeting_notes
from redwater.tts import Tts, speakable
from redwater.turns import AudioTurn

log = logging.getLogger("redwater.server")

def speech_form(ev: dict) -> dict:
    """Add the spoken form to a speak event.

    The transcript keeps exactly what the model wrote. The voice gets text a voice can
    read, so a curly quote, an arrow or an em dash never reaches TTS.
    """
    if ev.get("type") == "speak":
        ev["speech"] = speakable(ev.get("text", ""))
    return ev

WEB = Path(__file__).parent / "web"
REVIEW_EVENTS = frozenset({
    "hello", "brain", "audio", "speech_end", "button", "text", "first_audio", "speech_done",
    "stop", "stop_ack", "approve", "reject", "undo", "idle", "clear", "discard_audio", "recap",
    "provider",
})


def create_app(cfg: Config | None = None, *, review: bool = False) -> FastAPI:
    cfg = cfg or Config.load()
    if review and (cfg.stt != "local" or cfg.llm != "rules" or cfg.tts not in ("browser", "piper", "espeak")):
        raise ValueError("Review mode requires local speech, rules and a local voice.")
    app = FastAPI(title="Red Water")
    app.state.cfg = cfg
    app.state.metrics = Metrics(cfg.log_path, cfg.db_path)
    # one recogniser for every socket, so a preloaded model is shared
    app.state.stt = Stt.build(cfg.stt, cfg.stt_model)
    # A conversation outlives a socket. Sessions are kept by client id for a short
    # window, so a dropped connection resumes the utterance instead of starting over.
    app.state.sessions: dict[str | tuple, tuple[Session, float]] = {}
    # client id -> (session, socket that owns it): lets a returning client take over a
    # session whose old socket the server has not noticed dying (half-open TCP)
    app.state.live: dict[str | tuple, tuple[Session, WebSocket]] = {}
    # a live count of audio frames, so "is the microphone actually reaching me?" has an
    # answer that does not require reading the browser console
    app.state.frames = 0

    tts_note = ""
    if cfg.tts not in Tts.KINDS:
        # A typo here once produced a 2.5x "improvement" that was really the browser voice.
        # A missing package is a fallback; a name that does not exist is a mistake.
        app.state.tts_unknown = cfg.tts
        tts_note = (f"REDWATER_TTS={cfg.tts!r} is not a voice this build has "
                    f"({', '.join(Tts.KINDS)}). The browser voice is speaking instead.")
        log.error("redwater: %s", tts_note)  # lastResort prints this to stderr too
        default_tts = Tts.build("browser")
    else:
        try:
            default_tts = Tts.build(cfg.tts)
        except Exception as exc:  # piper missing or voice file absent: say so, speak in the browser
            tts_note = f"{cfg.tts} voice unavailable ({type(exc).__name__}). Trying a browser voice."
            default_tts = Tts.build("browser")
            print(f"redwater: {tts_note}")
    # Shared preloaded defaults; the selected adapters below belong to a socket.
    app.state.tts = default_tts

    # An abandoned worker can finish after cancellation. Protect stateful decoders there.
    stt_lock, tts_lock = threading.Lock(), threading.Lock()

    @app.get("/health")
    def health():
        ready, why = True, "ready"
        if cfg.stt == "local":
            ready, why = local_available()
        # ok follows readiness: a health check that says ok while speech-to-text is
        # missing tells whoever is watching the wrong story
        return {"ok": ready, "ready": ready, "stt": cfg.stt, "stt_ready": ready, "stt_note": why,
                "llm": cfg.llm, "tts": "browser" if tts_note else cfg.tts, "tts_note": tts_note,
                "sessions_held": len(app.state.sessions),
                "audio_frames": app.state.frames}

    @app.get("/providers")
    def provider_catalog():
        """Every implementation in the tree, with whether it works here and why not."""
        return JSONResponse(providers.describe(review))

    @app.get("/metrics/summary")
    def metrics_summary():
        return JSONResponse(app.state.metrics.summary())

    @app.get("/metrics/raw")
    def metrics_raw():
        return JSONResponse(app.state.metrics.rows())

    @app.get("/brain")
    def brain_status(check: int = 0):
        """Engine availability for the page. Never contains a key; only whether one is set."""
        if review:
            return {"active": "rules", "engines": {"rules": {"available": True}}}
        o = OllamaBrain()
        ollama = o.check() if check else {"available": None, "model_present": None,
                                          "note": "Not checked yet."}
        return {"active": cfg.llm if cfg.llm in ENGINES else "hosted" if cfg.llm != "rules" else "rules",
                "engines": {"rules": {"available": True},
                            "ollama": {**ollama, "model": o.model},
                            "hosted": HostedBrain().status()}}

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    app.mount("/static", StaticFiles(directory=str(WEB)), name="static")

    def _session_for(client_id: str | tuple) -> tuple[Session, bool]:
        """Reuse a session that dropped inside the buffer window, else make a new one."""
        now = time.monotonic()
        for key, (_, at) in list(app.state.sessions.items()):
            if now - at > cfg.session_buffer_s:
                app.state.sessions.pop(key, None)
        if client_id in app.state.live:
            session, _ = app.state.live.pop(client_id)
            session.on_drop()
            return session, True
        if client_id in app.state.sessions:
            session, _ = app.state.sessions.pop(client_id)
            return session, True
        return Session(cfg, brain=build_brain(cfg.llm), metrics=app.state.metrics,
                       mode="after", source="device", scenario="live"), False

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        client_id = ""
        cleared = False
        identity = sock.scope.get("reviewer")
        if review and not identity:
            await sock.close(code=1008)
            return
        session = None
        resumed = False
        # A missing recogniser must not stop the session: the page can still be typed
        # into, and refusing the handshake first made every message after it look broken.
        stt_note = ""
        if cfg.stt == "local":
            ready, why = await asyncio.to_thread(local_available)
            if not ready:
                stt_note = f"the microphone will not be understood: {why} Typing in the page still works."
        stt = app.state.stt
        tts = app.state.tts

        def decode(adapter, pcm):
            with stt_lock:
                return adapter.transcribe(pcm)

        async def transcribe(pcm):
            adapter = stt
            if not pcm and adapter.name != "injected":
                return ""
            return await asyncio.to_thread(decode, adapter, pcm)

        def synthesise(adapter, text):
            with tts_lock:
                return adapter.synthesize(text)

        clock0 = time.monotonic()
        ep = None
        if cfg.endpoint == "server" and not stt_note:
            try:
                from .endpoint import Endpointer

                ep = await asyncio.to_thread(Endpointer, wake_phrase=cfg.wake_phrase,
                                              punctuated=cfg.stt in ("local", "deepgram"))
            except (ImportError, OSError, RuntimeError):
                ep = None
        turn = AudioTurn(transcribe, ep)
        has_audio = False
        guard = None

        def now_ms(t_client: float | None = None) -> float:
            # trust the client's clock when it sends one: the client is where the
            # speaker and the microphone are, and both numbers are measured there
            value = float(t_client) if t_client is not None else (time.monotonic() - clock0) * 1000
            if not math.isfinite(value):
                raise ValueError("Invalid time")
            return value

        # A reply's audio outlives the message that started it: the page is still playing
        # when the next message arrives. So the chunks are forwarded in a task of their own
        # and this loop stays free to read the stop. `live_stream` is the one reply that can
        # still be cancelled, and `stream_tasks` keeps a reference to the forwarder so it is
        # not collected mid-reply.
        stream_lock = threading.Lock()
        live_stream: list[dict] = []
        stream_tasks: set[asyncio.Task] = set()
        replies_sent = [0]

        def begin_stream() -> dict:
            with stream_lock:
                replies_sent[0] += 1
                state = {"stop": threading.Event(), "turn": replies_sent[0]}
                live_stream[:] = [state]
            return state

        def stop_stream() -> bool:
            """Stop the reply being made now, if there is one. Returns whether there was."""
            with stream_lock:
                live = live_stream[:]
                live_stream.clear()
            for state in live:
                state["stop"].set()
            return bool(live)

        async def speak_streaming(ev: dict) -> float | None:
            """Forward each chunk as it arrives, so the page starts on the first one.

            Returns the time to the first chunk, which is the voice stage the page shows.
            The forwarding runs in a task so that a stop can reach a reply that is still
            being generated: awaiting the whole stream here is what made the page's Stop
            reply cosmetic, because the stop message sat unread until the audio was done.
            """
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue = asyncio.Queue()
            state = begin_stream()
            stop, turn_id = state["stop"], state["turn"]
            first: asyncio.Future = loop.create_future()
            t0 = time.perf_counter()

            def worker() -> None:
                try:
                    for chunk, mime in tts.synthesize_stream(ev.get("speech") or ev["text"]):
                        if stop.is_set():
                            break   # closing the generator closes the provider request
                        loop.call_soon_threadsafe(queue.put_nowait, (chunk, mime))
                except Exception as exc:  # noqa: BLE001 - reported to the page, not raised
                    loop.call_soon_threadsafe(queue.put_nowait, exc)
                finally:
                    loop.call_soon_threadsafe(queue.put_nowait, None)

            async def forward() -> None:
                sent_any = False
                try:
                    while not stop.is_set():
                        try:
                            item = await asyncio.wait_for(queue.get(), 0.1)
                        except asyncio.TimeoutError:
                            continue   # a stop has to be able to land between chunks
                        if item is None:
                            break
                        if isinstance(item, Exception):
                            ev["tts_error"] = f"{type(item).__name__}: {item}"
                            break
                        chunk, mime = item
                        if stop.is_set():
                            break
                        if not sent_any:
                            ev["audio"] = base64.b64encode(chunk).decode()
                            ev["mime"] = mime
                            ev["stream"] = True
                            ev["turn"] = turn_id
                            await sock.send_text(json.dumps(ev))
                            sent_any = True
                            if not first.done():
                                first.set_result((time.perf_counter() - t0) * 1000)
                        else:
                            await sock.send_text(json.dumps({
                                "type": "audio_chunk", "mime": mime, "turn": turn_id,
                                "audio": base64.b64encode(chunk).decode()}))
                    if sent_any:
                        # the turn is closed on the wire even when it was cut short, so the
                        # page never waits for audio that is not coming
                        await sock.send_text(json.dumps({"type": "audio_end", "turn": turn_id}))
                    elif not stop.is_set():
                        # nothing arrived: the page speaks it itself, as with no cloud voice
                        await sock.send_text(json.dumps(ev))
                except Exception:  # noqa: BLE001 - the socket went away mid-reply
                    log.debug("stream forward ended early", exc_info=True)
                finally:
                    with stream_lock:
                        if live_stream and live_stream[0] is state:
                            live_stream.clear()
                    if not first.done():
                        first.set_result(None)

            threading.Thread(target=worker, daemon=True, name="tts-stream").start()
            task = asyncio.create_task(forward())
            stream_tasks.add(task)
            task.add_done_callback(stream_tasks.discard)
            return await first

        async def emit(events: list[dict], speak: bool = True) -> float | None:
            """Send events; return how long the first reply took to synthesise."""
            tts_ms = None
            for ev in events:
                speech_form(ev)
                if ev.get("type") == "speak" and not speak:
                    # degraded turn: no cloud voice, the page speaks it itself
                    ev["tts_skipped"] = "free turn"
                    await sock.send_text(json.dumps(ev))
                    continue
                if ev.get("type") == "speak" and getattr(tts, "streaming", False):
                    tts_ms = await speak_streaming(ev)
                    continue
                if ev.get("type") == "speak":
                    audio = None
                    t0 = time.perf_counter()
                    try:
                        audio = await asyncio.to_thread(synthesise, tts, ev["speech"])
                    except Exception as exc:  # cloud TTS missing: fall back to the browser
                        ev["tts_error"] = type(exc).__name__
                    if tts_ms is None:
                        tts_ms = (time.perf_counter() - t0) * 1000
                    if audio:
                        blob, mime = audio
                        ev["audio"] = base64.b64encode(blob).decode()
                        ev["mime"] = mime
                await sock.send_text(json.dumps(ev))
            return tts_ms

        async def send_timing(events, brain_ms, tts_ms, t_start, stt_ms=None, endpoint_ms=None):
            """Software stages, turn end to reply ready. Playback start is measured by the page."""
            if tts_ms is None:
                return
            sp = next((e for e in events if e.get("type") == "speak"), {})
            await sock.send_text(json.dumps({
                "type": "turn_timing", "endpoint_ms": endpoint_ms,
                "stt_ms": None if stt_ms is None else round(stt_ms, 1),
                "brain_ms": round(brain_ms, 1), "tts_ms": round(tts_ms, 1),
                "total_ms": round((time.perf_counter() - t_start) * 1000, 1),
                "brain": sp.get("brain")}))

        async def finish_turn(t_client, t_speech_end):
            endpoint_ms = round(ep.quiet_ms, 1) if ep and not turn.clip else None
            await emit(session.on_speech_end(now_ms(t_speech_end)))
            try:
                result = await turn.finish()
                text, stt_ms, t_start = result.text, result.elapsed_ms, result.started
            except Exception as exc:
                await emit([{"type": "error",
                             "message": f"Transcription failed ({type(exc).__name__}). Try again."}])
                return
            if text:
                await sock.send_text(json.dumps({"type": "transcript", "text": text}))
                t0 = time.perf_counter()
                events = await asyncio.to_thread(session.on_transcript, text, now_ms(t_client))
                reply_ms = (time.perf_counter() - t0) * 1000
                tts_ms = await emit(events)
                await send_timing(events, reply_ms, tts_ms, t_start, stt_ms, endpoint_ms)
                if tts_ms is not None:  # only turns that produced a spoken reply
                    app.state.metrics.write(Row(
                        scenario="stage_timing", mode=session.mode, source=session.source,
                        stt_ms=round(stt_ms, 1), reply_ms=round(reply_ms, 1),
                        tts_ms=round(tts_ms, 1),
                        total_ms=round((time.perf_counter() - t_start) * 1000, 1),
                        note="server, start of final decode -> reply ready"))
            else:
                await emit([{"type": "no_speech"}])
                await emit(session.on_no_speech(now_ms(t_client)))

        try:
            while True:
                raw = await sock.receive_text()
                if len(raw) > 65536:
                    await sock.close(code=1009)
                    return
                msg = json.loads(raw)
                if not isinstance(msg, dict):
                    raise ValueError("Invalid message")
                if client_id and app.state.live.get(client_id, (None, None))[1] is not sock:
                    await sock.close(code=1008)
                    return
                kind = msg.get("type")
                if review and (kind not in REVIEW_EVENTS or (session is None and kind != "hello")):
                    await sock.close(code=1008)
                    return
                if session is None and kind != "hello":
                    session, resumed = _session_for("")

                if kind == "hello":
                    if session is not None:
                        await sock.close(code=1008)
                        return
                    requested = msg.get("client_id") or ""
                    if not isinstance(requested, str) or len(requested) > 96:
                        raise ValueError("Invalid client")
                    client_id = (identity, requested) if identity and requested else requested
                    session, resumed = _session_for(client_id)
                    if client_id:
                        app.state.live[client_id] = (session, sock)
                    if review:
                        session.source = "review"
                    session.mode = "before" if not review and msg.get("mode") == "before" else "after"
                    if msg.get("engine") == "rules" and getattr(session.brain, "engine", "rules") != "rules":
                        safe = build_brain("rules")
                        safe.turns, safe.router = session.brain.turns, session.brain.router
                        session.brain = safe
                    session.detector.mode = session.mode
                    if msg.get("persona"):
                        await emit(session.on_persona(msg["persona"]))
                    await sock.send_text(json.dumps({
                        "type": "ready", "mode": session.mode, "stt": stt.name,
                        "llm": getattr(session.brain, "engine", "rules"), "tts": tts.name,
                        "wake_phrase": cfg.wake_phrase, "tts_note": tts_note,
                        "stt_note": stt_note, "resumed_session": resumed,
                        "endpoint": "server" if ep else "browser", "clip_upload": True, "meeting_notes": True,
                        "actions": session.visible_actions(),
                        "review": review}))
                    if resumed:
                        await emit(session.on_resume())
                elif kind == "recap":
                    groups = await asyncio.to_thread(meeting_notes, list(session.brain.turns))
                    await sock.send_json({"type": "recap", "groups": groups})
                elif kind == "clear":
                    cleared = True
                    await sock.close(code=1000)
                    return
                elif kind == "discard_audio":
                    turn.reset()
                elif kind == "audio":
                    try:
                        pcm = base64.b64decode(msg.get("pcm", ""), validate=True)
                        ref = base64.b64decode(msg.get("ref", ""), validate=True)
                        if not pcm or len(pcm) > 8192 or len(pcm) % 2 or (ref and len(ref) != len(pcm)):
                            raise ValueError("Invalid audio frame")
                    except (ValueError, TypeError, binascii.Error):
                        turn.reset()
                        await emit([{"type": "error", "message": "Invalid audio frame."}])
                        continue
                    app.state.frames += 1
                    has_audio = True
                    playing = bool(msg.get("playing"))
                    if playing and ref and msg.get("browser_aec") is True:
                        if guard is None:
                            from redwater.aec import PlaybackGuard
                            guard = PlaybackGuard()
                        pcm = guard.process(pcm, ref)
                        ref = b""
                    else:
                        guard = None
                    events = session.on_frame(pcm, playing, now_ms(msg.get("t")), ref)
                    if any(e.get("type") == "stop" for e in events):
                        # a voiced cut-in: the state machine stops, so the audio must too
                        stop_stream()
                    await emit(events)
                    try:
                        end = turn.feed(pcm, playing=playing, interrupted=bool(events),
                                        clip=msg.get("clip") is True)
                    except ValueError:
                        turn.reset()
                        await emit([{"type": "error", "message": "Audio too long or invalid."}])
                        continue
                    if end:
                        await finish_turn(msg.get("t"), now_ms(msg.get("t")) - ep.quiet_ms)
                elif kind == "speech_end":
                    if turn.pcm or stt.name == "injected":
                        await finish_turn(msg.get("t"), msg.get("speech_t", msg.get("t")))
                    elif not has_audio and not review:
                        # The diagnostic client pairs a clock marker with injected text.
                        await emit(session.on_speech_end(now_ms(msg.get("t"))))
                    if msg.get("clip"):
                        await emit([{"type": "clip_done"}])
                elif kind == "first_audio":
                    await emit(session.on_first_audio(now_ms(msg.get("t"))))
                elif kind == "stop_ack":
                    guard = None
                    await emit(session.on_stop_ack(now_ms(msg.get("t"))))
                elif kind == "button":
                    await emit(session.on_button(now_ms()))
                elif kind == "text":
                    if not isinstance(msg.get("text"), str) or len(msg["text"]) > 2000:
                        await emit([{"type": "error", "message": "Invalid text length."}])
                        continue
                    t_start = t0 = time.perf_counter()
                    # A turn the ceiling has already degraded: answer it with the local
                    # rules and no server speech, so it costs nothing. The page speaks it
                    # with its own voice, which is the fallback it already uses when a
                    # cloud voice fails.
                    free = bool(msg.get("free"))
                    saved_brain = session.brain
                    if free:
                        local = build_brain("rules")
                        local.turns = getattr(saved_brain, "turns", [])
                        local.router = getattr(saved_brain, "router", None) or local.router
                        if hasattr(local, "memory"):
                            local.memory = list(getattr(saved_brain, "memory", []))
                        session.brain = local
                    try:
                        events = await asyncio.to_thread(session.on_transcript, msg.get("text", ""), now_ms())
                    finally:
                        if free:
                            session.brain = saved_brain
                    brain_ms = (time.perf_counter() - t0) * 1000
                    tts_ms = await emit(events, speak=not free)
                    await send_timing(events, brain_ms, tts_ms, t_start)
                elif kind == "brain":
                    engine = msg.get("engine", "")
                    if engine not in ENGINES or (review and engine != "rules"):
                        await sock.send_text(json.dumps({"type": "brain", "engine": engine,
                                                         "ready": False, "note": "Unknown engine."}))
                        continue
                    nb = build_brain(engine, model=msg.get("model"))
                    nb.turns, nb.router = session.brain.turns, session.brain.router
                    # a switched-in brain keeps the tools and the conversation memory
                    if hasattr(nb, "registry"):
                        nb.registry = getattr(session.brain, "registry", session.registry)
                    if hasattr(nb, "memory"):
                        nb.memory = list(getattr(session.brain, "memory", []))
                    session.brain = nb
                    if engine == "ollama":
                        chk = await asyncio.to_thread(nb.check)
                        ready, note = chk["available"] and chk["model_present"], chk["note"]
                    elif engine == "hosted":
                        st = nb.status()
                        ready, note = st["configured"], st["note"]
                    else:
                        ready, note = True, "Rules run on the voice server."
                    await sock.send_text(json.dumps({"type": "brain", "engine": engine,
                                                     "ready": bool(ready), "note": note}))
                elif kind == "provider":
                    family = str(msg.get("family", ""))
                    choice = str(msg.get("id", ""))

                    def live_now():
                        return {"stt": stt.name, "tts": tts.name,
                                "brain": getattr(session.brain, "engine", "rules")}

                    try:
                        reason = providers.reason_for(family, choice, review)
                        if reason:
                            raise RuntimeError(reason)
                        if family == "stt":
                            if choice == app.state.stt.name:
                                next_stt = app.state.stt
                            else:
                                next_stt = await asyncio.to_thread(Stt.build, choice, cfg.stt_model)
                                await asyncio.to_thread(next_stt.preload)
                            turn.reset()
                            if ep is not None:
                                ep.punctuated = choice in ("local", "deepgram")
                            stt = next_stt
                        elif family == "tts":
                            tts = (app.state.tts if choice == app.state.tts.name
                                   else await asyncio.to_thread(Tts.build, choice))
                        elif family == "brain":
                            nb = build_brain(choice)
                            nb.turns, nb.router = session.brain.turns, session.brain.router
                            if hasattr(nb, "registry"):
                                nb.registry = getattr(session.brain, "registry", session.registry)
                            if hasattr(nb, "memory"):
                                nb.memory = list(getattr(session.brain, "memory", []))
                            session.brain = nb
                        await sock.send_text(json.dumps({
                            "type": "provider", "family": family, "id": choice, "ready": True,
                            "live": live_now(), "error": ""}))
                    except Exception as exc:
                        live = live_now()
                        await sock.send_text(json.dumps({
                            "type": "provider", "family": family, "id": choice, "ready": False,
                            "error": f"{type(exc).__name__}: {exc}", "live": live,
                            "note": f"nothing was switched; still using {live.get(family, '?')}"}))
                elif kind == "persona":
                    await emit(session.on_persona(msg.get("name", ""), now_ms()))
                elif kind == "approve":
                    await emit(session.on_approve(msg.get("id", ""), now_ms()))
                elif kind == "reject":
                    await emit(session.on_reject(msg.get("id", ""), now_ms()))
                elif kind == "undo":
                    await emit(session.on_undo(msg.get("id", ""), now_ms()))
                elif kind == "reconnect":
                    app.state.metrics.write(Row(
                        scenario="reconnect", mode=session.mode, source="device",
                        reconnects_restored=1 if msg.get("restored") else 0, reconnects_tried=1,
                        note="socket closed by the page, conversation resumed on a new socket"))
                    await sock.send_text(json.dumps({"type": "reconnect_recorded"}))
                elif kind == "heard":
                    app.state.metrics.write(Row(
                        scenario="heard", mode=session.mode, source="device",
                        words_heard_correct=int(msg.get("correct", 0)),
                        words_reference=int(msg.get("reference", 0)),
                        note="heard test"))
                    await sock.send_text(json.dumps({"type": "heard_recorded"}))
                elif kind == "stop":
                    # The page's own Stop reply. Silence the speaker, stop generating the
                    # rest of the answer, and put the session back to listening: the stop is
                    # one message, so nothing can arrive after it for the page to drop.
                    stop_stream()
                    guard = None
                    t = now_ms(msg.get("t"))
                    await emit(session.on_speech_done(t) + session.on_stop_ack(t))
                elif kind == "speech_done":
                    guard = None
                    # the page is not playing any more: do not keep making audio for it
                    stop_stream()
                    await emit(session.on_speech_done(now_ms(msg.get("t"))))
                elif kind == "idle":
                    await emit(session.on_idle_timeout(now_ms(msg.get("t"))))
                elif kind == "drop":
                    await emit(session.on_drop(now_ms()))
                elif kind == "resume":
                    await emit(session.on_resume(now_ms()))
        except WebSocketDisconnect:
            pass
        except (ValueError, TypeError, KeyError, OverflowError):
            await sock.close(code=1008)
        except Exception:
            try:
                await sock.send_json({"type": "error", "message": "The session ended. Please retry."})
                await sock.close(code=1011)
            except (WebSocketDisconnect, RuntimeError):
                pass
        finally:
            turn.reset()
            if session and (not client_id or app.state.live.get(client_id, (None, None))[1] is sock):
                if client_id:
                    app.state.live.pop(client_id, None)
                if client_id and not cleared:
                    session.on_drop()
                    dropped = time.monotonic()
                    app.state.sessions[client_id] = (session, dropped)

                    def forget():
                        if app.state.sessions.get(client_id, (None, None))[1] == dropped:
                            app.state.sessions.pop(client_id, None)

                    asyncio.get_running_loop().call_later(cfg.session_buffer_s, forget)
                elif not cleared:
                    session.finalise()

    return app


def main(port: int | None = None) -> None:
    import uvicorn

    cfg = Config.load()
    app = create_app(cfg)
    if cfg.stt == "local" and local_available()[0]:
        app.state.stt.preload()  # first turn must not pay the model load
    # the same readiness answer the hosted demo gives: a local run should not 404 on it.
    # Wrapped last, because the middleware hides the app's own state from its caller.
    from redwater.basicauth import Readiness
    app = Readiness(app, cfg)
    # loopback unless told otherwise; a container needs 0.0.0.0 to publish the port
    uvicorn.run(app, host=os.environ.get("REDWATER_HOST", "127.0.0.1"), port=port or cfg.port, log_level="info")
