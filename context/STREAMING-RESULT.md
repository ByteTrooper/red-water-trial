# Streaming the reply: what it measured

Branch `feat/streaming-reply`, off `demo-live` (59826d0). Not merged.

## What was built

The brain can now stream its text (`RulesBrain.stream` yields the whole reply in one
chunk; `ChatBrain`/`HostedBrain` stream from the provider over SSE). The session splits
the reply into sentences as they complete and emits one `speak` per sentence. The server
starts the voice on the first one and appends later sentences to the same audio stream,
so the page needs no new playback path; a provider that cannot stream gets one clip per
sentence, played from a queue the page keeps.

A cut-in cancels the generator between chunks, closes the provider request behind it and
empties the page's queue.

## How it was measured

`scripts/measure_response.py`, same machine (1 vCPU container), same clip
(`evals/audio/eval-set/question-decisions.wav`, 4.8 s, "Red Water, give me the decisions,
the owners and the open questions"), same stack: faster-whisper `tiny.en` (local), Groq
`openai/gpt-oss-120b` (hosted), Sarvam `bulbul:v3` speaker `priya`. Three lines of meeting
talk are fed first, so the answer is a real multi-sentence reply.

`response_ms` is measured the way the page measures it: the client clock at `speech_end`,
then the client clock when the first audio for the reply reaches the socket.

| Arm | TTS | Median | Range | n |
| --- | --- | --- | --- | --- |
| `demo-live` (what Render runs) | `sarvam` (REST) | **5680 ms** | 3805-6180 | 3 |
| `demo-live` | `sarvam_stream` | **2010 ms** | 1951-2795 | 3 |
| this branch | `sarvam_stream` | **1993 / 2281 ms** | 1616-2579 | 3+3 |
| this branch | `sarvam` (REST) | **3638 ms** | 3483-3919 | 3 |

Short-answer clip (`question-summary.wav`, answer is one sentence): `demo-live` + REST
5986 and 6489 ms (n=3 each), `demo-live` + `sarvam_stream` 2202 ms, this branch +
`sarvam_stream` 2281 ms.

## Where the time actually goes

Measured directly, same prompt, same model, same provider:

| Stage | Measured |
| --- | --- |
| Model, full reply, non-streaming | 437, 440 ms |
| Model, first delta, streaming | 302, 363 ms |
| Model, full reply, streaming | 387, 457 ms |
| Sarvam streaming TTS, first chunk | 904-1029 ms, flat in text length |
| Sarvam REST TTS, first byte | 2.7 s for one sentence, 4.9-6.9 s for the whole reply |

The model writes the whole reply about 100 ms after its first token. Streaming its text
therefore saves almost nothing on this stack. What costs the client 2.8 s is the REST
voice, which answers only once the whole clip exists, and that cost grows with the length
of the reply.

## Verdict

- Against the configuration the demo actually runs (`sarvam` REST), the branch cuts
  speech end to first reply audio from 5.7 s to 3.6 s on this box.
- Against `sarvam_stream`, which `demo-live` already supports, it is a wash: 2.0 s either
  way. The cheapest single win is the env var, not the branch.
- Barge-in is not regressed: 20/20 cut-ins carry on, median detect 40 ms, 0/5 false stops
  in a noisy room, unchanged from the recorded baseline, and a cut-in during a streamed
  reply leaves nothing to play (`tests/test_streaming.py`).
- The rules path is unchanged: it yields one chunk carrying the whole reply, so the no-key
  device produces the same events it produced before.

## The page, in a real browser

`scripts/check_browser_playback.py`: headless Chrome, the real page, the real socket, the
real voice, Chrome's fake microphone playing the clip and a fake speaker.

| Run | Page clock, speech end -> first sound | Playback |
| --- | --- | --- |
| `demo-live` + `sarvam_stream` | **1216 ms**, and 1774 ms with the mic hot | playing from 1.25 s to 5.75 s, whole reply, no stall |
| this branch + `sarvam` (REST, queued) | 3577 ms one sentence, 4430 ms three sentences | three clips in order, continuous from 4.5 s |

The turn was typed through the page's own socket rather than spoken: Chrome's fake
capture loops the clip, so the server endpointer never sees an end of speech. The
microphone path was live in the same runs (376-500 frames reached the server, AEC on),
and a fake-mic cut-in during playback stopped the page in 136.8 ms.

Not measured here: the hosted instance. Its 2795 ms was taken with Deepgram on a
different network, so the flip to `sarvam_stream` there should be re-checked against the
live URL with the same script before it is called done.
