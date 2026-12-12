"""Control VAD probabilities to reproduce pauses without audio hardware."""
import asyncio

import pytest

from redwater.endpoint import Endpointer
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
    turn = AudioTurn(None, endpoint())
    turn.feed(FRAME, playing=True, interrupted=True)
    turn.feed(QUIET)
    assert turn.pcm == FRAME + QUIET
