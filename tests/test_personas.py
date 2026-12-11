"""Souls: the switch must be visible and predictable."""
from redwater.personas import PM, SECRETARY, Router


def test_default_is_the_fast_one():
    assert Router().route("what's next?").soul == SECRETARY


def test_research_routes_to_pm():
    r = Router()
    route = r.route("research the competitors and propose a pricing plan")
    assert route.soul == PM and route.switched is True


def test_named_switch_is_explicit():
    r = Router()
    route = r.route("switch to pm and tell me the business impact")
    assert route.soul == PM and "named" in route.reason


def test_secretary_cues_come_back():
    r = Router()
    r.route("propose a strategy")
    route = r.route("what did we decide?")
    assert route.soul == SECRETARY


def test_switch_is_reported_not_silent():
    r = Router()
    assert r.route("summarise").switched is False
    assert r.route("as a pm, what is the risk").switched is True
