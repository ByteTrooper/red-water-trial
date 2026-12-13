# What you used

Every row below is a thing this trial actually used, or a thing it did not use and says
so. Where a cell cannot be filled from the repo, it says what it should say instead of
guessing a name or a number. Source: `COSTS.md`, the run logs under `logs/`, and the
provider line the hosted page prints.

| Group | Tool / API | Plan | What it was used for | Rough cost |
| --- | --- | --- | --- | --- |
| Top-tier | Claude (Claude Code) | Max plan, already paid for | independent review of this repo on the owner's machine, and the default worker behind the `cli` adapter. No unattended run in this trial used it: every logged run used the stub or the `openai` adapter | no extra charge; the subscription predates the trial, so there is no per-task price to report |
| Top-tier | WhatsApp assistant, "Instinct" | **not recorded** - neither the plan nor the underlying model is written down in this repo, so no plan name is given here | built the pre-trial scaffold on 11-12 Dec (repo, board, runner, page) | not billed to this trial; the plan is unknown, so no number is claimed |
| Top-tier | GitHub | Free | private repo, full history, branch review | $0 |
| Cost-efficient | Groq API | free tier | the one real-model run: `openai/gpt-oss-120b` as the team worker, 6 logged calls, 20,440 tokens (`logs/run-20261213-18*/t-*.log`); also the replies on the hosted demo | $0, inside the free tier |
| Cost-efficient | Deepgram | free credit | the hosted demo's speech recognition; the page names it as the recogniser | $0 inside the credit. The repo holds no usage meter, so the amount consumed is not claimed |
| Cost-efficient | Sarvam | free credits | text to speech, measured: 3 runs per voice on `bulbul:v3` and on `v4-flash` (`logs/tts-streaming.json`, `logs/tts-streaming-v4flash.json`); the streaming voice on the hosted demo | $0 inside the credits |
| Cost-efficient | ElevenLabs | free tier, 10k characters a month | **not used.** It is listed as an option in `COSTS.md`; no call was made with it in this trial | $0 |
| Free / local | Python 3.10 + stdlib | n/a | the device server, the harness, the evals | $0 |
| Free / local | fastapi + uvicorn | n/a | websocket transport, and the hosted app | $0 |
| Free / local | faster-whisper `tiny.en` (CPU, int8) | n/a | local recognition: the 2,620-clip LibriSpeech run, the 11 s latency run, and the default on the device | $0 |
| Free / local | browser `speechSynthesis` | n/a | text to speech on the page | $0 |
| Free / local | ruff, pytest | n/a | lint, the test suite, the gate every task has to pass | $0 |
| Free / local | graphviz | n/a | the one-page diagram (`docs/diagram.png`) | $0 |
| Free / local | git worktrees | n/a | one worktree per parallel agent task | $0 |
| Free / local | Render | free web service, Singapore | the hosted demo the reviewer opens | $0 on the free plan |

## What is deliberately not filled in

- **Instinct's plan and model.** Nothing in the repo records them. A plan name here would
  be a guess, so the cell says "not recorded" and the cost says "not billed to this trial".
- **Deepgram and Sarvam usage amounts.** The calls are real and named above, but no
  per-request meter is kept in this repo. The honest statement is "inside the free credit",
  not a dollar figure or a token count invented after the fact.
- **Claude Code per-task price.** The subscription is already paid, so a per-task number
  would describe the plan's billing, not this trial's spend.
