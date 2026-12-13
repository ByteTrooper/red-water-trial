# What leaves the machine

## Private pilot

In review mode, microphone frames, uploaded clips and typed messages travel through the identity proxy to the review server. This includes room speech before the wake phrase. The server uses local recognition and rules. The browser holds a conversation view and the server holds meeting context and mock tasks in memory. A dropped connection normally allows 30 seconds to resume. Clear session removes the local view and requests server deletion. If disconnected, the server copy expires separately. Timing rows remain in `logs/pilot.jsonl` by default. Identity provider and proxy logs have separate retention settings. See [pilot operations](PILOT-RESULTS.md#rehearse-the-pilot).

## Local device mode

The following table assumes the browser and backend run on the same machine.

| Path | Leaves the machine? | When |
| --- | --- | --- |
| Audio frames | no, by default | only if `REDWATER_STT` is `deepgram` or `sarvam` |
| Transcript text | no, by default | when a hosted engine or remote model server is selected |
| Reply text | no, by default | with cloud speech adapters or a network-backed browser voice |
| Metrics rows | never | they are written to `logs/metrics.jsonl` |

The default stack is entirely local: the browser speaks, `faster-whisper` transcribes on
the CPU, and the rule brain answers. Nothing about the meeting leaves the laptop or the
Pi unless a cloud adapter is switched on deliberately.

## What is stored

- `logs/metrics.jsonl`: numbers, the scenario, the mode and the commit. No audio, no
  transcript, no names.
- `logs/run-*/`: the agent runs. Prompts and outputs, which is the point of them.
- No audio is recorded to disk at all. The page streams frames and keeps nothing.

## Secrets

Keys live in `.env`, which is gitignored, or in the environment. `make check` runs with
no network and no keys, so a clone cannot leak one. A commit that adds a key is a failed
task, not a small mistake: `context/RULES.md` says so and the reviewer role checks it.

## The one real privacy decision

The wake gate transcribes every utterance in the room and then decides on the text. On a
local model that is a compute cost. On a cloud model it would mean sending a meeting to a
vendor. That is why the local stack is the default and why the roadmap puts a keyword
spotter in front of the recogniser.
