# Pi 5 measurement session - prep (local only, not in the repo)

Laptop baseline (all-in-one @ 19484e2, 8 cores): make check = lint/test/evals pass (venv-device);
measure_stt tiny.en on speech_public_domain.wav (11 s): cold 1380 ms, warm 500 ms, 45 ms/audio-s, 100% words.
Compare the Pi's warm_ms to 500 ms. Rule of thumb: warm > ~1500 ms for 11 s => switch STT.

## Before connecting
- [ ] AnyDesk: take MUST's ID, connect out. Start the client's time tracker.
- [ ] On Pi: `arecord -l; aplay -l` - mic + speaker present? If not, browser on laptop, note which machine made which number.
- [ ] Python >=3.10, `git`, internet for pip + HF model download.

## Bring-up on the Pi
git clone <repo> && cd red-water-trial && git checkout all-in-one
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server,stt]"
make check
python scripts/measure_stt.py evals/audio/speech_public_domain.wav   # record cold/warm
make redwater &  curl -s localhost:8765/health    # stt_ready true
./scripts/check_audio_path.sh                      # frames up after Start listening

## Session (before mode, then after mode)
stop x20, response x10, Heard test x5, Reconnect x10  ->  python scripts/measure_report.py

## Watch for
- 800 ms hangover + fixed 0.012 RMS gate (app.js) in a real room
- browser mic permission over AnyDesk
- echo canceller needs retuning on the Pi
- note CPU temp / throttling: `vcgencmd get_throttled`

## No Pi available: laptop stand-in (12 Dec)
MUST gave no AnyDesk ID or device, so the session runs on this PC.
- Container `redwater-pi-throttled`: native amd64, 1.5 CPUs pinned to cores 0-3, 4 GB, page at http://127.0.0.1:8766 (the older `redwater-pi` on 8765 is qemu arm64, correctness only).
- Calibration: STT on the 11 s clip warm 1287 ms (117 ms per audio second) against 45 ms on the laptop, so about 2.6x slower, the rough gap to a Pi 5 core. This is my estimate, not a Pi measurement.
- Open http://127.0.0.1:8766 in laptop Chrome: real mic and speaker. Laptop speaker-to-mic echo is a harsher barge-in test than a headset.
- Record rows as "laptop, CPU-throttled to about Pi 5 class", never as "Pi 5". Say so in evidence.md and the pitch.
- Stop with: docker rm -f redwater-pi-throttled
