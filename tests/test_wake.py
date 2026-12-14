"""The device may not speak unless it was called.

Each test here exists because a plausible implementation gets it wrong: matching
"water" anywhere, matching the phrase across a sentence boundary, or failing on the
one-token ASR error that a real microphone produces.
"""
from redwater.wake import WakeGate, normalize


def test_called_by_name():
    gate = WakeGate()
    assert gate.check("Red Water, what did we decide?")[0] is True
    assert gate.check("hey red water summarise please")[0] is True


def test_not_called_by_room_talk():
    gate = WakeGate()
    for line in ("the water cooler is broken", "pass me the red marker",
                 "we should water the plants", "so the deploy went out at six"):
        assert gate.check(line)[0] is False, line


def test_survives_one_token_asr_error():
    gate = WakeGate()
    # a microphone turns "red water" into these
    for heard in ("red water", "redwater", "red wader", "read water", "red waters"):
        assert gate.check(f"{heard} summarise the meeting")[0] is True, heard


def test_phrase_must_be_adjacent():
    gate = WakeGate()
    assert gate.check("the red car needs water")[0] is False


def test_strip_wake_leaves_the_instruction():
    gate = WakeGate()
    assert gate.strip_wake("Red Water, what did we decide?") == "what did we decide?"
    assert gate.strip_wake("redwater summarise") == "summarise"


def test_normalize_is_stable():
    assert normalize("Red  Water!!") == "red water"


def test_two_small_errors_do_not_add_up_to_a_wake():
    gate = WakeGate()
    for line in ("i will read later", "bed later tonight"):
        assert gate.check(line)[0] is False, line


def test_a_one_letter_swap_on_the_first_word_does_not_wake():
    gate = WakeGate()
    for line in ("fed water please", "bed water", "fedwater"):
        assert gate.check(line)[0] is False, line


def test_near_misses_mentions_and_broken_phrases_are_quiet():
    gate = WakeGate()
    for line in ("red waiter", "red later", "red. Water the plants",
                 "put the red water bottle down", "bedwater", "redwaterfall"):
        assert gate.check(line) == (False, "quiet"), line


def test_accepted_variants_are_removed_just_like_the_name():
    gate = WakeGate()
    for called in ("Hey, read water", "Hello Red Wader", "Red Waters", "redwater"):
        assert gate.partition(f"Agreed. {called}, recap.") == ("Agreed.", "recap")


def test_a_misheard_greeting_needs_a_question_or_request():
    gate = WakeGate()
    assert gate.partition("He read water, what did she just say?") == ("", "what did she just say?")
    assert not gate.check("He read water from the label.")[0]
    assert not gate.check("He read water, then continued reading.")[0]
    assert gate.partition("Pay Red Water, stop talking.") == ("", "stop talking")
    assert not gate.check("A red water bottle.")[0]


def test_the_name_in_somebody_elses_sentence_does_not_wake_it():
    """Every line here woke the device on 15 Dec.

    The gate matched "red water" and handed the rest of the sentence to the brain as an
    instruction, so a sentence *about* the device was answered as a sentence *to* it. The
    idle lines above missed all of this because none of them said the name.
    """
    gate = WakeGate()
    for line in ("Red Water's notes need work", "Red Water pricing page needs work",
                 "Red Water is a project name", "I said, Red Water.",
                 "Red Water needs a better microphone", "Red Water demo went fine in the review",
                 "Red Water's wake word is too loose"):
        assert gate.check(line) == (False, "quiet"), line


def test_a_name_without_a_comma_still_needs_something_to_do():
    """The name on its own is a call; the name followed by a noun phrase is a mention."""
    gate = WakeGate()
    assert gate.check("red water summarise the meeting")[0] is True
    assert gate.check("redwater what is next")[0] is True
    assert gate.check("Red Water switch to pm")[0] is True
    assert gate.check("Red Water.")[0] is True
    assert gate.check("Red Water pricing page needs work")[0] is False
    assert gate.check("Red Water is a project name")[0] is False
