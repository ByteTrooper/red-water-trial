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
  wake, ignored, thinking, speak, stop, stopped, resumed, persona,
  tool_proposal, tool_result, response_measured, error
  speak with "stream":true is followed by audio_chunk messages and one audio_end
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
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
from redwater.tts import Tts
from redwater.turns import AudioTurn

WEB = Path(__file__).parent / "web"
REVIEW_EVENTS = frozenset({
    "hello", "brain", "audio", "speech_end", "button", "text", "first_audio", "speech_done",
    "stop_ack", "approve", "reject", "undo", "idle", "clear", "discard_audio", "recap",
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
        return {"ok": True, "stt": cfg.stt, "stt_ready": ready, "stt_note": why,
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

        async def speak_streaming(ev: dict):
            """Forward each chunk as it arrives, so the page starts on the first one.

            The first sentence of a reply opens the page's audio stream; every later
            sentence is appended to it, and only the last one ends it. A cut-in stops
            both the sending and the provider request behind it.
            """
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue = asyncio.Queue()

            def worker() -> None:
                try:
                    for chunk, mime in tts.synthesize_stream(ev["text"]):
                        if session.stream_cancelled:
                            break
                        loop.call_soon_threadsafe(queue.put_nowait, (chunk, mime))
                except Exception as exc:  # noqa: BLE001 - reported to the page, not raised
                    loop.call_soon_threadsafe(queue.put_nowait, exc)
                finally:
                    loop.call_soon_threadsafe(queue.put_nowait, None)

            threading.Thread(target=worker, daemon=True, name="tts-stream").start()
            sent_any = False
            first_chunk_at = None
            while True:
                item = await queue.get()
                if item is None:
                    break
                if session.stream_cancelled:
                    break
                if isinstance(item, Exception):
                    ev["tts_error"] = f"{type(item).__name__}: {item}"
                    break
                chunk, mime = item
                if first_chunk_at is None:
                    first_chunk_at = time.perf_counter()
                if not sent_any and ev.get("seq", 0) == 0:
                    ev["audio"] = base64.b64encode(chunk).decode()
                    ev["mime"] = mime
                    ev["stream"] = True
                    await sock.send_text(json.dumps(ev))
                else:
                    await sock.send_text(json.dumps({
                        "type": "audio_chunk", "mime": mime, "seq": ev.get("seq", 0),
                        "audio": base64.b64encode(chunk).decode()}))
                sent_any = True
            return sent_any, first_chunk_at

        async def speak_whole(ev: dict) -> float:
            """A provider that answers only when the clip is finished: one clip a sentence."""
            audio = None
            t0 = time.perf_counter()
            try:
                audio = await asyncio.to_thread(synthesise, tts, ev["text"])
            except Exception as exc:  # cloud TTS missing: fall back to the browser
                ev["tts_error"] = type(exc).__name__
            ms = (time.perf_counter() - t0) * 1000
            if audio:
                blob, mime = audio
                ev["audio"] = base64.b64encode(blob).decode()
                ev["mime"] = mime
            await sock.send_text(json.dumps(ev))
            return ms

        async def emit(events: list[dict]) -> float | None:
            """Send events; return how long the first reply took to synthesise."""
            tts_ms = None
            for ev in events:
                if ev.get("type") == "speak" and getattr(tts, "streaming", False):
                    await speak_streaming(ev)
                    continue
                if ev.get("type") == "speak":
                    ms = await speak_whole(ev)
                    tts_ms = ms if tts_ms is None else tts_ms
                    continue
                await sock.send_text(json.dumps(ev))
            return tts_ms

        def next_batch(gen):
            """Pull one batch from a streaming turn; None when it is finished."""
            try:
                return next(gen)
            except StopIteration:
                return None

        async def run_reply(result, t_start: float):
            """Send a reply that is a finished list, or a turn still being written.

            Returns (first audio ms, first sentence ms). A streamed turn speaks each
            sentence as it completes, so the first sound does not wait for the last word.
            """
            if isinstance(result, list):
                sp = next((e for e in result if e.get("type") == "speak"), {})
                return {"first_audio_ms": await emit(result), "first_text_ms": None,
                        "brain": sp.get("brain")}
            loop = asyncio.get_running_loop()
            first_audio = first_text = None
            brain = None
            streamed = False
            while True:
                batch = await loop.run_in_executor(None, next_batch, result)
                if batch is None:
                    break
                for ev in batch:
                    if ev.get("type") == "speak":
                        if session.stream_cancelled:
                            continue
                        if first_text is None:
                            first_text = (time.perf_counter() - t_start) * 1000
                            brain = ev.get("brain")
                        if ev.get("seq", 0) > 0:  # the page logs the sentence it hears
                            await sock.send_text(json.dumps(
                                {"type": "say", "text": ev.get("text", ""), "seq": ev["seq"]}))
                        if getattr(tts, "streaming", False):
                            ok, chunk_at = await speak_streaming(ev)
                            streamed = streamed or ok
                            if not ok:  # no audio arrived: the page speaks it itself
                                ev.pop("stream", None)
                                await sock.send_text(json.dumps(ev))
                        else:
                            await speak_whole(ev)
                            chunk_at = time.perf_counter()
                        if first_audio is None and chunk_at is not None:
                            first_audio = (chunk_at - t_start) * 1000
                    elif ev.get("type") != "speak_done":
                        # speak_done is bookkeeping for the session and the harness; the
                        # page already has every sentence and the audio_end that follows
                        await sock.send_text(json.dumps(ev))
            if streamed and not session.stream_cancelled:
                # every sentence of the reply is in the page's audio stream: close it
                await sock.send_text(json.dumps({"type": "audio_end"}))
            return {"first_audio_ms": first_audio, "first_text_ms": first_text, "brain": brain}

        async def send_timing(brain, brain_ms, tts_ms, t_start, stt_ms=None, endpoint_ms=None):
            """Software stages, turn end to reply ready. Playback start is measured by the page."""
            if tts_ms is None:
                return
            await sock.send_text(json.dumps({
                "type": "turn_timing", "endpoint_ms": endpoint_ms,
                "stt_ms": None if stt_ms is None else round(stt_ms, 1),
                "brain_ms": None if brain_ms is None else round(brain_ms, 1),
                "tts_ms": round(tts_ms, 1),
                "total_ms": round((time.perf_counter() - t_start) * 1000, 1),
                "brain": brain}))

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
                result = await asyncio.to_thread(session.on_transcript_stream, text,
                                                 now_ms(t_client))
                out = await run_reply(result, t0)
                tts_ms = out["first_audio_ms"]
                reply_ms = out["first_text_ms"]
                if reply_ms is None:
                    reply_ms = (time.perf_counter() - t0) * 1000
                await send_timing(out["brain"], reply_ms, tts_ms, t_start, stt_ms, endpoint_ms)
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
                    result = await asyncio.to_thread(session.on_transcript_stream,
                                                     msg.get("text", ""), now_ms())
                    out = await run_reply(result, t0)
                    brain_ms = out["first_text_ms"]
                    if brain_ms is None:
                        brain_ms = (time.perf_counter() - t0) * 1000
                    await send_timing(out["brain"], brain_ms, out["first_audio_ms"], t_start)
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
                elif kind == "speech_done":
                    guard = None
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
    # loopback unless told otherwise; a container needs 0.0.0.0 to publish the port
    uvicorn.run(app, host=os.environ.get("REDWATER_HOST", "127.0.0.1"), port=port or cfg.port, log_level="info")
