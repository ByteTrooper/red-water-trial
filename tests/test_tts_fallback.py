"""REDWATER_TTS=piper without piper must degrade, not reset the socket."""
from fastapi.testclient import TestClient

from redwater import tts
from redwater.config import Config
from redwater.server import create_app


def test_missing_piper_falls_back_and_says_so(monkeypatch, tmp_path):
    def boom(kind):
        if kind == "piper":
            raise ModuleNotFoundError("No module named 'piper'")
        return tts.BrowserTts()
    monkeypatch.setattr("redwater.server.Tts.build", boom)
    app = create_app(Config(tts="piper", log_path=str(tmp_path / "m.jsonl")))
    body = TestClient(app).get("/health").json()
    assert body["tts"] == "browser" and "piper" in body["tts_note"]
