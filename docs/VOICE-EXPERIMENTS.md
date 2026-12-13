# Red Water voice experiments

## Findings

The local CPU trial used 32 bundled clips. The same cached English decoder ran each clip twice, alternating the order of the two beam sizes between clips. The model and voice detector were warmed before timing. Scoring uses total edits divided by total reference words after digit expansion. The [paired runner](../scripts/compare_decoder.py) consumes the decoder iterator so that timings include actual inference. The [decoder documentation](https://github.com/SYSTRAN/faster-whisper#comparing-performance-against-other-implementations) explains why search settings matter in comparisons. Its code is MIT licensed.

| Setting | Word edits | Word error rate | Median decode | p95 decode | Clean calls | Hard decoys triggered |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard, beam 1 | 49/478 | 10.25% | 455.5 ms | 531.5 ms | 38/40 | 0/24 |
| Detailed, beam 3 | 35/478 | 7.32% | 455.4 ms | 545.6 ms | 38/40 | 0/24 |

**Decision.** Offer detailed search for recordings. Keep standard search for live audio. The two modes missed two calls each on the [separate wake set](../scripts/check_speech.py). This small replay does not establish equivalence in real rooms. There was one timed decode per clip per setting. The difference between medians is too small to support a speed claim. Keep these numbers separate from the [2,620-clip read-speech results](PILOT-RESULTS.md).

The [repeated-question benchmark](../scripts/measure_recap.py) exercised 100 typed owner questions against an unchanged synthetic 200-turn meeting. Rebuilding the summary gave a median of 2.534 ms and p95 of 3.079 ms. Reuse gave 0.050 ms and 0.057 ms. Both paths use the current rules and the same meeting. A session compares ordered speaker and text pairs, so a new utterance replacing an old one at the 200-turn limit invalidates reuse. These numbers exclude speech, audio, network and UI.

## Reducing CPU contention

The [CPU runner](../scripts/measure_cpu.py) alternates identical clips between two warm processes with the same int8 decoder at beam 1. Only the [OpenBLAS thread limit](https://www.openmathlib.org/OpenBLAS/docs/runtime_variables/) changes. The decoder retains its own thread policy. Local speech servers now default to `OPENBLAS_NUM_THREADS=1` before importing NumPy, preserving explicit overrides. An already loaded library or a different BLAS implementation may ignore this variable.

| Laptop replay | Median decode, default → limited | p95 decode, default → limited | Word edits, default → limited | Identical text |
| --- | ---: | ---: | ---: | ---: |
| Bundled clips, two passes in opposite order | 414.0 → 279.0 ms | 528.0 → 389.1 ms | 98 → 98 / 956 | 64/64 |
| 96 evenly spaced [LibriSpeech](https://www.openslr.org/12/) test-clean files, CC BY 4.0 | 432.9 → 280.8 ms | 695.7 → 422.7 ms | 106 → 105 / 1,998 | 95/96 |

Every timed comparison favored a single BLAS thread on this eight-logical-CPU laptop. The second pass reused the 32 bundled clips. It measures repeatability. The single changed transcript gives insufficient evidence of a quality gain. Measurements cover recognition only. The separate search-width comparison above used the earlier library default. The [OpenBLAS code](https://github.com/OpenMathLib/OpenBLAS/blob/develop/LICENSE) uses a BSD-style licence.

## Pause before a turn is judged finished

[The pacing runner](../scripts/measure_turn_latency.py) streams the 24 synthetic eval clips at real time and times final text at the server. Laptop, single run, and the same clips the thresholds were tuned on, so treat it as in-sample.

| Pause | Median to final text | p95 | Decode attempts | Word edits / words |
| --- | ---: | ---: | ---: | ---: |
| 320 ms | 610 ms | 961 ms | 29 | 43 / 302 |
| 256 ms | 546 ms | 769 ms | 38 | 42 / 302 |
| 224 ms | 513 ms | 961 ms | 44 | 42 / 302 |

No clip was cut and none needed the fallback. The default is 256 ms: shorter pauses add decode attempts without fewer word edits. Real speakers pause differently, so this needs a held-out check with recorded speech. The 8 bundled real clips (one 11 s public-domain speech, no wake phrase) can't serve as that check: the turn ended mid-speech on all 8 at all three settings (natural pauses of about 600 ms), so the pause value made no difference there (143-146 word edits of 176).

## Repeat locally

Use a cached tiny.en model, the bundled manifest and the existing labelled wake directory containing pos_*.wav and hard_*.wav. Run from the repository root.

```sh
HF_HUB_OFFLINE=1 python3 -m scripts.compare_decoder
HF_HUB_OFFLINE=1 python3 -m scripts.compare_decoder --wake-dir ../datasets/wake
python3 -m scripts.measure_recap
python3 -m scripts.measure_cpu --repeat 2
python3 -m scripts.measure_cpu --corpus ../datasets/librispeech/LibriSpeech/test-clean
python3 -m scripts.compare_decoder --threads 0 1 2 4
python3 -m scripts.check_echo
```

## Ranked next experiments

1. **Reduce premature endpoints.** Compare the [current endpoint logic](../redwater/endpoint.py) with [Smart Turn](https://github.com/pipecat-ai/smart-turn) after [Silero VAD](https://github.com/snakers4/silero-vad) detects silence. The former uses BSD-2-Clause and the latter uses MIT. Feed up to the latest eight seconds of 16 kHz mono speech, left-padding short input as the project describes. Blind-label pauses in names, dates and unfinished requests. Compare truncated turns and p95 end-to-first-sound time on the same audio. Retain the current policy if fewer cuts come at an unacceptable delay.
2. **Protect room speech.** Evaluate an acoustic gate ahead of decoding in a wake-only mode. [openWakeWord](https://github.com/dscripka/openWakeWord#license) uses Apache-2.0 for code. Its bundled pretrained models are **non-commercial, CC BY-NC-SA 4.0**. Verify training-data and weight rights before distribution. Compare false accepts per hour, missed calls by speaker, CPU and words lost immediately after a call. A wake-only mode would omit pre-wake meeting notes, so present it separately from meeting capture.
3. **Measure acoustic silence.** The [paired stress test](ACOUSTIC-REPLAY.md) covers both drift directions, changing delay, speaker clipping and quieter interruptions. Validate the remaining failures with a separate room recording and an independent clock.

## Limits

The speech and wake figures are laptop replays. A physical Pi 5 run, independent speakers, real microphone coupling, sustained thermal behavior and hosted network latency remain unverified. The higher search setting can increase queue time for simultaneous users. Measure a second caller during long uploads before promoting it to live input.
