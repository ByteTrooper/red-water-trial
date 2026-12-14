"""When the turn ends is a number the latency rows depend on.

The endpointing change in `evidence.md` (25 frames of quiet down to 18, about 150 ms
off the response) only means something if the judgement underneath it is right: a
turn that ends on "remind me to" loses the rest of the sentence, and a turn that
never ends makes the device look slow for a reason that is not the model.
"""
from redwater.endpoint import CHUNK_MS, looks_complete


def test_an_empty_transcript_is_not_a_finished_turn():
    assert looks_complete("") is False
    assert looks_complete("   ") is False


def test_the_wake_phrase_alone_is_not_a_finished_turn():
    assert looks_complete("Red Water", wake_phrase="red water") is False
    assert looks_complete("hey red water", wake_phrase="red water") is False


def test_a_sentence_that_dangles_waits_for_the_rest():
    for tail in ("remind me to", "the follow up goes to Ana and", "can you pass me the",
                 "I think we should ship it for", "note that the budget moved to"):
        assert looks_complete(tail) is False, tail


def test_a_finished_sentence_ends_the_turn():
    for line in ("what did we decide", "who owns the deck", "summarise the last ten minutes",
                 "follow up for Ana to send the deck"):
        assert looks_complete(line) is True, line


def test_a_punctuating_recogniser_needs_the_punctuation():
    assert looks_complete("what did we decide", punctuated=True) is False
    assert looks_complete("What did we decide?", punctuated=True) is True


def test_the_words_whisper_mixes_up_still_count_as_dangling():
    # "to", "two", "too", "four" and "end" are the same sound; ending a turn on one
    # of them is how a sentence loses its last clause
    for word in ("to", "two", "too", "four", "end"):
        assert looks_complete(f"the follow up goes to Ana {word}") is False, word


def test_the_page_and_the_server_agree_on_a_frame():
    # the page cuts audio into 32 ms frames and the server steps the VAD in the same
    # size; a mismatch silently changes both the endpoint window and the stop time
    assert CHUNK_MS == 32.0
