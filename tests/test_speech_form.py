"""The voice gets text it can read; the transcript keeps what the model wrote."""
from pathlib import Path

from redwater.server import speech_form


def test_a_speak_event_gains_a_spoken_form():
    ev = {"type": "speak", "text": 'the \u201cdeck\u201d is due \u2014 Friday \u2192 done'}
    out = speech_form(dict(ev))
    assert out["text"] == ev["text"], "the transcript is untouched"
    assert out["speech"] == 'the "deck" is due, Friday to done'


def test_other_events_are_left_alone():
    ev = {"type": "thinking", "text": "a \u201cquote\u201d"}
    assert speech_form(dict(ev)) == ev


def test_the_page_speaks_the_spoken_form_when_it_is_there():
    for rel in ("showcase/js/voice.js", "extras/showcase/js/voice.js"):
        assert "say(e.speech||e.text" in Path(rel).read_text(), rel
