# Models, pinned

Every number in `evidence.md` came from the versions below. The recogniser is the only model
that runs on the device, so it is the one pinned by content hash: a different `model.bin` is a
different product, and a WER number without the hash is not reproducible.

## Speech recognition: `Systran/faster-whisper-tiny.en`

| | |
| --- | --- |
| Repository | `Systran/faster-whisper-tiny.en` on Hugging Face |
| Revision | `0d3d19a32d3338f10357c0889762bd8d64bbdeba` |
| Cache path | `~/.cache/huggingface/hub/models--Systran--faster-whisper-tiny.en` |
| Licence | MIT (model card) |

| File | Bytes | sha256 |
| --- | --- | --- |
| `model.bin` | 75,537,502 | `1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a` |
| `tokenizer.json` | 2,128,466 | `929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df` |
| `vocabulary.txt` | 422,309 | `ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf` |
| `config.json` | 2,317 | `14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5` |

Verify with `python scripts/check_models.py`, which prints the hash it finds and fails when it
does not match the table. It is not part of `make check`, because a clone without the model
cache must still be green.

## Hosted models, by id

These are API models, not weights on disk, so they are pinned by the id the provider answered
on 2026-12-12. Each can be overridden without editing code, and `make providers` re-checks
that the ids still answer.

| Purpose | Default id | Override |
| --- | --- | --- |
| Hosted LLM, Groq | `openai/gpt-oss-120b` | `REDWATER_HOSTED_MODEL` or `REDWATER_LLM_MODEL` |
| Hosted LLM, Sarvam | `sarvam-105b` | same |
| Sarvam voice | `bulbul:v3`, speaker `priya` | `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER` |
| ElevenLabs voice | `EXAVITQu4vr4xnSDxMaL` | `ELEVENLABS_VOICE` |

## Python

Checks in this repo ran on CPython 3.10.12 locally and 3.12.16 on the arm64 runner.
`deploy/constraints.txt` pins the 32 packages that were installed for the checks.
