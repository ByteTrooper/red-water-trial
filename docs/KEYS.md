# Keys

Short version: keys live in `.env`, `.env` is never committed, and nothing in the repo
needs a key to run.

## Where keys live

`.env` in the repository root, created by copying `.env.example`. It is ignored by git,
with these lines in `.gitignore`:

```
# secrets never enter the repo
.env
.env.*
!.env.example
```

So `.env` and any `.env.<something>` are ignored, and `.env.example` is committed with
empty values as the template. Confirm it on any clone:

```bash
git check-ignore -v .env      # -> .gitignore:2:.env    .env
git ls-files | grep '^\.env'  # -> .env.example only
```

No `.env` has ever been committed to this repository.

## What each key turns on

Every default needs no key: the rule brain, local `faster-whisper`, and the browser's own
voice. A key only matters when the matching env var selects a hosted backend.

| Key | Selects it with | What it powers |
| --- | --- | --- |
| `GROQ_API_KEY` | `REDWATER_LLM=groq` | the reply text, `openai/gpt-oss-120b` by default |
| `SARVAM_API_KEY` | `REDWATER_LLM=sarvam`, `REDWATER_STT=sarvam`, `REDWATER_TTS=sarvam` | replies (`sarvam-105b`), transcription, and the Indian-English voice (`bulbul:v3`) |
| `DEEPGRAM_API_KEY` | `REDWATER_STT=deepgram` | streaming transcription, `nova-3` |
| `ELEVENLABS_API_KEY` | `REDWATER_TTS=elevenlabs` | a nicer voice for the recording |

If a key is missing or a model has been retired, the server does not fail: it falls back
to the rule brain or the browser voice and says so in the turn. `make providers` asks each
configured provider whether it still answers, without printing any key.

## Working with a coding agent

When a coding agent (Claude Code or any other) is pointed at this repository, it is given
the variable *names* and told they exist in `.env`. It is never given the values, and it
never needs them: every test and eval runs without a key.

## If a key leaks

1. Revoke it in the provider's console: Groq, Sarvam, Deepgram, ElevenLabs.
2. Create a new one there and put it in `.env` on the machine that runs the server.
3. Run `make providers` to confirm the new key works.
4. If the key was committed, it is in the git history whether or not the file is deleted
   now: revoking is the fix, and the history rewrite is optional cleanup afterwards.
