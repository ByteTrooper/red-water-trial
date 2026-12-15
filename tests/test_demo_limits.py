"""What the demo's door and its ceiling do with the environment they are given.

These three functions are the only thing between a public URL and a free host spending
somebody's API keys, and nothing tested them. Each one is read from a string an operator
typed into a dashboard, so the interesting cases are the typos, not the happy path.
"""
from __future__ import annotations

import asyncio
import base64
import json

import pytest

from redwater import basicauth


@pytest.mark.parametrize("value", ["off", "OFF", " off ", "open", "none", "0", "false", "no"])
def test_the_login_opens_only_when_the_environment_says_so(value):
    assert basicauth.auth_enabled({basicauth.AUTH_VAR: value}) is False


@pytest.mark.parametrize("value", ["on", "yes", "1", "", "offf", "of", "closed", "true"])
def test_anything_else_keeps_the_login_on(value):
    """A typo must keep the door shut, not open it: this is the failing-closed half."""
    assert basicauth.auth_enabled({basicauth.AUTH_VAR: value}) is True


def test_no_setting_at_all_keeps_the_login_on():
    assert basicauth.auth_enabled({}) is True


def test_the_ceiling_defaults_to_sixty_turns():
    """Sixty an hour, because the ceiling is per address and a panel shares one address."""
    assert basicauth.turn_limit({}) == 60
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "25"}) == 25


def test_an_unreadable_ceiling_falls_back_to_the_default():
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "ten"}) == 60
    assert basicauth.turn_limit({basicauth.TURNS_VAR: ""}) == 60


def test_a_negative_ceiling_falls_back_instead_of_turning_the_limit_off():
    """`-5` used to become 0, and 0 means no ceiling at all: a typo that spends money."""
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "-5"}) == 60


def test_the_day_cap_defaults_to_two_hundred_and_falls_back_the_same_way():
    assert basicauth.daily_turns({}) == 200
    assert basicauth.daily_turns({basicauth.DAILY_VAR: "50"}) == 50
    assert basicauth.daily_turns({basicauth.DAILY_VAR: "lots"}) == 200
    assert basicauth.daily_turns({basicauth.DAILY_VAR: "-1"}) == 200


def test_zero_is_the_documented_way_to_turn_the_ceiling_off():
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "0"}) == 0


def test_the_window_defaults_to_an_hour_and_never_goes_below_a_minute():
    assert basicauth.window_seconds({}) == 3600.0
    assert basicauth.window_seconds({basicauth.WINDOW_VAR: "120"}) == 120.0
    assert basicauth.window_seconds({basicauth.WINDOW_VAR: "10"}) == 60.0
    assert basicauth.window_seconds({basicauth.WINDOW_VAR: "an hour"}) == 3600.0


def test_a_ceiling_of_zero_lets_every_turn_through():
    limit = basicauth.TurnLimit(app=None, turns=0, window_s=3600.0, clock=lambda: 0.0)
    assert all(limit.take("1.2.3.4")[0] for _ in range(50))


def test_the_ceiling_counts_one_address_and_not_another():
    now = [0.0]
    limit = basicauth.TurnLimit(app=None, turns=2, window_s=60.0, clock=lambda: now[0])
    assert limit.take("a")[0] and limit.take("a")[0]
    allowed, wait = limit.take("a")
    assert allowed is False and wait >= 1
    assert limit.take("b")[0] is True
    now[0] = 61.0                       # the window passes
    assert limit.take("a")[0] is True


def test_audio_is_counted_in_seconds_and_a_speech_end_is_a_turn():
    """Recognition is billed by the minute, and a microphone client never sends `text`."""
    limit = basicauth.TurnLimit(app=None, turns=10, window_s=3600.0, audio_s=60.0,
                                clock=lambda: 0.0)
    frame = base64.b64encode(b"\x00\x00" * 16000).decode()   # 1 s of int16 mono at 16 kHz
    assert limit.seconds_of_audio(frame) == pytest.approx(1.0, abs=0.01)
    assert limit.spend_audio("a", 30.0)[0] is True
    assert limit.spent_audio("a") == 30.0
    assert limit.spend_audio("a", 30.0)[0] is True
    allowed, wait = limit.spend_audio("a", 30.0)
    assert allowed is False and wait >= 1
    assert limit.spend_audio("b", 30.0)[0] is True, "one address does not spend another's budget"


