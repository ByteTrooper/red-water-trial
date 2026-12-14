"""What the demo's door and its ceiling do with the environment they are given.

These three functions are the only thing between a public URL and a free host spending
somebody's API keys, and nothing tested them. Each one is read from a string an operator
typed into a dashboard, so the interesting cases are the typos, not the happy path.
"""
from __future__ import annotations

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


def test_the_ceiling_defaults_to_ten_turns():
    assert basicauth.turn_limit({}) == 10
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "25"}) == 25


def test_an_unreadable_ceiling_falls_back_to_the_default():
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "ten"}) == 10
    assert basicauth.turn_limit({basicauth.TURNS_VAR: ""}) == 10


def test_a_negative_ceiling_falls_back_instead_of_turning_the_limit_off():
    """`-5` used to become 0, and 0 means no ceiling at all: a typo that spends money."""
    assert basicauth.turn_limit({basicauth.TURNS_VAR: "-5"}) == 10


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
