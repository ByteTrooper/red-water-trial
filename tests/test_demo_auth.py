"""The hosted demo: one shared login in front of the page and the voice socket.

Nothing here needs a real credential, a model or a network: the point is that a
missing configuration refuses to serve, and that no route or socket answers without
the login.
"""
from __future__ import annotations

import base64
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from redwater import basicauth  # noqa: E402
from redwater.basicauth import MissingCredentials, credentials  # noqa: E402
from redwater.config import Config  # noqa: E402
from redwater.demo import MissingOrigin, build_app, origin  # noqa: E402

ORIGIN = "https://demo.example.org"
USER, PASSWORD = "reviewer", "not-the-real-password"
LOGIN = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()


@pytest.fixture(autouse=True)
def no_failure_delay(monkeypatch):
    # The delay is real in production and pointless in a test suite.
    monkeypatch.setattr(basicauth, "FAILURE_DELAY_S", 0)


@pytest.fixture()
def site(tmp_path):
    for asset in ("js/mic-worklet.js", "img/enclosure_assembly.png", "js/app.js"):
        path = tmp_path / asset
        path.parent.mkdir(exist_ok=True)
        path.write_text("asset")
    (tmp_path / "index-codex.html").write_text(
        '<head></head><script src="js/app.js"></script>'
        '<a href="/cdn-cgi/access/logout">Sign out</a>'
        '<p>revision __REDWATER_REVISION__</p>'
        '<p data-hosted-disclosure="__REDWATER_MIC_DISCLOSURE__">Mic</p>'
        '<!-- local:start -->local diagnostics<!-- local:end -->')
    return tmp_path


@pytest.fixture()
def app(site):
    cfg = Config(endpoint="browser", log_path=str(site / "pilot.jsonl"))
    built, _ = build_app(site, cfg, USER, PASSWORD, ORIGIN)
    return built


@pytest.fixture()
def client(app):
    with TestClient(app, base_url=ORIGIN) as running:
        yield running


def test_credentials_have_no_default():
    for env in ({}, {"REDWATER_DEMO_USER": "someone"}, {"REDWATER_DEMO_PASSWORD": "secret"}):
        with pytest.raises(MissingCredentials) as caught:
            credentials(env)
        assert "REDWATER_DEMO_" in str(caught.value)
    assert credentials({"REDWATER_DEMO_USER": "a", "REDWATER_DEMO_PASSWORD": "b"}) == ("a", "b")


def test_origin_has_to_be_stated_and_be_an_origin():
    with pytest.raises(MissingOrigin):
        origin({})
    with pytest.raises(MissingOrigin):
        origin({"REDWATER_DEMO_ORIGIN": "demo.example.org"})
    assert origin({"RENDER_EXTERNAL_URL": ORIGIN + "/"}) == ORIGIN


def test_every_route_wants_the_login(client):
    for path in ("/", "/js/mic-worklet.js", "/brain", "/metrics/raw", "/metrics/summary",
                 "/device/", "/pilot", "/not-a-page"):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.headers["www-authenticate"].startswith("Basic"), path


def test_a_wrong_name_or_a_wrong_password_is_refused(client):
    assert client.get("/", auth=(USER, "wrong")).status_code == 401
    assert client.get("/", auth=("wrong", PASSWORD)).status_code == 401
    assert client.get("/", auth=(USER, "")).status_code == 401


def test_the_right_login_serves_the_review_page(client):
    response = client.get("/", auth=(USER, PASSWORD))
    assert response.status_code == 200
    page = response.text
    assert 'name="redwater-runtime" content="review"' in page
    assert "local diagnostics" not in page            # local-only blocks stay hidden
    assert 'href="/logout"' in page                    # no dead Cloudflare link
    assert "cdn-cgi" not in page
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_the_page_states_the_revision_it_was_built_from(site, monkeypatch):
    # The page is rendered when the app is built, so the revision has to be set first.
    monkeypatch.setenv("REDWATER_REVISION", "abc1234")
    cfg = Config(endpoint="browser", log_path=str(site / "pilot.jsonl"))
    built, _ = build_app(site, cfg, USER, PASSWORD, ORIGIN)
    with TestClient(built, base_url=ORIGIN) as fresh:
        page = fresh.get("/", auth=(USER, PASSWORD)).text
    assert "revision abc1234" in page
    assert "__REDWATER_REVISION__" not in page


