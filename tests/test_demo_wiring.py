"""The hosted demo's own guard rails.

demo.py is what runs on the free host, and its refusals are the ones nobody sees until they
are wrong: an origin that is not stated, a login that silently opens, a turn limit that is
skipped when the door is open. Each of those would cost real quota or serve a page to anyone
who sends the right Host header, and none of them are covered by the page's own tests.
"""
from __future__ import annotations

import pytest

from redwater import demo


@pytest.fixture()
def no_env(monkeypatch):
    for name in ("REDWATER_DEMO_ORIGIN", "RENDER_EXTERNAL_URL", "REDWATER_REVISION",
                 "RENDER_GIT_COMMIT", "RAILWAY_GIT_COMMIT_SHA", "REDWATER_DEMO_AUTH"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_it_refuses_to_serve_without_an_origin(no_env):
    """Without a stated origin there is no Host header it can trust."""
    with pytest.raises(demo.MissingOrigin) as err:
        demo.origin({})
    assert "REDWATER_DEMO_ORIGIN" in str(err.value)


def test_an_origin_that_is_not_http_is_refused(no_env):
    with pytest.raises(demo.MissingOrigin):
        demo.origin({"REDWATER_DEMO_ORIGIN": "ftp://example.org"})


def test_the_stated_origin_wins_and_a_trailing_slash_is_dropped(no_env):
    assert demo.origin({"RENDER_EXTERNAL_URL": "https://hosted.example"}) == "https://hosted.example"
    assert demo.origin({"REDWATER_DEMO_ORIGIN": "https://mine.example/",
                        "RENDER_EXTERNAL_URL": "https://hosted.example"}) == "https://mine.example"


def test_the_revision_is_the_commit_that_is_running(no_env):
    """The page prints this, so a stale or whole-hash value is a wrong claim on screen."""
    assert demo._revision(), "no variables and no git: it must still say something"
    no_env.setenv("RENDER_GIT_COMMIT", "abcdef1234567890")
    assert demo._revision() == "abcdef1"
    no_env.setenv("REDWATER_REVISION", "1234567890")
    assert demo._revision() == "1234567", "the host's own variable wins over the deploy commit"


class _StubPilot:
    def __init__(self, *a, **k):
        self.args = a
        self.kwargs = k


def test_the_turn_limit_is_on_even_when_the_door_is_open(no_env, monkeypatch, tmp_path):
    """An open page still spends the paid answers, so the ceiling cannot depend on the login."""
    monkeypatch.setattr(demo, "Pilot", _StubPilot)
    no_env.setenv("REDWATER_DEMO_AUTH", "off")
    app, pilot = demo.build_app(tmp_path, _cfg(tmp_path), "", "", "https://demo.example")
    chain = []
    node = app
    while hasattr(node, "app"):
        chain.append(type(node).__name__)
        node = node.app
    assert "TurnLimit" in chain, f"the hosted demo served with no turn limit: {chain}"
    assert "BasicAuth" not in chain, "the door was meant to be open"
    assert isinstance(pilot, _StubPilot)


def test_the_login_is_in_the_chain_when_it_is_on(no_env, monkeypatch, tmp_path):
    monkeypatch.setattr(demo, "Pilot", _StubPilot)
    app, _ = demo.build_app(tmp_path, _cfg(tmp_path), "u", "p", "https://demo.example")
    chain = []
    node = app
    while hasattr(node, "app"):
        chain.append(type(node).__name__)
        node = node.app
    assert chain[:2] == ["SignOut", "Readiness"], chain
    assert "HealthFirst" in chain, "/health has to answer before the login, or a keep-awake ping fails"
    assert "TurnLimit" in chain and "BasicAuth" in chain, chain


def _cfg(tmp_path):
    from redwater.config import Config
    return Config(log_path=str(tmp_path / "metrics.jsonl"))
