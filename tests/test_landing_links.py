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
