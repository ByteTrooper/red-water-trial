"""The page and its script must agree on every element id.

A typo here is invisible in review and fatal at runtime: the button simply does
nothing. This is the cheapest possible guard, and it caught the `btn-undo` wiring
while the client was being written.
"""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "redwater" / "web"


def ids_in_html() -> set[str]:
    return set(re.findall(r'id="([^"]+)"', (WEB / "index.html").read_text()))


def ids_used_by_js() -> set[str]:
    js = (WEB / "app.js").read_text()
    return set(re.findall(r'\$\("([^"]+)"\)', js))


def test_every_id_the_script_reaches_exists_in_the_page():
    missing = ids_used_by_js() - ids_in_html()
    assert not missing, f"app.js references ids that index.html does not define: {missing}"


def test_the_metrics_panel_shows_every_number_the_brief_names():
    html = (WEB / "index.html").read_text().lower()
    for needle in ("response time", "stop time", "interruptions", "reconnects", "false wakes"):
        assert needle in html, f"the on-screen metrics panel does not show {needle!r}"


def test_the_client_reports_both_timings():
    js = (WEB / "app.js").read_text()
    assert '"first_audio"' in js, "response time is measured from the first sound out"
    assert '"stop_ack"' in js, "stop time is measured when the speaker is quiet"
