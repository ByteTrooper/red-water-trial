"""The websocket server the browser client talks to.

Protocol (JSON both ways, one session per socket):

client -> server
  {"type":"hello","mode":"before"|"after","persona":"secretary"}
  {"type":"audio","pcm":"<b64 int16 mono>","playing":bool,"t":<ms>}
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
import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from redwater.brain import build as build_brain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session
from redwater.stt import Stt
from redwater.tts import Tts

WEB = Path(__file__).parent / "web"


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config.load()
    app = FastAPI(title="Red Water")
    app.state.cfg = cfg
    app.state.metrics = Metrics(cfg.log_path)
    # A conversation outlives a socket. Sessions are kept by client id for a short
    # window, so a dropped connection resumes the utterance instead of starting over.
    app.state.sessions: dict[str, tuple[Session, float]] = {}
    # a live count of audio frames, so "is the microphone actually reaching me?" has an
    # answer that does not require reading the browser console
    app.state.frames = 0

    @app.get("/health")
    def health():
        ready, why = True, "ready"
        if cfg.stt == "local":
            from redwater.stt import local_available

            ready, why = local_available()
        from redwater.brain import LlmBrain

        engine = (next((p for p in ("sarvam", "groq") if os.environ.get(LlmBrain.ENDPOINTS[p][2])), None)
                  if cfg.llm == "auto" else (cfg.llm if cfg.llm != "rules" else None))
        return {"ok": True, "stt": cfg.stt, "stt_ready": ready, "stt_note": why,
                "llm": cfg.llm, "llm_engine": engine or "rules",
                "llm_key_present": bool(engine), "tts": cfg.tts,
                "sessions_held": len(app.state.sessions),
                "audio_frames": app.state.frames}

    @app.get("/metrics/summary")
    def metrics_summary():
        return JSONResponse(app.state.metrics.summary())

    @app.get("/metrics/raw")
    def metrics_raw():
        return JSONResponse(app.state.metrics.rows())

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
        stt: Stt = Stt.build(cfg.stt, cfg.stt_model)
        # A missing recogniser must not stop the session: the page can still be typed
        # into, and refusing the handshake first made every message after it look broken.
        stt_note = ""
        if cfg.stt == "local":
            from redwater.stt import local_available

            ready, why = local_available()
            if not ready:
                stt_note = f"the microphone will not be understood: {why} Typing in the page still works."
        tts: Tts = Tts.build(cfg.tts)
        frames: list[bytes] = []
        clock0 = time.monotonic()

        def now_ms(t_client: float | None = None) -> float:
            # trust the client's clock when it sends one: the client is where the
            # speaker and the microphone are, and both numbers are measured there
            return float(t_client) if t_client is not None else (time.monotonic() - clock0) * 1000

        async def speak_streaming(ev: dict) -> None:
            """Forward each chunk as it arrives, so the page starts on the first one."""
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue = asyncio.Queue()

            def worker() -> None:
                try:
                    for chunk, mime in tts.synthesize_stream(ev["text"]):
                        loop.call_soon_threadsafe(queue.put_nowait, (chunk, mime))
                except Exception as exc:  # noqa: BLE001 - reported to the page, not raised
                    loop.call_soon_threadsafe(queue.put_nowait, exc)
                finally:
                    loop.call_soon_threadsafe(queue.put_nowait, None)

            threading.Thread(target=worker, daemon=True, name="tts-stream").start()
            sent_any = False
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    ev["tts_error"] = f"{type(item).__name__}: {item}"
                    break
                chunk, mime = item
                if not sent_any:
                    ev["audio"] = base64.b64encode(chunk).decode()
                    ev["mime"] = mime
                    ev["stream"] = True
                    await sock.send_text(json.dumps(ev))
                    sent_any = True
                else:
                    await sock.send_text(json.dumps({
                        "type": "audio_chunk", "mime": mime,
                        "audio": base64.b64encode(chunk).decode()}))
            if sent_any:
                await sock.send_text(json.dumps({"type": "audio_end"}))
            else:
                # nothing arrived: the page speaks it itself, exactly as with no cloud voice
                await sock.send_text(json.dumps(ev))

        async def emit(events: list[dict]) -> None:
            for ev in events:
                if ev.get("type") == "speak" and getattr(tts, "streaming", False):
                    await speak_streaming(ev)
                    continue
                if ev.get("type") == "speak":
                    audio = None
                    try:
                        audio = tts.synthesize(ev["text"])
                    except Exception as exc:  # cloud TTS missing: fall back to the browser
                        ev["tts_error"] = f"{type(exc).__name__}: {exc}"
                    if audio:
                        blob, mime = audio
                        ev["audio"] = base64.b64encode(blob).decode()
                        ev["mime"] = mime
                await sock.send_text(json.dumps(ev))

        try:
            while True:
                msg = json.loads(await sock.receive_text())
                kind = msg.get("type")
                if session is None and kind != "hello":
                    session, resumed = _session_for("")

                if kind == "hello":
                    client_id = msg.get("client_id") or ""
                    session, resumed = _session_for(client_id)
                    session.mode = msg.get("mode", "after")
                    session.detector.mode = session.mode
                    if msg.get("persona"):
                        await emit(session.on_persona(msg["persona"]))
                    await sock.send_text(json.dumps({
                        "type": "ready", "mode": session.mode, "stt": cfg.stt,
                        "llm": cfg.llm, "tts": cfg.tts, "wake_phrase": cfg.wake_phrase,
                        "stt_note": stt_note, "resumed_session": resumed}))
                    if resumed:
                        await emit(session.on_resume())
                elif kind == "audio":
                    pcm = base64.b64decode(msg.get("pcm", ""))
                    app.state.frames += 1
                    frames.append(pcm)
                    await emit(session.on_frame(pcm, bool(msg.get("playing")),
                                                now_ms(msg.get("t"))))
                elif kind == "speech_end":
                    await emit(session.on_speech_end(now_ms(msg.get("t"))))
                    pcm = b"".join(frames)
                    frames.clear()
                    try:
                        text = stt.transcribe(pcm)
                    except Exception as exc:
                        await emit([{"type": "error",
                                     "message": f"stt {cfg.stt} failed: {type(exc).__name__}: {exc}"}])
                        continue
                    if text:
                        await sock.send_text(json.dumps({"type": "transcript", "text": text}))
                        await emit(session.on_transcript(text, now_ms(msg.get("t"))))
                elif kind == "first_audio":
                    await emit(session.on_first_audio(now_ms(msg.get("t"))))
                elif kind == "stop_ack":
                    await emit(session.on_stop_ack(now_ms(msg.get("t"))))
                elif kind == "button":
                    await emit(session.on_button(now_ms()))
                elif kind == "text":
                    await emit(session.on_transcript(msg.get("text", ""), now_ms()))
                elif kind == "persona":
                    await emit(session.on_persona(msg.get("name", ""), now_ms()))
                elif kind == "approve":
                    await emit(session.on_approve(msg.get("id", ""), now_ms()))
                elif kind == "reject":
                    await emit(session.on_reject(msg.get("id", ""), now_ms()))
                elif kind == "undo":
                    await emit(session.on_undo(msg.get("id", ""), now_ms()))
                elif kind == "reconnect":
                    from redwater.metrics import Row

                    app.state.metrics.write(Row(
                        scenario="reconnect", mode=session.mode, source="device",
                        reconnects_restored=1 if msg.get("restored") else 0, reconnects_tried=1,
                        note="socket closed by the page, conversation resumed on a new socket"))
                    await sock.send_text(json.dumps({"type": "reconnect_recorded"}))
                elif kind == "heard":
                    from redwater.metrics import Row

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
            session.on_drop()
            if client_id:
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
    uvicorn.run(app, host="127.0.0.1", port=port or cfg.port, log_level="info")
