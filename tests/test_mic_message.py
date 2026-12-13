"""A refused microphone is a permission problem, not an outage."""
from pathlib import Path

COPIES = ("showcase/js/voice.js", "extras/showcase/js/voice.js")


def test_both_page_copies_explain_a_denied_microphone():
    for rel in COPIES:
        text = Path(rel).read_text()
        assert "micRefused" in text, rel
        assert "Microphone permission was denied" in text, rel
        assert "No microphone is connected" in text, rel


def test_a_microphone_refusal_is_handled_before_the_service_message():
    """The mic error must be caught where it happens, not by the socket handler."""
    for rel in COPIES:
        text = Path(rel).read_text()
        mic = text.index("micRefused(err,run)")
        assert mic < text.index("Voice service disconnected"), rel


def test_the_local_server_answers_readiness():
    """`make redwater` is what START-HERE points at, so /ready must not 404 there."""
    from pathlib import Path

    text = Path("redwater/server.py").read_text()
    assert "Readiness(app, cfg)" in text


def test_the_disclosure_sits_above_the_mic_button():
    """A reviewer must not be able to press the mic before reading the disclosure."""
    from pathlib import Path

    for rel in ("showcase/index-codex.html", "extras/showcase/index-codex.html"):
        html = Path(rel).read_text()
        assert html.index('id="privacy-line"') < html.index('id="listen"'), rel