def test_hosted_mic_disclosure_names_each_configured_provider(site, client, monkeypatch):
    review_page = client.get("/", auth=(USER, PASSWORD)).text
    assert 'data-hosted-disclosure=""' in review_page
    monkeypatch.setenv("REDWATER_HOSTED_PROVIDER", "groq")
    cfg = Config(stt="deepgram", llm="hosted", tts="sarvam", endpoint="browser",
                 log_path=str(site / "hosted.jsonl"))
    built, _ = build_app(site, cfg, USER, PASSWORD, ORIGIN, hosted=True)
    with TestClient(built, base_url=ORIGIN) as hosted:
        page = hosted.get("/", auth=(USER, PASSWORD)).text
    assert 'name="redwater-runtime" content="hosted"' in page
    assert "Room speech goes to the voice server before the wake phrase" in page
    assert "and to Deepgram for transcription" in page
    assert "recent meeting text to Groq" in page
    assert "Reply text goes to Sarvam for speech" in page
    assert "__REDWATER_MIC_DISCLOSURE__" not in page


def test_health_answers_without_the_login_and_says_nothing(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "stt" not in response.text and "commit" not in response.text


def test_sign_out_asks_for_the_login_again(client):
    assert client.get("/logout").status_code == 401


def test_the_socket_is_refused_without_the_login(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("wss://demo.example.org/ws", headers={"origin": ORIGIN}) as socket:
            socket.receive_text()


def test_the_socket_accepts_the_login(client):
    with client.websocket_connect("wss://demo.example.org/ws",
                                                 headers={"origin": ORIGIN, "authorization": LOGIN}) as socket:
        socket.send_json({"type": "hello", "client_id": "reviewer-tab", "mode": "before"})
        ready = socket.receive_json()
        assert ready["type"] == "ready"
        assert ready["review"] is True


def test_another_host_name_is_refused(app):
    with TestClient(app, base_url="https://somebody-else.example.net") as stranger:
        assert stranger.get("/", auth=(USER, PASSWORD)).status_code == 403


def test_switching_to_an_unavailable_provider_returns_the_servers_own_error(client):
    with client.websocket_connect("wss://demo.example.org/ws",
                                  headers={"origin": ORIGIN, "authorization": LOGIN}) as socket:
        socket.send_json({"type": "hello", "client_id": "providers", "mode": "before"})
        assert socket.receive_json()["type"] == "ready"
        socket.send_json({"type": "provider", "family": "tts", "id": "piper"})
        reply = socket.receive_json()
    assert reply["type"] == "provider"
    assert reply["ready"] is False
    assert reply["id"] == "piper"
    assert "piper" in reply["error"] or "package not installed" in reply["error"]
    assert reply["live"]["tts"] == "browser"      # nothing was switched
    assert "still using browser" in reply["note"]


def test_switching_to_an_available_provider_reports_what_is_live(client):
    with client.websocket_connect("wss://demo.example.org/ws",
                                  headers={"origin": ORIGIN, "authorization": LOGIN}) as socket:
        socket.send_json({"type": "hello", "client_id": "providers2", "mode": "before"})
        socket.receive_json()
        socket.send_json({"type": "provider", "family": "brain", "id": "rules"})
        reply = socket.receive_json()
    assert reply["ready"] is True and reply["live"]["brain"] == "rules"


def test_speech_provider_switch_only_changes_the_calling_socket(site, monkeypatch):
    from types import SimpleNamespace

    from redwater import server

    def stt_for(kind, model):
        return SimpleNamespace(name=kind, preload=lambda: None,
                               transcribe=lambda pcm: f"Red Water, what did we decide? {kind}")

    def tts_for(kind):
        return SimpleNamespace(name=kind, synthesize=lambda text: (kind.encode(), "audio/wav"))

    monkeypatch.setattr(server.Stt, "build", stt_for)
    monkeypatch.setattr(server.Tts, "build", tts_for)
    monkeypatch.setattr(server.providers, "reason_for", lambda *a: None)
    cfg = Config(stt="local", tts="browser", endpoint="browser",
                 log_path=str(site / "isolation.jsonl"))
    app, pilot = build_app(site, cfg, USER, PASSWORD, ORIGIN, hosted=True)

    def until(socket, kind):
        while True:
            message = socket.receive_json()
            if message["type"] == kind:
                return message

    def speak(socket):
        socket.send_json({"type": "audio", "pcm": "AAA="})
        socket.send_json({"type": "speech_end"})
        heard = until(socket, "transcript")["text"].split()[-1]
        voiced = base64.b64decode(until(socket, "speak")["audio"]).decode()
        return heard, voiced

    path = "wss://demo.example.org/ws"
    headers = {"origin": ORIGIN, "authorization": LOGIN}
    with (TestClient(app, base_url=ORIGIN) as client,
          client.websocket_connect(path, headers=headers) as first,
          client.websocket_connect(path, headers=headers) as second):
        for socket, cid in [(first, "tab-one"), (second, "tab-two")]:
            socket.send_json({"type": "hello", "client_id": cid})
            ready = until(socket, "ready")
            assert (ready["stt"], ready["tts"]) == ("local", "browser")
        for family, choice in [("stt", "deepgram"), ("tts", "sarvam")]:
            first.send_json({"type": "provider", "family": family, "id": choice})
            assert until(first, "provider")["ready"]
        assert speak(first) == ("deepgram", "sarvam")
        assert speak(second) == ("local", "browser")
    assert pilot.voice.state.stt.name == "local"
    assert pilot.voice.state.tts.name == "browser"


def test_readiness_names_each_component_and_fails_when_one_cannot_run(monkeypatch):
    from redwater import providers
    from redwater.basicauth import Readiness
    from redwater.config import Config

    # availability is a property of the machine (a package may not be installed here);
    # this test is about what readiness does with it, so it states the availability
    monkeypatch.setattr(providers, "reason_for",
                        lambda family, identifier, review: (
                            None if identifier != "vosk" else "package not installed: vosk"))

    class App:
        async def __call__(self, scope, receive, send):  # pragma: no cover - not reached
            raise AssertionError("readiness must answer before the app")

    cfg = Config.load()
    cfg.stt, cfg.tts, cfg.llm = "local", "browser", "rules"
    ready, body = Readiness(App(), cfg, review=False).report()
    assert ready and body["status"] == "ready"
    assert set(body["components"]) == {"recogniser", "voice", "brain"}

    cfg.stt = "vosk"  # a recogniser this build cannot run
    ready, body = Readiness(App(), cfg, review=False).report()
    assert not ready and body["status"] == "degraded"
    assert body["components"]["recogniser"]["ok"] is False
    assert body["components"]["recogniser"]["reason"]


def test_readiness_is_not_behind_the_login(monkeypatch):
    import asyncio

    from redwater import providers
    from redwater.basicauth import Readiness
    from redwater.config import Config

    # whether the local recogniser's package is installed on this machine is not what this
    # test is about, and a clone without the `stt` extra used to turn this red; state the
    # availability so the assertion is about the socket, not the machine
    monkeypatch.setattr(providers, "reason_for", lambda family, identifier, review: None)

    class App:
        async def __call__(self, scope, receive, send):  # pragma: no cover
            raise AssertionError("readiness must answer before the app")

    sent = []

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "path": "/ready", "method": "GET", "headers": []}
    cfg = Config.load()
    cfg.stt, cfg.tts, cfg.llm = "local", "browser", "rules"
    asyncio.run(Readiness(App(), cfg, review=False)(scope, None, send))
    assert sent[0]["status"] == 200
    body = json.loads(sent[1]["body"])
    assert body["status"] == "ready"
    assert set(body["components"]) == {"recogniser", "voice", "brain"}


def test_shared_demo_busy_close_is_readable_and_capacity_is_released(client):
    from contextlib import ExitStack

    from redwater.pilot import BUSY_CLOSE_CODE, SHARED_DEMO_SOCKETS

    path = "wss://demo.example.org/ws"
    headers = {"origin": ORIGIN, "authorization": LOGIN}
    with ExitStack() as remaining:
        for i in range(SHARED_DEMO_SOCKETS - 1):
            socket = remaining.enter_context(client.websocket_connect(path, headers=headers))
            socket.send_json({"type": "hello", "client_id": f"remaining-{i}"})
            assert socket.receive_json()["type"] == "ready"
        with client.websocket_connect(path, headers=headers) as last:
            last.send_json({"type": "hello", "client_id": "close-this"})
            assert last.receive_json()["type"] == "ready"
            with client.websocket_connect(path, headers=headers) as busy:
                with pytest.raises(WebSocketDisconnect) as refused:
                    busy.receive_json()
                # a named busy close, not an abnormal one: the page shows "in use" from it
                assert refused.value.code == BUSY_CLOSE_CODE
                assert "busy" in (refused.value.reason or "").lower()
        with client.websocket_connect(path, headers=headers) as retry:
            retry.send_json({"type": "hello", "client_id": "retry"})
            assert retry.receive_json()["type"] == "ready"


def test_shared_demo_idle_expires_without_application_messages(client, monkeypatch):
    from redwater import pilot

    monkeypatch.setattr(pilot, "SHARED_IDLE_SECONDS", 0.12)
    path = "wss://demo.example.org/ws"
    headers = {"origin": ORIGIN, "authorization": LOGIN}
    with client.websocket_connect(path, headers=headers) as socket:
        socket.send_json({"type": "hello", "client_id": "idle"})
        assert socket.receive_json()["type"] == "ready"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == pilot.IDLE_CLOSE_CODE
    with client.websocket_connect(path, headers=headers) as again:
        again.send_json({"type": "hello", "client_id": "next"})
        assert again.receive_json()["type"] == "ready"


def test_readiness_calls_an_unknown_voice_a_problem():
    """A one-character typo in REDWATER_TTS must not read as healthy."""
    from redwater.basicauth import Readiness
    from redwater.config import Config

    class App:
        async def __call__(self, scope, receive, send):  # pragma: no cover
            raise AssertionError("readiness must answer before the app")

    cfg = Config.load()
    cfg.stt, cfg.llm = "local", "rules"
    cfg.tts = "sarvam_stram"
    ready, body = Readiness(App(), cfg, review=False).report()
    assert not ready and body["status"] == "degraded"
    voice = body["components"]["voice"]
    assert voice["ok"] is False
    assert "sarvam_stram" in voice["reason"] and "sarvam_stream" in voice["reason"]


def test_the_door_opens_when_the_environment_says_so(site, monkeypatch):
    """REDWATER_DEMO_AUTH=off serves the page with no credentials at all."""
    monkeypatch.setenv("REDWATER_DEMO_ORIGIN", ORIGIN)
    monkeypatch.setenv("REDWATER_DEMO_USER", USER)
    monkeypatch.setenv("REDWATER_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("REDWATER_DEMO_AUTH", "off")
    app, _ = build_app(site, Config(), USER, PASSWORD, ORIGIN)
    anon = TestClient(app, base_url=ORIGIN)
    assert anon.get("/").status_code == 200
    # Health still answers without the login, and the page is the review page.
    assert anon.get("/health").status_code == 200


def test_the_login_stays_on_for_every_other_value(site, monkeypatch):
    monkeypatch.setenv("REDWATER_DEMO_ORIGIN", ORIGIN)
    monkeypatch.setenv("REDWATER_DEMO_USER", USER)
    monkeypatch.setenv("REDWATER_DEMO_PASSWORD", PASSWORD)
    for value in ("", "on", "offf", "0.0"):
        monkeypatch.setenv("REDWATER_DEMO_AUTH", value)
        app, _ = build_app(site, Config(), USER, PASSWORD, ORIGIN)
        assert TestClient(app, base_url=ORIGIN).get("/").status_code == 401


def test_the_turn_limit_refuses_the_eleventh_turn_with_a_sentence():
    """Ten turns an hour, then a message a person can read, not a hang."""
    import asyncio

    seen = []

    async def app(scope, receive, send):
        while True:
            message = await receive()
            if message.get("type") == "websocket.disconnect":
                return
            seen.append(message.get("text"))

    limit = basicauth.TurnLimit(app, turns=10, window_s=3600.0, clock=lambda: 0.0)
    sent = []

    async def send(message):
        sent.append(message)

    queue = [{"type": "websocket.receive", "text": '{"type":"text","text":"hello"}'}
             for _ in range(11)] + [{"type": "websocket.disconnect"}]

    async def receive():
        return queue.pop(0)

    asyncio.run(limit({"type": "websocket", "client": ("203.0.113.9", 51234)}, receive, send))

    assert len(seen) == 11, "every turn reaches the app, including the one over the ceiling"
    assert not any(t and '"noop"' in t for t in seen), "the eleventh turn is answered, not dropped"
    assert json.loads(seen[-1]).get("free") is True, "it is marked so the app answers it locally"
    notice = [m for m in sent if m.get("type") == "websocket.send"]
    assert len(notice) == 1
    body = notice[0]["text"]
    assert '"limited"' in body and '"free": true' in body
    assert "cost nothing" in body and "built-in rules" in body


def test_the_pilot_page_is_served_next_to_the_landing_page(client):
    """Two pages, one service: the landing page makes the case, /pilot shows it working.

    The pilot page is the one the local build serves at `/` (`redwater/web`), with the
    metric rows and the typed-input box. It used to be reachable only as `/device/`,
    which is not a name anyone would guess.
    """
    landing = client.get("/", auth=(USER, PASSWORD))
    assert landing.status_code == 200
    assert 'name="redwater-runtime" content="review"' in landing.text

    for path in ("/pilot", "/device/"):
        pilot = client.get(path, auth=(USER, PASSWORD))
        assert pilot.status_code == 200, path
        assert 'id="btn-connect"' in pilot.text, path
        assert "Call it (no mic)" in pilot.text, path
        assert "Measured on a machine" in pilot.text, path
        # the page measures stop time, so it has to be stoppable without a microphone
        assert 'id="btn-stop"' in pilot.text and "Stop reply" in pilot.text, path
    assert "redwater-runtime" not in client.get("/pilot", auth=(USER, PASSWORD)).text

    # the pilot page's own assets resolve through the same door
    for asset in ("/static/app.js", "/static/styles.css"):
        assert client.get(asset, auth=(USER, PASSWORD)).status_code == 200, asset


def test_a_free_turn_is_answered_without_asking_the_paid_voice(client):
    """Over a ceiling the turn still comes back; only the cloud voice is skipped.

    The limiter marks the turn `free`, and the app answers it from the local rules and
    sends no server speech, so the page speaks it itself. That is what makes the ceiling
    a fallback rather than a refusal, and it is the half the limiter's own tests cannot see.
    """
    path = "wss://demo.example.org/ws"
    headers = {"origin": ORIGIN, "authorization": LOGIN}

    def one_turn(extra: dict) -> list[dict]:
        events = []
        with client.websocket_connect(path, headers=headers) as socket:
            socket.send_json({"type": "hello", "client_id": "free-turn"})
            assert socket.receive_json()["type"] == "ready"
            socket.send_json({"type": "text", "text": "Red Water, what did we decide?", **extra})
            for _ in range(12):
                message = socket.receive_json()
                events.append(message)
                if message["type"] == "speak":
                    break
        return events

    paid = one_turn({})
    free = one_turn({"free": True})

    paid_speak = next(e for e in paid if e["type"] == "speak")
    free_speak = next(e for e in free if e["type"] == "speak")
    assert "tts_skipped" not in paid_speak
    assert free_speak.get("tts_skipped") == "free turn", free_speak
    assert not free_speak.get("audio"), "a free turn must not spend the cloud voice"
    assert free_speak["text"].strip(), "and it must still answer"
