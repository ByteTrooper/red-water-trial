# What leaves the device, and what stays

Written by reading the code rather than the marketing: each claim names the file it can be
checked against. Where something is not true, it says so.

## What stays

- **Audio is not written to disk.** The microphone frames live in one in-memory buffer per
  connection (`redwater/turns.py`), and the only places that build a WAV wrap it in an
  `io.BytesIO` (`redwater/stt.py`, `redwater/tts.py`). Nothing under `logs/` contains audio.
- **Recognition, the wake gate, the rules brain and the metrics run on the server you run**
  (`redwater/stt.py`, `redwater/wake.py`, `redwater/brain.py`, `redwater/metrics.py`). With
  the defaults, a meeting never leaves the machine.
- **The metrics log holds timings, counts and token totals**, not speech and not the
  transcript: `response_ms`, `stop_ms`, per-stage milliseconds, `false_wakes`, and, since
  tonight, `tokens_in` and `tokens_out` (`redwater/metrics.py`).

## What leaves, and only when it is switched on

| Path | What is sent | Where | Switched on by |
| --- | --- | --- | --- |
| Recognition | the utterance audio | Deepgram or Sarvam | `REDWATER_STT=deepgram` or `sarvam` |
| Answering | the instruction, the recent transcript and the rule-extracted notes | Groq or Sarvam | `REDWATER_LLM=groq` or `sarvam` |
| Speech | the reply text | Sarvam or ElevenLabs, or the browser's own voice | `REDWATER_TTS=sarvam` / `elevenlabs` |
| A local model | the same as answering, to your own machine | Ollama on the LAN | `REDWATER_LLM=ollama` |

The default for every one of those is local: `local` recognition, `rules` for answers, and
the browser's voice. The hosted demo on Render runs exactly those defaults.

## Retention

- A connection's audio buffer is dropped when the turn is transcribed, and the session
  itself is forgotten `session_buffer_s` (30 s) after a disconnect, which is what lets a
  dropped socket keep the utterance (`redwater/server.py`).
- `clear` closes the socket and the session with it. It does not rewrite the metrics log,
  which is append-only and has no transcript in it.
- The metrics log is a file on the machine you run. Deleting it deletes the record; nothing
  else holds a copy unless you deploy it somewhere that keeps one.

## What is not true

- **The hosted demo's login is not per-person identity.** One shared credential, no
  per-reviewer identity, no way to revoke one reviewer without changing it for everyone
  (`redwater/basicauth.py`, and the runbook says the same).
- **"Local" does not mean the browser is silent.** The page's own voice and the Web Speech
  API are browser features; on some browsers those are not local either.
- **Room speech before the wake phrase is still decoded.** Today the server transcribes
  first and checks the wake phrase on the text, so everything said near the device reaches
  the recogniser, local or hosted. The proposed fix is a small always-on wake model in front
  of the recogniser, which is not built (`docs/NEXT-TWO-WEEKS.md`).
- **Nothing is deleted from a provider.** If a hosted engine answered, that text reached
  them under their retention policy, not ours.

## What I would add

A `--purge` that removes a meeting's rows from the metrics log by session id, and a session
id on every row so a meeting can be named without keeping its transcript.
