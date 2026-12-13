"""Configuration from the environment, with safe defaults that need no keys."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: str | Path = ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Config:
    stt: str = "local"          # local | deepgram | sarvam | injected
    llm: str = "rules"          # rules | groq | sarvam
    tts: str = "browser"        # browser | piper | sarvam | sarvam_stream | elevenlabs
    stt_model: str = "tiny.en"
    endpoint: str = "server"    # server (adaptive hangover; ~2x faster turns) | browser (fixed 800 ms of quiet)
    wake_phrase: str = "red water"
    vad_threshold: float = 0.020      # RMS, adaptive floor sits below this
    vad_hangover_frames: int = 3      # frames of quiet before "speech ended"
    frame_ms: int = 20
    session_buffer_s: float = 30.0    # how long an interrupted/dropped session survives
    port: int = 8765
    log_path: str = "logs/metrics.jsonl"
    db_path: str = ""           # optional SQLite copy of the metrics, empty = off

    @classmethod
    def load(cls) -> Config:
        _load_dotenv()
        return cls(
            stt=os.environ.get("REDWATER_STT", "local"),
            llm=os.environ.get("REDWATER_LLM", "rules"),
            tts=os.environ.get("REDWATER_TTS", "browser"),
            stt_model=os.environ.get("REDWATER_STT_MODEL", "tiny.en"),
            endpoint=os.environ.get("REDWATER_ENDPOINT", "server"),
            port=int(os.environ.get("REDWATER_PORT", "8765")),
            db_path=os.environ.get("REDWATER_DB", ""),
        )
