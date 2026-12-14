# What I used, and roughly what it cost

Rough numbers, as the brief allows. Prices are the published free-tier or list prices
at the time of the trial; nothing here was bought for the trial.

## Top-tier plans

| Tool / API | Plan | What I used it for | Rough cost |
| --- | --- | --- | --- |
| Claude (Claude Code) | Max plan, already paid for | the agent-team worker behind the `cli` adapter, and the pair-programmer for this repo | 0 extra (existing subscription) |
| GitHub | Free | public repo, history, review | $0 |

## Cost-efficient plans

| Tool / API | Plan | What I used it for | Rough cost |
| --- | --- | --- | --- |
| Groq API | free tier | optional LLM for the two souls (`REDWATER_LLM=groq`); the rule brain is the default | $0 |
| Deepgram | free credit | optional STT if the local model is too slow on the Pi | $0 within credit |
| Sarvam | free credits | optional STT/TTS for an Indian-English voice | $0 within credit |
| ElevenLabs | free tier (10k chars/month) | optional nicer TTS for the Loom recording | $0 within quota |

## Free / local

| Tool | What I used it for | Rough cost |
| --- | --- | --- |
| Python 3.10 + stdlib | the device, the harness, the evals | $0 |
| fastapi + uvicorn | websocket transport | $0 |
| faster-whisper (`tiny.en`, CPU int8) | local speech recognition, no key | $0 |
| browser `speechSynthesis` | text to speech on the device | $0 |
| ruff, pytest | lint and tests | $0 |
| graphviz | the one-page diagram | $0 |
| git worktrees | isolation between parallel agents | $0 |

## What one task costs

The worker sits behind one interface (`team/adapters/`), so the price of a task is
whatever the model behind it charges. Three options, at the published prices on 12 Dec
2026:

| Worker | How it plugs in | List price | One task |
| --- | --- | --- | --- |
| Claude Code, Max plan | `--adapter cli --agent claude` | subscription already paid | no extra charge; no per-task price to report |
| Muse Ember 1.1 | `--adapter openai` with `TEAM_API_BASE`, `TEAM_MODEL`, `TEAM_API_KEY` | free to 15 Dec 2026, then $0.07 per M input, $0.35 per M output, $0.002 cached input | **not measured here.** No key for this trial, so I am not quoting a number. Meta's own benchmark puts it near $0.077 per task; that is their figure on their suite, not a measurement of this repo |
| Any other OpenAI-compatible endpoint | same adapter, different base URL | whatever that endpoint charges | not measured here |

The trial itself spent no money: every run in `logs/` used the stub, an existing plan, or a free tier. Two of those made real calls and are recorded: the `openai` adapter run against Groq's free tier (6 logged calls, 20,440 tokens, `logs/run-20261213-18*/`), and the Sarvam text-to-speech measurement (3 runs per voice, `logs/tts-streaming*.json`). No paid call was made.
The adapter is tested against a local server that speaks the same JSON, so the wiring is
verified even though no key was used.

## What one meeting costs

Two configurations, and the difference is the whole point.

**Keyless, which is what the demo runs** (local recognition, rules brain, the browser's own
voice): no tokens and no billed characters, so zero marginal cost per meeting. The server time
is the only cost, and the free Render plan is where the demo runs.

**Hosted** (a hosted brain and a hosted voice): no hosted meeting has been logged yet, so this
is arithmetic with the volumes measured and the prices left as inputs. Inventing a rupee figure
would be the one number in this repo that nobody could check.

Prompt sizes, measured on the code rather than estimated (`redwater/brain.py`):

| Part | Characters |
| --- | --- |
| Persona system prompt plus the `GROUND` rules | 1,709 |
| A full-meeting user prompt: 12 turns capped at 2,000 characters of transcript, 8 recent lines, rolling memory, facts, rule-extracted notes, instruction | 4,000 |
| Total per turn | 5,709, about 1,427 tokens at 4 characters per token |

Four characters per token is an approximation, not a measurement; the provider's own usage block
is the real count, and `redwater/brain.py` records it when a hosted call returns one. Replies are
capped at 120 tokens (400 for the PM), and a hosted voice request is truncated to 480 characters
per reply (`redwater/tts.py`).

For a 30-minute meeting with 40 turns:

- input tokens: 40 x 1,427 = 57,080, so 0.0571 million
- output tokens: 40 x 120 = 4,800, so 0.0048 million
- speech characters: 40 x 480 = 19,200, so 1.92 units of ten thousand

Cost = 0.0571 x P_in + 0.0048 x P_out + 1.92 x P_10k

where `P_in` and `P_out` are rupees per million tokens and `P_10k` is rupees per 10,000
characters. The repo has no price for the hosted brain (Groq `gpt-oss-120b` or Sarvam
`sarvam-105b`), for Deepgram, for Sarvam `bulbul:v3` or for ElevenLabs, so the formula is as far
as this can honestly go. The only token price in the repo is Muse Ember's, in the table above,
and that is the team-worker adapter rather than the voice brain.

Recognition is billed by audio minute, not by token: a 30-minute meeting sends at most 30 audio
minutes, and only the speech that was detected. Local `tiny.en` costs nothing.

To turn the formula into a figure: log one hosted meeting, then
`python scripts/cost_report.py --log logs/metrics.jsonl --in-rate <P_in> --out-rate <P_out>`,
and put the result in `evidence.md` with the rate card beside it. Until that exists, the answer
to "what does a meeting cost" is: nothing on the demo, and one formula away on the hosted one.

## Not used, and why

- **A hosted agent framework** (LangGraph, CrewAI): the trial scores whether the
  environment is understandable and reproducible. A JSON queue plus worktrees is
  ~400 lines I can explain line by line; a framework would be a dependency I would
  have to demo instead of the work.
- **A paid vector store / RAG service**: the shared context is five markdown files.
  Retrieval would be slower and less legible than reading them.
- **ESP32**: explicitly out of scope in the brief.
