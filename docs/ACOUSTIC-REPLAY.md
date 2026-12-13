# Can the speaker hear an interruption over its own reply?

## Findings

The [paired replay](../scripts/measure_echo_paths.py) used a laptop CPU, synthetic acoustic paths and 96 public recordings from [LibriSpeech test-clean](https://www.openslr.org/12/) by Panayotov et al., CC BY 4.0. Each row has 48 playback-only trials and 48 matched interruptions. The earlier and current filters received identical inputs. The results below use seed 28409. These recordings were separate from the echo tuning set.

| Simulated path | False stops, earlier → current | Interruptions detected, earlier → current | Detected within 200 ms, earlier → current | Current p95 filter time per 32 ms frame |
| --- | ---: | ---: | ---: | ---: |
| No echo | 0 → 0 | 48 → 48 | 43 → 45 | 0.154 ms |
| Clock drift | 26 → 0 | 36 → 48 | 32 → 45 | 0.456 ms |
| Drift, changing delay and clipping | 47 → 3 | 19 → 47 | 16 → 46 | 0.635 ms |

At half the interruption amplitude, the current filter detected 48, 48 and 47 interruptions respectively. Of those, 43, 43 and 44 arrived within 200 ms. One event in the changing path preceded the injected speech at either volume. Playback-only inputs were identical across volumes and count once.

The [browser filter](../redwater/aec.py) estimates up to three echo paths from the last 128 ms of playback. Adjacent samples account for fractional delays. A clipped waveform gets a second fit against the unsaturated samples, with up to 6 dB of residual attenuation. The [socket handler](../redwater/server.py) lowers the onset boost from 3 to 1.5 for full frames with a browser playback reference. Both changes contribute to the comparison. Browser-native speech without a reference and the direct-device adaptive filter have separate behavior.

**Cost.** In the changing path the earlier filter took 0.324 ms per frame at p95. The current filter took 0.635 ms. The earlier path processed 2,692 frames and the current one 9,469 because trial playback stops at the first event. These timings include only the filter. The duration of a frame, detector delay and time to audible silence are different quantities.

## Repeat

Run from the repository root. The default command uses the [24 synthetic tuning clips](audio-sources.md). The second and third commands require an existing test-clean tree with the standard directory structure. The script downloads nothing. To reproduce the earlier column, use the same runner with [the earlier filter](https://github.com/ByteTrooper/red-water-trial/blob/ef5746f/redwater/aec.py) in a separate copy.

~~~sh
python3 -m scripts.check_echo
python3 -m scripts.measure_echo_paths
python3 -m scripts.measure_echo_paths --corpus ../datasets/librispeech/LibriSpeech/test-clean --seed 28409
python3 -m scripts.measure_echo_paths --corpus ../datasets/librispeech/LibriSpeech/test-clean --seed 28409 --soft
~~~

The runner shuffles sorted recordings, assigns 48 to playback and the next 48 to interruptions, and simulates five seconds per path. Clock mismatch ranges from 50 to 220 ppm in either direction. The harder path changes delay two seconds in, adds a third reflection and clips playback. Interruption onset is the first 10 ms block reaching 0.02 RMS after scaling. A detection must occur in the inserted speech window, up to one second, and before any corresponding playback-only trigger. The clock stops at the end of the firing frame.

## Ranked next checks and risks

1. Record playback and an independent microphone on the same clock. Annotate the true interruption onset and last audible playback sample. Test head turns, speaker gain and the first reply in each room. The [SpeexDSP manual](https://www.speex.org/docs/manual/speex-manual/node7.html) explains reference alignment, shared clocks and clipping. [SpeexDSP uses BSD-3-Clause](https://github.com/xiph/speexdsp/blob/master/COPYING).
2. Compare the current filter with [WebRTC AEC3](https://webrtc.googlesource.com/src/+/refs/heads/main/modules/audio_processing/aec3/) using its delay, clock drift and residual echo stages. [WebRTC uses BSD-3-Clause](https://webrtc.googlesource.com/src/+/refs/heads/main/LICENSE). Disable browser cancellation for a raw-device comparison.
3. Score the words after each cut-in. A detector firing can still leave missing syllables. Preserve soft speech and test voices speaking in unison, television dialogue, environmental transients and long room tails. Physical Pi 5 timing and these real-room cases remain unverified.