def test_the_audio_budget_defaults_and_refuses_a_negative():
    assert basicauth.audio_budget({}) == 300.0
    assert basicauth.audio_budget({basicauth.AUDIO_VAR: "120"}) == 120.0
    assert basicauth.audio_budget({basicauth.AUDIO_VAR: "-1"}) == 300.0
    assert basicauth.audio_budget({basicauth.AUDIO_VAR: "a minute"}) == 300.0


def test_a_malformed_frame_counts_as_no_audio_rather_than_raising():
    limit = basicauth.TurnLimit(app=None, turns=10, window_s=3600.0, audio_s=60.0)
    assert limit.seconds_of_audio("not base64!!") == 0.0
    assert limit.seconds_of_audio("") == 0.0


def _run_one_turn(limit, who="1.2.3.4", text="hello"):
    """Send one turn through the limiter and report what the app got and the page saw."""
    got, sent = [], []

    async def app(scope, receive, send):
        got.append(await receive())

    limit.app = app

    async def send(message):
        sent.append(json.loads(message["text"]))

    scope = {"type": "websocket", "client": (who, 1), "headers": []}

    async def receive():
        return {"type": "websocket.receive", "text": json.dumps({"type": "text", "text": text})}

    asyncio.run(limit(scope, receive, send))
    return json.loads(got[0]["text"]), sent


def test_a_tripped_turn_ceiling_answers_anyway_from_the_free_path():
    """A reviewer told what still works keeps going; one told to come back later stops."""
    limit = basicauth.TurnLimit(app=None, turns=1, window_s=3600.0, clock=lambda: 0.0,
                               daily=0)
    first, sent_first = _run_one_turn(limit)
    assert "free" not in first and sent_first == []

    second, sent_second = _run_one_turn(limit)
    assert second.get("free") is True, "the turn must still be answered"
    notice = next(m for m in sent_second if m.get("type") == "limited")
    assert notice["free"] is True
    assert "cost nothing" in notice["text"]
    assert "minute" in notice["text"], "an hourly ceiling must say when the paid ones return"


def test_the_day_cap_degrades_every_address_not_just_the_one_that_spent_it():
    limit = basicauth.TurnLimit(app=None, turns=60, window_s=3600.0, clock=lambda: 0.0,
                                daily=1)
    assert "free" not in _run_one_turn(limit, who="1.1.1.1")[0]
    other, sent = _run_one_turn(limit, who="2.2.2.2")
    assert other.get("free") is True
    notice = next(m for m in sent if m.get("type") == "limited")
    assert "today" in notice["text"] and "tomorrow" in notice["text"]


def test_the_audio_ceiling_refuses_and_says_what_still_works():
    """Audio is the one ceiling with no free path: recognition is what costs money."""
    got, sent = [], []

    async def app(scope, receive, send):
        got.append(await receive())

    async def send(message):
        sent.append(json.loads(message["text"]))

    limit = basicauth.TurnLimit(None, turns=60, window_s=3600.0, clock=lambda: 0.0,
                                audio_s=1.0, daily=0)
    frame = base64.b64encode(b"\x00\x00" * 16000).decode()

    async def receive():
        return {"type": "websocket.receive",
                "text": json.dumps({"type": "audio", "pcm": frame})}

    limit.app = app
    scope = {"type": "websocket", "client": ("1.2.3.4", 1), "headers": []}
    asyncio.run(limit(scope, receive, send))
    asyncio.run(limit(scope, receive, send))
    notice = next(m for m in sent if m.get("type") == "limited")
    assert notice["free"] is False
    assert "typing still works" in notice["text"]
    assert json.loads(got[-1]["text"])["type"] == "noop", "a refused frame is not transcribed"
