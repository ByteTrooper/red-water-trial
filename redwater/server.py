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
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from redwater.brain import ENGINES, HostedBrain, OllamaBrain
from redwater.brain import build as build_brain
from redwater.config import Config
from redwater.metrics import Metrics, Row
from redwater.session import Session
from redwater.stt import Stt, local_available
from redwater.tts import Tts

WEB = Path(__file__).parent / "web"


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config.load()
    app = FastAPI(title="Red Water")
    app.state.cfg = cfg
    app.state.metrics = Metrics(cfg.log_path, cfg.db_path)
    # one recogniser for every socket, so a preloaded model is shared
    app.state.stt = Stt.build(cfg.stt, cfg.stt_model)
    # A conversation outlives a socket. Sessions are kept by client id for a short
    # window, so a dropped connection resumes the utterance instead of starting over.
    app.state.sessions: dict[str, tuple[Session, float]] = {}
    # client id -> (session, socket that owns it): lets a returning client take over a
    # session whose old socket the server has not noticed dying (half-open TCP)
    # one recogniser for the process: a reconnect must not reload the model
    app.state.stt = Stt.build(cfg.stt, cfg.stt_model)
    app.state.live: dict[str, tuple[Session, WebSocket]] = {}
    # a live count of audio frames, so "is the microphone actually reaching me?" has an
    # answer that does not require reading the browser console
    app.state.frames = 0

    tts_note = ""
    try:
        Tts.build(cfg.tts)
    except Exception as exc:  # piper missing or voice file absent: say so, speak in the browser
        tts_note = f"{cfg.tts} voice unavailable ({type(exc).__name__}: {exc}); replies are spoken by the browser."
        print(f"redwater: {tts_note}")

    def build_tts() -> Tts:
        return Tts.build("browser") if tts_note else Tts.build(cfg.tts)

    @app.get("/health")
    def health():
        ready, why = True, "ready"
        if cfg.stt == "local":
            ready, why = local_available()
        return {"ok": True, "stt": cfg.stt, "stt_ready": ready, "stt_note": why,
                "llm": cfg.llm, "tts": "browser" if tts_note else cfg.tts, "tts_note": tts_note,
                "sessions_held": len(app.state.sessions),
                "audio_frames": app.state.frames}

    @app.get("/metrics/summary")
    def metrics_summary():
        return JSONResponse(app.state.metrics.summary())

    @app.get("/metrics/raw")
    def metrics_raw():
        return JSONResponse(app.state.metrics.rows())

    @app.get("/brain")
    def brain_status(check: int = 0):
        """Engine availability for the page. Never contains a key; only whether one is set."""
        o = OllamaBrain()
        ollama = o.check() if check else {"available": None, "model_present": None,
                                          "note": "Not checked yet."}
        return {"active": cfg.llm if cfg.llm in ENGINES else "hosted" if cfg.llm != "rules" else "rules",
                "engines": {"rules": {"available": True},
                            "ollama": {**ollama, "base_url": o.base_url, "model": o.model},
                            "hosted": HostedBrain().status()}}

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    app.mount("/static", StaticFiles(directory=str(WEB)), name="static")

    def _session_for(client_id: str) -> tuple[Session, bool]:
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
        session = None
        resumed = False
        stt: Stt = app.state.stt
        # A missing recogniser must not stop the session: the page can still be typed
        # into, and refusing the handshake first made every message after it look broken.
        stt_note = ""
        if cfg.stt == "local":
            ready, why = local_available()
            if not ready:
                stt_note = f"the microphone will not be understood: {why} Typing in the page still works."
        tts: Tts = build_tts()
        frames: list[bytes] = []
        clock0 = time.monotonic()
        ep = None
        if cfg.endpoint == "server":
            from .endpoint import Endpointer

            ep = Endpointer(wake_phrase=cfg.wake_phrase, punctuated=cfg.stt in ("local", "deepgram"))
        spec = None      # speculative transcription task started at a pause
        spec_text = ""   # its result, still valid until speech resumes

        def now_ms(t_client: float | None = None) -> float:
            # trust the client's clock when it sends one: the client is where the
            # speaker and the microphone are, and both numbers are measured there
            return float(t_client) if t_client is not None else (time.monotonic() - clock0) * 1000

        async def emit(events: list[dict]) -> float | None:
            """Send events; return how long the first reply took to synthesise."""
            tts_ms = None
            for ev in events:
                if ev.get("type") == "speak":
                    audio = None
                    t0 = time.perf_counter()
                    try:
                        audio = tts.synthesize(ev["text"])
                    except Exception as exc:  # cloud TTS missing: fall back to the browser
                        ev["tts_error"] = f"{type(exc).__name__}: {exc}"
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

        async def finish_turn(t_client, t_speech_end, text=None):
            t_start = time.perf_counter()
            await emit(session.on_speech_end(now_ms(t_speech_end)))
            pcm = b"".join(frames)
            frames.clear()
            try:
                t0 = time.perf_counter()
                if text is None:
                    text = stt.transcribe(pcm)
                stt_ms = (time.perf_counter() - t0) * 1000
            except Exception as exc:
                await emit([{"type": "error",
                             "message": f"stt {cfg.stt} failed: {type(exc).__name__}: {exc}"}])
                return
            if text:
                await sock.send_text(json.dumps({"type": "transcript", "text": text}))
                t0 = time.perf_counter()
                events = await asyncio.to_thread(session.on_transcript, text, now_ms(t_client))
                reply_ms = (time.perf_counter() - t0) * 1000
                tts_ms = await emit(events)
                await send_timing(events, reply_ms, tts_ms, t_start, stt_ms,
                                  ep.quiet_ms if ep is not None else None)
                if tts_ms is not None:  # only turns that produced a spoken reply
                    app.state.metrics.write(Row(
                        scenario="stage_timing", mode=session.mode, source="device",
                        stt_ms=round(stt_ms, 1), reply_ms=round(reply_ms, 1),
                        tts_ms=round(tts_ms, 1),
                        total_ms=round((time.perf_counter() - t_start) * 1000, 1),
                        note="server-side stages, speech_end received -> reply audio ready"))
            else:
                await emit(session.on_no_speech(now_ms(t_client)))

        try:
            while True:
                msg = json.loads(await sock.receive_text())
                kind = msg.get("type")
                if session is None and kind != "hello":
                    session, resumed = _session_for("")

                if kind == "hello":
                    client_id = msg.get("client_id") or ""
                    session, resumed = _session_for(client_id)
                    if client_id:
                        app.state.live[client_id] = (session, sock)
                    session.mode = msg.get("mode", "after")
                    session.detector.mode = session.mode
                    if msg.get("persona"):
                        await emit(session.on_persona(msg["persona"]))
                    await sock.send_text(json.dumps({
                        "type": "ready", "mode": session.mode, "stt": cfg.stt,
                        "llm": cfg.llm, "tts": "browser" if tts_note else cfg.tts,
                        "wake_phrase": cfg.wake_phrase, "tts_note": tts_note,
                        "stt_note": stt_note, "resumed_session": resumed,
                        "endpoint": cfg.endpoint}))
                    if resumed:
                        await emit(session.on_resume())
                elif kind == "audio":
                    pcm = base64.b64decode(msg.get("pcm", ""))
                    app.state.frames += 1
                    frames.append(pcm)
                    await emit(session.on_frame(pcm, bool(msg.get("playing")),
                                                now_ms(msg.get("t")),
                                                base64.b64decode(msg.get("ref", ""))))
                    if ep is not None:
                        if msg.get("playing"):
                            ep.reset()  # the speaker's own audio is not the user finishing a sentence
                            continue
                        evs = ep.feed(pcm)
                        if not ep.paused:
                            spec = None  # speaking again: the speculative transcript is stale
                        if "pause" in evs:
                            # transcribe off the loop so frames keep flowing and can cancel it
                            spec = asyncio.create_task(asyncio.to_thread(stt.transcribe, b"".join(frames)))
                        end = "end" in evs
                        if spec is not None and spec.done():
                            spec_text, spec = spec.result(), None
                            end = end or ep.judge(spec_text) == "end"
                        if end:
                            t_end = now_ms(msg.get("t")) - ep.quiet_ms  # when the words stopped
                            await finish_turn(msg.get("t"), t_end, spec_text or None)
                            ep.reset()
                            spec, spec_text = None, ""
                elif kind == "speech_end":
                    await finish_turn(msg.get("t"), msg.get("t"))
                elif kind == "first_audio":
                    await emit(session.on_first_audio(now_ms(msg.get("t"))))
                elif kind == "stop_ack":
                    await emit(session.on_stop_ack(now_ms(msg.get("t"))))
                elif kind == "button":
                    await emit(session.on_button(now_ms()))
                elif kind == "text":
                    t_start, t0 = time.perf_counter(), time.perf_counter()
                    events = await asyncio.to_thread(session.on_transcript, msg.get("text", ""), now_ms())
                    brain_ms = (time.perf_counter() - t0) * 1000
                    tts_ms = await emit(events)
                    await send_timing(events, brain_ms, tts_ms, t_start)
                elif kind == "brain":
                    engine = msg.get("engine", "")
                    if engine not in ENGINES:
                        await sock.send_text(json.dumps({"type": "brain", "engine": engine,
                                                         "ready": False, "note": "Unknown engine."}))
                        continue
                    nb = build_brain(engine, model=msg.get("model"))
                    nb.turns, nb.router = session.brain.turns, session.brain.router
                    session.brain = nb
                    if engine == "ollama":
                        chk = await asyncio.to_thread(nb.check)
                        ready, note = chk["available"] and chk["model_present"], chk["note"]
                    elif engine == "hosted":
                        st = nb.status()
                        ready, note = st["configured"], st["note"]
                    else:
                        ready, note = True, "Rules engine: on this device, no network."
                    await sock.send_text(json.dumps({"type": "brain", "engine": engine,
                                                     "ready": bool(ready), "note": note}))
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
                        note=f"sentence {msg.get('sentence', '')[:60]!r}"))
                    await sock.send_text(json.dumps({"type": "heard_recorded"}))
                elif kind == "speech_done":
                    await emit(session.on_speech_done(now_ms(msg.get("t"))))
                elif kind == "idle":
                    await emit(session.on_idle_timeout(now_ms(msg.get("t"))))
                elif kind == "drop":
                    await emit(session.on_drop(now_ms()))
                elif kind == "resume":
                    await emit(session.on_resume(now_ms()))
        except WebSocketDisconnect:
            if session is None:
                return
            if client_id and app.state.live.get(client_id, (None, None))[1] is not sock:
                return  # a newer socket took this session over
            session.on_drop()
            if client_id:
                app.state.live.pop(client_id, None)
                app.state.sessions[client_id] = (session, time.monotonic())
            else:
                session.finalise()
        except Exception as exc:  # never leave the operator with a dead socket and no reason
            try:
                await sock.send_text(json.dumps({"type": "error", "message": repr(exc)}))
            except Exception:
                pass

    return app


def main(port: int | None = None) -> None:
    import uvicorn

    cfg = Config.load()
    app = create_app(cfg)
    if cfg.stt == "local" and local_available()[0]:
        app.state.stt.preload()  # first turn must not pay the model load
    # loopback unless told otherwise; a container needs 0.0.0.0 to publish the port
    uvicorn.run(app, host=os.environ.get("REDWATER_HOST", "127.0.0.1"), port=port or cfg.port, log_level="info")
