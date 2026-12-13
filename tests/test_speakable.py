"""What a model writes is not what a voice should read out."""
from redwater.tts import Tts, speakable


def test_curly_quotes_and_apostrophes_are_straightened():
    assert speakable("It\u2019s \u201cfine\u201d") == 'It\'s "fine"'


def test_arrows_and_symbols_do_not_reach_the_voice():
    assert speakable("step 1 \u2192 step 2") == "step 1 to step 2"
    assert speakable("5 \u00d7 3") == "5 by 3"
    assert speakable("wait \u2022 then go") == "wait then go"


def test_em_dash_becomes_a_comma_and_nothing_doubles():
    assert speakable("the deck \u2014 the slides \u2014 are done") == "the deck, the slides, are done"


def test_an_emoji_is_dropped_rather_than_spelled_out():
    assert speakable("done \U0001F600 today") == "done today"


def test_plain_text_is_left_alone():
    assert speakable("Red Water, what did we decide?") == "Red Water, what did we decide?"
    assert speakable("") == ""


def test_an_unknown_voice_names_the_ones_that_exist():
    import pytest

    with pytest.raises(ValueError) as caught:
        Tts.build("sarvam_stram")
    assert "sarvam_stream" in str(caught.value)
