"""Two things the page must not do with what a person says.

The log is where transcripts land, and a transcript is data. Building it with `innerHTML`
means a sentence containing markup runs in the reviewer's browser - on the hosted instance,
which is open, that is anyone who can type. And a chip click is a typed turn, so the two
metric rows have to say n/a for it the same way the box does.
"""
from __future__ import annotations

import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "redwater" / "web" / "app.js"


def _function_body(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    depth, i = 0, source.index("{", start)
    for j in range(i, len(source)):
        if source[j] == "{":
            depth += 1
        elif source[j] == "}":
            depth -= 1
            if depth == 0:
                return source[i:j + 1]
    raise AssertionError(f"unclosed function {name}")


def _code_only(body: str) -> str:
    """Comments are allowed to name the thing the code must not do."""
    return "\n".join(line.split("//")[0] for line in body.splitlines())


def test_the_log_does_not_interpret_what_a_transcript_says():
    body = _code_only(_function_body(APP.read_text(), "log"))
    assert "innerHTML" not in body, (
        "the log builds its line with innerHTML, so a transcript containing markup runs")
    assert "textContent" in body or "createTextNode" in body


def test_a_chip_click_is_marked_as_a_typed_turn():
    source = APP.read_text()
    block = source[source.index('.querySelectorAll(".chip")'):]
    block = block[:block.index("});") + 3]
    assert "typedTurn = true" in block, "a chip sends text, so the metric rows must say n/a"
    assert re.search(r'send\(\{ type: "text"', block)
