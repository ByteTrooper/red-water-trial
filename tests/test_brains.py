import io
import json
import urllib.error

import pytest

from redwater import brain as B
from redwater.config import Config
from redwater.session import Session

KEY = "sk-test-not-a-real-key"


class Fake:
    """Stands in for urlopen; records every URL so tests can prove where text went."""

    def __init__(self, result):
        self.result, self.urls = result, []

    def __call__(self, req, timeout=None):
        self.urls.append(req.full_url)
        if isinstance(self.result, Exception):
            raise self.result
        return io.BytesIO(json.dumps(self.result).encode())


def http(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(b""))


OLLAMA_OK = {"message": {"content": "Decided: ship Friday."}}
HOSTED_OK = {"choices": [{"message": {"content": "Decided: ship Friday."}}]}


def turns(brain):
    brain.observe("a", "We decided to ship on Friday.")
    return brain


@pytest.fixture
def fake(monkeypatch):
    def install(result):
        f = Fake(result)
        monkeypatch.setattr(B.urllib.request, "urlopen", f)
        return f
    return install


def test_rules_makes_no_network_call(fake):
    f = fake(OSError("must not be called"))
    r = turns(B.build("rules")).respond("give me a summary")
    assert f.urls == [] and r.used == "rules" and r.fallback is None


