# Keys

Short version: keys live in an env file, no key is needed to run or test this repo, and
the gitignore line stops a key being committed, not a program from reading it.

## Two places to keep the env file

**Outside the repo, which is the real boundary.** `~/.config/redwater/.env`, mode 0600,
and export it into the process before launch:

```bash
set -a && source ~/.config/redwater/.env && set +a && make redwater
```

Checked, not assumed: with that file in place, `make redwater` serves and `/health`
reports the backend it selected (`"llm":"groq"`), and `make providers` passes. Note the
port: `make redwater` pins 8765, so `REDWATER_PORT` in that file is ignored there;
`python -m redwater` honours it instead.

**Inside the repo, as `.env` in the root**, which is a convention backed by an instruction
that a coding agent does not read it. It is not an enforced boundary: anything running in
this directory can open the file.

## What the gitignore line does

`.env` is ignored, so it cannot be committed by accident:

```
# secrets never enter the repo
.env
.env.*
!.env.example
```

That covers `.env` (line 2) and `.env.<something>` (line 3), and keeps the committed
template `.env.example` with empty values. Confirm on any clone:

```bash
git check-ignore -v .env      # -> .gitignore:2:.env    .env
git ls-files | grep '^\.env'  # -> .env.example only
```

No `.env` has ever been committed to this repository. None of that stops a process with
read access to the directory from reading the file.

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

## If a key leaks

1. Revoke it in the provider's console: Groq, Sarvam, Deepgram, ElevenLabs.
2. Create a new one there and put it in the env file on the machine that runs the server.
3. Run `make providers` to confirm the new key works.
4. If the key was committed, it is in the git history whether or not the file is deleted
   now: revoking is the fix, and the history rewrite is optional cleanup afterwards.
