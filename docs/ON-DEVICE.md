# On the device

The order matters: get the loop working, then measure, then make it pretty.

## 1. Bring it up

```bash
pip install -e ".[dev,server,stt]"
make check
make redwater                       # http://127.0.0.1:8765
curl -s localhost:8765/health       # stt_ready must be true
```

If `stt_ready` is false, the microphone will not be understood and the page will say why.

## 2. Prove the microphone reaches the server

```bash
./scripts/check_audio_path.sh       # note the frame count
# press Start listening in the page, then run it again: the count must go up
```

## 3. Measure, in this order

Mode **before** first (echo cancellation off), then switch and repeat.

| Measure | What to do | Where it lands |
| --- | --- | --- |
| Stop time | call it, let it talk, cut in. Twenty times. | one `stop_ms` row per cut-in |
| Response time | ask a question and let it answer, ten times | one `response_ms` row per turn |
| Words heard | press *Heard test (5 sentences)* and read each sentence aloud while it talks | one words row per sentence |
| Reconnects | press *Reconnect test (10 drops)* | ten reconnect rows |

## 4. Report

```bash
python scripts/measure_report.py     # the three rows, ready to paste into evidence.md
```

## On the Pi

The Pi is a remote desktop, so the audio devices are the Pi's. Check it has a microphone
before promising a voice demo on it. If it does not, run the browser on the laptop and say
which machine produced which number.