def test_ollama_success_never_touches_a_hosted_url(fake, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    f = fake(OLLAMA_OK)
    r = turns(B.build("ollama")).respond("give me a summary")
    assert (r.used, r.fallback, r.text) == ("ollama", None, "Decided: ship Friday.")
    assert all(u.startswith("http://127.0.0.1:11434") for u in f.urls)


@pytest.mark.parametrize("err,reason", [
    (urllib.error.URLError(ConnectionRefusedError()), "unreachable"),
    (http(404), "model_missing"),
    (TimeoutError(), "timeout"),
    (urllib.error.URLError(TimeoutError()), "timeout"),
])
def test_ollama_failures_fall_back_to_rules(fake, err, reason):
    fake(err)
    r = turns(B.build("ollama")).respond("give me a summary")
    assert r.engine == "ollama" and r.used == "rules" and r.fallback == reason
    assert "Decided" in r.text  # the rules summary, conversation intact


def test_hosted_without_key_makes_no_call(fake, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    f = fake(OSError("must not be called"))
    r = turns(B.build("hosted")).respond("give me a summary")
    assert f.urls == [] and r.fallback == "no_key" and r.used == "rules"


@pytest.mark.parametrize("code,reason", [(401, "auth"), (429, "quota"), (500, "error")])
def test_hosted_http_errors(fake, monkeypatch, code, reason):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    fake(http(code))
    assert turns(B.build("hosted")).respond("give me a summary").fallback == reason


def test_hosted_success_and_key_stays_out_of_output(fake, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    f = fake(HOSTED_OK)
    r = turns(B.build("hosted")).respond("give me a summary")
    assert r.used == "hosted" and f.urls == [B.HostedBrain.ENDPOINTS["groq"][0]]
    assert KEY not in json.dumps(r.info()) + r.text + json.dumps(B.HostedBrain().status())


def test_llm_never_proposes_an_action_rules_does(fake):
    f = fake(OSError("must not be called"))
    r = turns(B.build("ollama")).respond("follow up to send the budget")
    assert r.tool_call and r.used == "rules" and f.urls == []


def test_session_requires_approval_with_an_llm_engine(fake):
    fake(OLLAMA_OK)
    s = Session(Config(), brain=B.build("ollama"), mode="after")
    ev = s.on_transcript("Red Water, follow up to send the budget", 0)
    prop = next(e for e in ev if e["type"] == "tool_proposal")
    assert prop["action"]["state"] == "proposed"
    speak = next(e for e in ev if e["type"] == "speak")
    assert speak["brain"]["engine"] == "ollama"


def test_context_is_capped():
    b = B.build("ollama")
    for i in range(50):
        b.observe("a", f"line {i} " + "x" * 300)
    t = b._transcript()
    assert len(t) <= B.MAX_CHARS and "line 49" in t and "line 0 " not in t


def test_bad_model_name_is_replaced():
    assert B.OllamaBrain(model="x; rm -rf /").model == "qwen2.5:1.5b"


def test_check_reports_missing_model(fake):
    fake({"models": [{"name": "llama3:latest"}]})
    c = B.OllamaBrain(model="qwen2.5:1.5b").check()
    assert c["available"] and not c["model_present"]


def test_server_brain_endpoint_and_switch(tmp_path, served_app, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("websockets")
    import asyncio
    import urllib.request as ur

    import websockets

    from redwater.server import create_app
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    log = tmp_path / "m.jsonl"
    log.write_text("")
    server, port = served_app(create_app(Config(log_path=str(log))))
    body = ur.urlopen(f"http://127.0.0.1:{port}/brain").read().decode()
    info = json.loads(body)
    assert KEY not in body and info["engines"]["hosted"]["configured"] is True
    assert "base_url" not in info["engines"]["ollama"]
    assert info["active"] == "rules" and info["engines"]["hosted"]["off_device"] is True

    async def go():
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await ws.send(json.dumps({"type": "hello", "client_id": "t1"}))
            await ws.recv()
            await ws.send(json.dumps({"type": "brain", "engine": "bogus"}))
            bad = json.loads(await ws.recv())
            await ws.send(json.dumps({"type": "brain", "engine": "rules"}))
            ok = json.loads(await ws.recv())
            await ws.send(json.dumps({"type": "text", "text": "Red Water, give me a summary"}))
            seen = []
            for _ in range(8):
                ev = json.loads(await asyncio.wait_for(ws.recv(), 5))
                seen.append(ev["type"])
                if ev["type"] == "turn_timing":
                    return bad, ok, ev, seen
            return bad, ok, None, seen
    bad, ok, timing, seen = asyncio.run(go())
    assert bad["ready"] is False and ok["ready"] is True
    assert timing and timing["brain"]["used"] == "rules" and "brain_ms" in timing


def test_direct_question_skips_pm_style(fake):
    b = B.build("ollama")
    b.observe("a", "Dana owns the pricing page.")
    seen = {}
    b._call = lambda system, user, n: seen.update(system=system, n=n) or "Dana."
    b.respond("who owns the pricing page and what is the risk")
    assert "PM mode" not in seen["system"] and "direct question" in seen["system"] and seen["n"] == 120


def test_short_model_recap_retains_attributed_follow_up(fake):
    fake(OLLAMA_OK)
    b = turns(B.build("ollama"))
    b.observe("user", "Ben owns the budget review by Thursday.")
    reply = b.respond("Summarise the meeting.")
    assert "Friday" in reply.text and "Ben owns the budget review by Thursday" in reply.text


def test_hosted_chain_uses_sarvam_when_groq_is_rate_limited(monkeypatch):
    """A 429 from the first provider is not the end of the turn: the second model answers."""
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-key-for-test")
    calls = []

    def post(self, url, body, headers):
        calls.append(url)
        if "groq" in url:
            raise http(429)
        return HOSTED_OK

    monkeypatch.setattr(B.HostedBrain, "_post", post)
    r = turns(B.build("hosted")).respond("give me a summary")
    assert r.used == "hosted" and r.provider == "sarvam"
    assert r.fallback is None and "did not answer" not in r.text
    assert calls == [B.HostedBrain.ENDPOINTS["groq"][0], B.HostedBrain.ENDPOINTS["sarvam"][0]]
    assert r.info()["provider"] == "sarvam"


def test_hosted_chain_names_the_provider_that_answered(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-key-for-test")

    def post(self, url, body, headers):
        return HOSTED_OK

    monkeypatch.setattr(B.HostedBrain, "_post", post)
    r = turns(B.build("hosted")).respond("give me a summary")
    assert r.used == "hosted" and r.provider == "groq" and r.fallback is None


def test_hosted_chain_falls_back_to_rules_only_when_every_model_failed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-key-for-test")
    calls = []

    def post(self, url, body, headers):
        calls.append(url)
        raise http(429)

    monkeypatch.setattr(B.HostedBrain, "_post", post)
    r = turns(B.build("hosted")).respond("give me a summary")
    assert r.used == "rules" and r.fallback == "quota" and r.provider is None
    assert len(calls) == 2 and "did not answer" in r.text
