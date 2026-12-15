"""The landing page has to lead a reviewer to the device page.

`/pilot` exists because nobody guesses a URL: the device page used to sit at a name
no reviewer would type. That fix is undone the moment the landing page stops linking
to it, so the link is checked here rather than left to whoever edits the page next.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

LANDING = Path(__file__).resolve().parents[1] / "showcase" / "index-codex.html"


@pytest.fixture(scope="module")
def html():
    return LANDING.read_text(encoding="utf-8")


def test_the_landing_page_links_to_the_device_page(html):
    bodies = re.findall(r'<a[^>]*href="/pilot"[^>]*>(.*?)</a>', html, re.S)
    assert bodies, "the landing page does not link to /pilot"
    words = " ".join(re.sub(r"<[^>]+>", " ", body) for body in bodies).lower()
    assert "device" in words, f"the link does not say what it opens: {words!r}"


def test_the_link_sits_in_the_hero_and_survives_the_hosted_page(html):
    _, found, rest = html.partition("<header>")
    assert found, "the landing page has no header"
    hero = rest.split("</header>", 1)[0]
    assert 'href="/pilot"' in hero, "the device link belongs at the top, not below the fold"
    # the hosted page deletes everything between these markers, so a link inside one
    # would be invisible exactly where it is needed.
    for block in re.findall(r"<!-- local:start -->.*?<!-- local:end -->", html, re.S):
        assert 'href="/pilot"' not in block


def test_the_link_uses_the_name_the_route_was_introduced_with(html):
    assert 'href="/device/"' not in html, "new links point at /pilot; /device/ only stays for old ones"


def test_the_two_pages_name_the_same_actions_the_same_way():
    """A reviewer meets two pages; one action must not have two names across them."""
    landing = LANDING.read_text(encoding="utf-8")
    device = (LANDING.parents[1] / "redwater" / "web" / "index.html").read_text(encoding="utf-8")
    for label in ("Start listening", "Call it (no mic)"):
        assert label in landing, f"the landing page does not say {label!r}"
        assert label in device, f"the device page does not say {label!r}"
    for stale in ("Wake manually", "Call it (button)", "Start microphone"):
        assert stale not in landing, f"the landing page still says {stale!r}"
        assert stale not in device, f"the device page still says {stale!r}"


def test_the_two_buttons_on_the_landing_say_what_each_one_opens():
    """One scrolls to the demo on this page; the other leaves for the device page."""
    html = LANDING.read_text(encoding="utf-8")
    assert ">Try the voice demo</a>" in html
    assert ">Open the device page" in html
    for stale in ("Try live voice", "Try the working device"):
        assert stale not in html, stale


def test_both_pages_stop_a_reply_the_same_way():
    """Local playback first, then the server: either half alone leaves a leak."""
    root = LANDING.parents[1]
    landing_js = (root / "showcase" / "js" / "voice.js").read_text(encoding="utf-8")
    device_js = (root / "redwater" / "web" / "app.js").read_text(encoding="utf-8")
    assert "send('stop')" in landing_js
    assert 'send({ type: "stop" })' in device_js
    # local playback stops first: the landing cancels its scheduled sources, the device
    # page pauses its player; both cancel the speech-synthesis fallback as well
    assert "sources.forEach" in landing_js and "speechSynthesis.cancel()" in landing_js
    assert "state.player.pause()" in device_js and "speechSynthesis.cancel()" in device_js


def test_each_sample_clip_can_be_played_without_sending_it():
    """A reviewer choosing a clip has to be able to hear it first; playing must not send.

    The sentence has to name both controls, not just promise that one of them is safe: the
    arrow previews and the row sends, and a reader who cannot tell which is which stops to
    work it out at the worst moment.
    """
    html = LANDING.read_text(encoding="utf-8")
    assert "The play arrow previews here and sends nothing." in html, (
        "the page must say that the arrow plays without sending")
    assert "Pressing the row sends the clip to the recogniser." in html, (
        "the page must say which control sends")
    assert html.count('title="Send this clip through the recogniser"') >= 5
    assert html.count('aria-label="Play this clip here, it is not sent"') >= 5
    js = (LANDING.parents[1] / "showcase" / "js" / "voice.js").read_text(encoding="utf-8")
    assert "new Audio(b.dataset.src)" in js, "the round control plays the clip in the page"
    assert "playFile(null,b)" in js, "pressing the row still sends the clip"
