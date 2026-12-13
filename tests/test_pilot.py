"""Exercise the private preview without an identity provider or any real credentials."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
jwt = pytest.importorskip("jwt")
rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from redwater.access import Access  # noqa: E402
from redwater.config import Config  # noqa: E402
from redwater.pilot import Pilot  # noqa: E402

ORIGIN = "https://voice.example.org"
HEADER = "cf-access-jwt-assertion"


@pytest.fixture(scope="module")
def signing():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture()
def policy(signing, monkeypatch):
    access = Access("example", "pilot", "one@example.org,two@example.org", ORIGIN)
    monkeypatch.setattr(access.jwks, "get_signing_key",
                        lambda kid: SimpleNamespace(key=signing.public_key()))
    return access


@pytest.fixture()
def login(signing, policy):
    def issue(subject="one", **overrides):
        now = int(time.time())
        claims = {"aud": ["pilot"], "iss": policy.issuer, "type": "app",
                  "exp": now + 60, "iat": now, "sub": subject,
                  "email": f"{subject}@example.org", **overrides}
        return {HEADER: jwt.encode(claims, signing, algorithm="RS256", headers={"kid": "test"}),
                "origin": ORIGIN}
    return issue


@pytest.fixture()
def site(tmp_path):
    for asset in ("js/mic-worklet.js", "img/enclosure_assembly.png", "js/app.js"):
        path = tmp_path / asset
        path.parent.mkdir(exist_ok=True)
        path.write_text("asset")
    (tmp_path / "index-codex.html").write_text(
        '<head></head><script src="js/app.js"></script>'
        '<!-- local:start -->local diagnostics<!-- local:end -->')
    (tmp_path / "private.py").write_text("excluded")
    return tmp_path


@pytest.fixture()
def app(site, policy):
    return Pilot(site, Config(endpoint="browser", log_path=str(site / "pilot.jsonl")), policy)


def test_review_rejects_incomplete_configuration_and_remote_adapters(site, policy):
    for args in (("", "", "", ""), ("team", "aud", "*@example.org", ORIGIN),
                 ("team", "aud", "one@example.org", "http://localhost")):
        with pytest.raises(ValueError):
            Access(*args)
    with pytest.raises(ValueError):
        Pilot(site, Config(llm="hosted"), policy)


def test_missing_invalid_expired_and_uninvited_fail_closed(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        for headers in ({}, {HEADER: "not-signed"}, login(exp=1), login(aud="different"),
                        login(iss="https://other.example.org"), login("other"), login(type="org")):
            assert client.get("/", headers=headers).status_code == 403
        assert client.get("https://other.example.org/", headers=login()).status_code == 403


def test_wrong_signature_is_rejected(policy, login, monkeypatch):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(policy.jwks, "get_signing_key",
                        lambda kid: SimpleNamespace(key=other.public_key()))
    assert policy.verify(login()[HEADER]) is None


def test_site_allowlist_and_no_private_routes(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        for path in ("/", "/js/app.js", "/brain", "/metrics/raw"):
            assert client.get(path).status_code == 403
        home = client.get("/", headers=login())
        assert 'content="review"' in home.text and "local diagnostics" not in home.text
        assert "no-store" in home.headers["cache-control"]
        assert "frame-ancestors 'none'" in home.headers["content-security-policy"]
        assert client.get("/js/app.js", headers=login()).text == "asset"
        for path in ("/metrics/raw", "/metrics/summary", "/device/", "/docs", "/openapi.json",
                     "/health", "/private.py", "/static/app.js", "/js/%2e%2e/private.py"):
            assert client.get(path, headers=login()).status_code == 404
        assert set(client.get("/brain?check=1", headers=login()).json()["engines"]) == {"rules"}


def test_socket_requires_signed_invite_and_the_exact_browser_origin(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        for headers in ({"origin": ORIGIN}, {**login(), "origin": "https://elsewhere.example"},
                        login("stranger"), login(exp=1), {HEADER: login()[HEADER]}):
            with pytest.raises(WebSocketDisconnect), client.websocket_connect(
                    "wss://voice.example.org/ws", headers=headers):
                pytest.fail("An unauthorised connection was accepted")


def connect(client, headers):
    return client.websocket_connect("wss://voice.example.org/ws", headers=headers)


def hello(ws):
    ws.send_json({"type": "hello", "client_id": "same-browser-id", "mode": "before"})
    ready = ws.receive_json()
    assert ready["type"] == "ready" and ready["mode"] == "after"
    return ready


def test_two_reviewers_cannot_inherit_each_others_session_even_with_same_id(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        with connect(client, login()) as ws:
            assert not hello(ws)["resumed_session"]
            ws.send_json({"type": "text", "text": "We decided to ship Friday."})
            assert ws.receive_json()["type"] == "ignored"
        with connect(client, login("two")) as ws:
            assert not hello(ws)["resumed_session"]
            ws.send_json({"type": "brain", "engine": "hosted"})
            assert not ws.receive_json()["ready"]
            ws.send_json({"type": "text", "text": "Red Water, what did we decide?"})
            assert [ws.receive_json()["type"] for _ in range(2)] == ["wake", "thinking"]
            assert "Nothing decided" in ws.receive_json()["text"]
        with connect(client, login()) as ws:
            assert hello(ws)["resumed_session"]
            ws.send_json({"type": "text", "text": "Red Water, what did we decide?"})
            assert [ws.receive_json()["type"] for _ in range(2)] == ["wake", "thinking"]
            assert "Friday" in ws.receive_json()["text"]
            assert ws.receive_json()["type"] == "turn_timing"
            ws.send_json({"type": "clear"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()
        with connect(client, login()) as ws:
            assert not hello(ws)["resumed_session"]
    assert not app.connected
    assert "Friday" not in app.voice.state.metrics.path.read_text() if app.voice.state.metrics.path.exists() else True


def test_review_disallows_diagnostic_events_and_limits_sockets(app, login):
    with TestClient(app, base_url=ORIGIN) as client, connect(client, login()) as ws:
        hello(ws)
        with connect(client, login()):
            with pytest.raises(WebSocketDisconnect), connect(client, login()):
                pytest.fail("third connection")
        ws.send_json({"type": "heard", "sentence": "do not log"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_local_pilot_uses_loopback_without_external_identity(site):
    app = Pilot(site, Config(stt="injected", endpoint="browser", log_path=str(site / "m.jsonl")))
    with TestClient(app, base_url="http://127.0.0.1:8795") as client:
        assert 'content="local"' in client.get("/").text
        assert client.get("/private.py").status_code == 404
        assert client.get("http://other.example/").status_code == 403
        with client.websocket_connect("ws://127.0.0.1:8795/ws",
                                      headers={"origin": "http://127.0.0.1:8795"}) as ws:
            ws.send_json({"type": "hello"})
            assert ws.receive_json()["type"] == "ready"


def test_notes_are_scoped_and_exclude_the_request(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        with connect(client, login()) as ws:
            hello(ws)
            ws.send_json({"type": "text", "text": "Ana owns the budget. Red Water, recap."})
            assert [ws.receive_json()["type"] for _ in range(4)] == ["wake", "thinking", "speak", "turn_timing"]
            ws.send_json({"type": "recap"})
            assert ws.receive_json()["groups"] == {"Follow-ups": ["Ana owns the budget"]}
        with connect(client, login("two")) as ws:
            hello(ws)
            ws.send_json({"type": "recap"})
            assert ws.receive_json()["groups"] == {}


@pytest.mark.parametrize("binary", [True, False])
def test_review_releases_socket_after_invalid_payload(app, login, binary):
    with TestClient(app, base_url=ORIGIN) as client:
        with connect(client, login()) as ws:
            hello(ws)
            if binary:
                ws.send_bytes(b"invalid")
            else:
                ws.send_text(" " * 16385)
            with pytest.raises(WebSocketDisconnect) as closed:
                ws.receive_json()
            assert closed.value.code == 1008
        assert not app.connected


def test_server_forgets_meeting_after_reconnect_window(app, login):
    app.voice.state.cfg.session_buffer_s = 0.05
    with TestClient(app, base_url=ORIGIN) as client:
        with connect(client, login()) as ws:
            hello(ws)
            ws.send_json({"type": "text", "text": "We decided on Friday."})
            assert ws.receive_json()["type"] == "ignored"
        time.sleep(0.1)
        with connect(client, login()) as ws:
            assert not hello(ws)["resumed_session"]
            ws.send_json({"type": "recap"})
            assert ws.receive_json()["groups"] == {}


def test_quiet_replies_and_clip_search_are_isolated(app, login, monkeypatch):
    calls = []

    def transcribe(pcm, *, beam_size=1):
        calls.append(beam_size)
        return "Red Water, recap."

    monkeypatch.setattr(app.voice.state.stt, "transcribe", transcribe)
    with TestClient(app, base_url=ORIGIN) as client:
        for reviewer, muted in (("one", True), ("two", False)):
            with connect(client, login(reviewer)) as ws:
                hello(ws)
                if muted:
                    ws.send_json({"type": "output", "text_only": True})
                ws.send_json({"type": "audio", "pcm": "AAA=", "clip": muted})
                ws.send_json({"type": "speech_end", "careful": True})
                events = [ws.receive_json() for _ in range(6)]
                assert events[-1]["type"] == "turn_timing"
                assert events[-1]["text_only"] is muted
                assert events[-2].get("text_only", False) is muted
                if muted:
                    assert events[-1]["tts_ms"] == 0 and "audio" not in events[-2]
    assert calls == [3, 1]


def test_capture_preference_is_per_meeting_and_survives_resume(app, login):
    with TestClient(app, base_url=ORIGIN) as client:
        with connect(client, login()) as ws:
            assert hello(ws)["capture_notes"]
            ws.send_json({"type": "capture", "enabled": False})
            assert ws.receive_json() == {"type": "capture", "enabled": False}
            ws.send_json({"type": "text", "text": "We decided on Tuesday."})
            assert ws.receive_json()["type"] == "ignored"
        with connect(client, login("two")) as ws:
            assert hello(ws)["capture_notes"]
        with connect(client, login()) as ws:
            assert not hello(ws)["capture_notes"]
            ws.send_json({"type": "capture", "enabled": "yes"})
            assert not ws.receive_json()["enabled"]
            ws.send_json({"type": "capture", "enabled": True})
            assert ws.receive_json()["enabled"]
            ws.send_json({"type": "text", "text": "We decided on Thursday."})
            assert ws.receive_json()["type"] == "ignored"
            ws.send_json({"type": "recap"})
            assert ws.receive_json()["groups"] == {"Decisions": ["We decided on Thursday"]}
