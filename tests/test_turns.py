"""Control VAD probabilities to reproduce pauses without audio hardware."""
import asyncio

import pytest

from redwater.endpoint import Endpointer, looks_complete
from redwater.turns import MAX_BYTES, PRE_ROLL, AudioTurn

FRAME = b"\x01\x00" * 512
QUIET = bytes(len(FRAME))


class Vad:
    def reset(self):
        pass

    def prob(self, chunk):
        return float(chunk[-1] != 0)


def endpoint():
    return Endpointer(vad=Vad(), min_speech_ms=32, short_ms=32, long_ms=96, cap_ms=160)


def test_manual_end_reuses_one_live_candidate_and_resets_vad():
    calls = []

    async def decode(pcm):
        calls.append(len(pcm))
        return "Finish the review."

    async def scenario():
        turn = AudioTurn(decode, endpoint())
        for _ in range(2):
            turn.feed(FRAME)
            turn.feed(QUIET)
            result = await turn.finish()
            assert result.text == "Finish the review."
            assert not turn.pcm and not turn.endpoint.paused and not turn.candidate

    asyncio.run(scenario())
    assert calls == [2048, 2048]


def test_resuming_discards_a_finished_but_incomplete_candidate():
    answers = iter(["Remind me to", "Remind me to call Sam."])

    async def decode(pcm):
        return next(answers)

    async def scenario():
        turn = AudioTurn(decode, endpoint())
        turn.feed(FRAME)
        turn.feed(QUIET)
        await turn.candidate
        assert not turn.feed(QUIET)
        turn.feed(FRAME)
        assert turn.candidate is None
        assert (await turn.finish()).text.endswith("Sam.")

    asyncio.run(scenario())


def test_slow_decode_at_quiet_cap_still_runs_only_once():
    calls = []

    async def decode(pcm):
        calls.append(pcm)
        return "Complete."

    async def scenario():
        turn = AudioTurn(decode, endpoint())
        turn.feed(FRAME)
        assert [turn.feed(QUIET) for _ in range(5)] == [False] * 4 + [True]
        assert (await turn.finish()).text == "Complete."

    asyncio.run(scenario())
    assert len(calls) == 1


def test_idle_and_playback_audio_cannot_fill_a_meeting_buffer():
    turn = AudioTurn(None, endpoint())
    for _ in range(100):
        turn.feed(QUIET)
    assert len(turn.pcm) == PRE_ROLL
    for _ in range(100):
        turn.feed(FRAME, playing=True)
    assert len(turn.pcm) == PRE_ROLL
    turn.feed(QUIET)
    assert turn.pcm == QUIET


def test_clip_preserves_internal_pauses_and_enforces_limit():
    turn = AudioTurn(None, endpoint())
    for frame in (FRAME, QUIET, QUIET, FRAME):
        assert not turn.feed(frame, clip=True)
    assert turn.pcm == FRAME + QUIET * 2 + FRAME
    with pytest.raises(ValueError, match="too long"):
        turn.feed(bytes(MAX_BYTES), clip=True)
    assert not turn.pcm


def test_only_a_confirmed_interruption_keeps_playback_onset():
    turn = AudioTurn(None, Endpointer(vad=Vad(), min_speech_ms=32, short_ms=64))
    turn.feed(FRAME, playing=True, interrupted=True)
    turn.feed(QUIET)
    assert turn.pcm == FRAME + QUIET
    assert turn.endpoint.speaking and turn.endpoint.quiet_ms == 32


def test_short_interruption_ends_even_when_the_whole_word_overlapped_playback():
    decoded = []

    async def decode(pcm):
        decoded.append(pcm)
        return "Stop."

    async def scenario():
        turn = AudioTurn(decode, Endpointer(vad=Vad(), min_speech_ms=64, short_ms=64))
        for _ in range(40):
            assert not turn.feed(QUIET, playing=True)
        assert not turn.feed(FRAME, playing=True)
        assert not turn.feed(FRAME, playing=True, interrupted=True)
        assert not turn.feed(QUIET)
        assert turn.endpoint.speaking
        assert not turn.feed(QUIET)
        await turn.candidate
        assert turn.feed(QUIET)
        assert (await turn.finish()).text == "Stop."
        assert not turn.interrupted
        assert decoded[0].endswith(FRAME * 2 + QUIET * 2)
        assert len(decoded[0]) <= PRE_ROLL + len(QUIET) * 2

    asyncio.run(scenario())


def test_playback_without_cut_in_never_seeds_the_endpoint():
    turn = AudioTurn(None, endpoint())
    for _ in range(30):
        assert not turn.feed(FRAME, playing=True)
    for _ in range(30):
        assert not turn.feed(QUIET)
    assert not turn.endpoint.speaking and turn.candidate is None


def test_only_confirmed_cut_in_can_start_a_short_word():
    ep = Endpointer(vad=Vad())
    assert not ep.feed(FRAME * 3 + QUIET)
    assert ep.feed(FRAME * 3, interrupted=True) == ["start"]
    ep.reset()
    assert not ep.feed(FRAME * 3 + QUIET)


def test_a_pause_that_ends_inside_a_buffered_packet_cannot_finish_the_turn():
    turn = AudioTurn(None, endpoint())
    assert not turn.feed(FRAME + QUIET * 6 + FRAME)
    assert turn.candidate is None
    assert turn.endpoint.speaking and not turn.endpoint.paused


@pytest.mark.parametrize("text", ["Let me think.", "Um, give me a second.", "Red Water, let me check.",
                                  "Could we meet...", "Actually…", "Redwater.", "Send a copy to."])
def test_mid_thought_phrases_wait_for_the_rest(text):
    assert not looks_complete(text, "red water", True)


@pytest.mark.parametrize("text", ["The vendor arrives tomorrow.", "Move the call to Friday at four.",
                                  "The invoice is due by two.", "Let me think. Call Sam on Friday."])
def test_finished_dates_times_and_resumed_requests_can_end_normally(text):
    assert looks_complete(text, "red water", True)
