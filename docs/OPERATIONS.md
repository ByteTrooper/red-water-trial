# Operations

## Run it

```bash
make redwater                      # http://127.0.0.1:8765
python -m redwater --port 9000     # another port
curl -s localhost:8765/health      # is the stack ready, and can it hear?
```

`/health` reports `stt_ready`. If it is false, the microphone will not be understood and
the page will say why: usually the `stt` extra is not installed.

## Environment

| Variable | Default | What it changes |
| --- | --- | --- |
| `REDWATER_STT` | `local` | `local`, `deepgram`, `sarvam`, or `injected` (tests only) |
| `REDWATER_STT_MODEL` | `tiny.en` | local model size; `base.en` is slower and better |
| `REDWATER_LLM` | `rules` | `rules`, `groq`, `sarvam` |
| `REDWATER_TTS` | `browser` | `browser`, `sarvam`, `elevenlabs` |
| `REDWATER_PORT` | `8765` | server port |
| `TEAM_AGENT` / `TEAM_AGENT_CMD` | `claude` | which worker the agent team drives |
| `TEAM_REPO` | the checkout | point `teamctl` at another repo |

Keys go in `.env`, which is gitignored, never in the repo and never in a commit.

## When the microphone is silent

1. `curl -s localhost:8765/health` and read `stt_note`.
2. Chrome asks once for microphone permission; a denied prompt needs the site setting
   reset, not a reload.
3. On Linux, the browser needs the `input` group to read a device at all:
   `sudo usermod -aG input "$(id -un)"`, then log out and back in.
4. If the page loads but nothing transcribes, type in the box: the session path is the
   same, so you can still show the product and fix the microphone separately.

## On the Pi over AnyDesk

The Pi is a remote desktop, so the audio devices are the Pi's, not yours: check that it
has a microphone before promising a voice demo on it. If it does not, run the browser on
the laptop and say plainly which machine produced which number.

## Install as a service (Pi, headless)

```bash
sudo useradd -r -m -G audio redwater
sudo install -d -o redwater /opt/redwater /var/cache/redwater /etc/redwater
sudo cp -r . /opt/redwater && cd /opt/redwater && sudo -u redwater python3 -m venv venv \
  && sudo -u redwater venv/bin/pip install -e ".[server,stt]" numpy
sudo install -m 0600 -o redwater /dev/null /etc/redwater/redwater.env   # REDWATER_* and keys
sudo cp deploy/redwater.service /etc/systemd/system/ && sudo systemctl enable --now redwater
curl -s localhost:8765/health        # journalctl -u redwater -f for the log
```

It restarts on any exit and preloads the speech model on start. The server listens on
loopback only. Network drops are handled by the client reconnecting with the same
`client_id` within `session_buffer_s` (30 s); `python scripts/drop_harness.py` checks it.
Echo: send the playback frame as `ref` with each `audio` message to enable cancellation.
