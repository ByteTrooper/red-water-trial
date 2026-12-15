"""Session paths the page depends on that nothing was exercising.

Each of these is a promise a reviewer can hit in a minute: the button stops a reply that is
already playing, a quiet room puts the device back to sleep, a second proposal does not leave
two approve buttons on screen, an unknown action id is an error rather than a crash, and an
unknown persona is refused instead of silently kept.
"""
from __future__ import annotations

import pytest

from redwater import personas
from redwater.brain import RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import IDLE, SPEAKING, Session

FOLLOW_UP = "Red Water, follow up for Ana to send the deck"


@pytest.fixture()
def session(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def types(events):
    return [e["type"] for e in events]


def test_the_button_stops_a_reply_that_is_already_playing(session):
    session.on_transcript("Red Water, summarise the meeting")
    assert session.state == SPEAKING
    out = session.on_button(t_ms=500.0)
    assert types(out) == ["stop"]
    assert out[0]["reason"] == "button"


def test_a_quiet_room_puts_it_back_to_sleep(session):
    session.on_transcript("Red Water, what did we decide?")
    session.on_speech_done()
    out = session.on_idle_timeout(t_ms=9000.0)
    assert types(out) == ["sleep"]
    assert session.state == IDLE


def test_an_idle_timeout_when_it_is_not_listening_says_nothing(session):
    assert session.on_idle_timeout() == [], "a timeout in the wrong state must not invent an event"


def test_a_second_proposal_takes_the_first_one_off_the_screen(session):
    first = next(e for e in session.on_transcript(FOLLOW_UP) if e["type"] == "tool_proposal")
    second = next(e for e in session.on_transcript("Red Water, remind me to call the vendor tomorrow")
                  if e["type"] == "tool_proposal")
    assert first["action"]["id"] != second["action"]["id"]
    pending = session.visible_actions().get("proposed")
    assert pending is not None, "the second proposal is not the one on screen"
    assert pending["id"] == second["action"]["id"], "the page would approve the older question"
    assert first["action"]["id"] != pending["id"]


def test_an_unknown_action_id_is_an_error_not_a_crash(session):
    out = session.on_approve("no-such-action")
    assert types(out) == ["error"]
    assert session.tools.tasks == []


def test_an_unknown_persona_is_refused_and_the_current_one_stays(session):
    before = session.persona
    out = session.on_persona("astronaut")
    assert types(out) == ["error"]
    assert session.persona == before
    assert session.on_persona("pm")[0]["type"] != "error"
    assert session.persona == "pm"
    assert session.persona in personas.SOULS
