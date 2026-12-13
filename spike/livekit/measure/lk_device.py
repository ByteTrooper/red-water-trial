"""The same device, for the LiveKit stack: a participant in a real room.

It publishes the clip as a microphone track over WebRTC and stamps the arrival of the
agent's first audio frame. Same clock, same clip, same machine as `ws_device`.
"""
from __future__ import annotations

import asyncio
import time

import numpy as np
from livekit import api, rtc

from spike.livekit.measure import audio as audio_mod

VOICE_FLOOR = 0.006  # same floor the clip analysis uses: silence is not audio

FRAME_S = audio_mod.FRAME_MS / 1000
RATE = 48000          # WebRTC carries 48 kHz; resampling here keeps the recogniser's
SAMPLES = int(RATE * audio_mod.FRAME_MS / 1000)  # input clean instead of 16k -> 48k -> 16k


def _now() -> float:
    return time.time() * 1000


def token(url_key: str, secret: str, room: str, identity: str) -> str:
    return (
        api.AccessToken(url_key, secret)
        .with_identity(identity)
        .with_name(identity)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )


async def run_turn(url: str, key: str, secret: str, room_name: str, clip: str,
                   cutin: str | None = None, cutin_after_ms: float = 700.0,
                   settle_s: float = 0.5, timeout: float = 40.0,
                   join_timeout: float = 45.0) -> dict:
    src_pcm = audio_mod.load_pcm(clip)
    speech_end_in_clip = audio_mod.speech_end_ms(src_pcm)
    pcm = _resample(src_pcm, audio_mod.RATE, RATE)
    frames = audio_mod.frames(pcm, rate=RATE)
    out: dict = {"stack": "livekit", "clip": clip, "events": []}

    def ev(name: str, **kw):
        out["events"].append({"event": name, "t": _now(), **kw})

    room = rtc.Room()
    voiced: list[float] = []          # frames with speech in them
    silences: list[tuple[float, float]] = []  # (silence started, last voiced frame)
    stream_tasks: list[asyncio.Task] = []
    tracks: list[str] = []

    async def drain(track):
        # The agent publishes a continuous track: it carries silence between replies, so
        # a frame arriving is not the same as the agent speaking. Only voiced frames count.
        stream = rtc.AudioStream(track, sample_rate=RATE, num_channels=1)
        above = 0
        last_voiced: float | None = None
        async for event in stream:
            pcm = np.frombuffer(event.frame.data, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
            now = _now()
            if rms > VOICE_FLOOR:
                above += 1
                if above >= 2:
                    voiced.append(now)
                    last_voiced = now
            else:
                if above >= 2 and last_voiced is not None:
                    silences.append((now, last_voiced))
                above = 0

    def on_subscribed(track, publication, participant):
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            tracks.append(participant.identity)
            ev("agent_track", participant=participant.identity)
            stream_tasks.append(asyncio.create_task(drain(track)))

    ready = asyncio.Event()

    def on_data(packet) -> None:
        try:
            if bytes(packet.data) == b"spike-ready":
                ready.set()
        except Exception:  # noqa: BLE001
            pass

    room.on("track_subscribed", on_subscribed)
    room.on("data_received", on_data)
    await room.connect(url, token(key, secret, room_name, f"device-{int(time.time())}"))
    ev("connected")

    source = rtc.AudioSource(RATE, 1)
    track = rtc.LocalAudioTrack.create_audio_track("mic", source)
    # the publication has to say microphone: the framework's room input only accepts a
    # microphone track, and an unlabelled one is silently ignored
    await room.local_participant.publish_track(
        track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
    ev("mic_published")

    # wait for the agent to be in the room and for its audio track
    t0 = time.monotonic()
    while time.monotonic() - t0 < join_timeout:
        if any(p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
               for p in room.remote_participants.values()):
            break
        await asyncio.sleep(0.2)
    # a job runs in a fresh process: wait for the agent to say it is listening, or the
    # clip is streamed into a room nobody is hearing yet
    try:
        await asyncio.wait_for(ready.wait(), timeout=30)
    except asyncio.TimeoutError:
        ev("agent_not_ready")
    ev("agent_ready")
    await asyncio.sleep(settle_s)

    async def push(frame_pcm: bytes):
        frame = rtc.AudioFrame(data=frame_pcm, sample_rate=RATE, num_channels=1,
                               samples_per_channel=SAMPLES)
        await source.capture_frame(frame)

    t_first_frame = _now()
    for frame in frames:
        await push(frame)
        await asyncio.sleep(FRAME_S)
    t_last_frame = _now()
    t_speech_end = _now()
    ev("speech_end", clip_ms=round(speech_end_in_clip, 1))

    first_audio = None
    cutin_started = None
    last_audio = None
    deadline = time.monotonic() + timeout
    cutin_frames = (audio_mod.frames(_resample(audio_mod.load_pcm(cutin), audio_mod.RATE, RATE),
                                     rate=RATE) if cutin else [])
    cutin_task = None

    async def stream_cutin():
        nonlocal cutin_started
        cutin_started = _now()
        ev("cutin_start")
        for frame in cutin_frames:
            await push(frame)
            await asyncio.sleep(FRAME_S)

    while time.monotonic() < deadline:
        await asyncio.sleep(0.02)
        if voiced and first_audio is None:
            first_audio = voiced[0] - audio_mod.FRAME_MS
            ev("first_audio", reply_ms_from_speech_end=round(first_audio - t_speech_end, 1))
            if cutin_frames:
                cutin_task = asyncio.create_task(_delayed(stream_cutin, cutin_after_ms / 1000))
        if first_audio and cutin_started:
            # the stop is the moment the agent's own voice stops, after the cut-in
            stops = [t for t, _last in silences if t > cutin_started]
            if stops:
                last_audio = stops[0]
                break
        elif first_audio and not cutin_frames and voiced:
            if _now() - voiced[-1] > 700:
                break

    if cutin_task:
        cutin_task.cancel()
    for task in stream_tasks:
        task.cancel()
    await room.disconnect()

    out["speech_end_ms"] = round(speech_end_in_clip, 1)
    out["t_speech_end"] = t_speech_end
    out["t_first_frame"] = t_first_frame
    out["t_last_frame"] = t_last_frame
    out["first_audio_ms"] = round(first_audio - t_speech_end, 1) if first_audio else None
    out["stop_ms"] = (round(last_audio - cutin_started, 1)
                      if (last_audio and cutin_started) else None)
    out["cutin_start"] = cutin_started
    out["last_audio"] = last_audio
    out["audio_frames"] = len(voiced)
    return out


def _resample(pcm: bytes, rate_in: int, rate_out: int) -> bytes:
    import numpy as np

    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    n_out = int(len(a) * rate_out / rate_in)
    x = np.linspace(0, len(a) - 1, n_out)
    return np.interp(x, np.arange(len(a)), a).astype(np.int16).tobytes()


async def _delayed(fn, delay: float):
    await asyncio.sleep(delay)
    await fn()
