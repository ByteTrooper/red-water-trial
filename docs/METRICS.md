# Metrics schema

Every metric lands as one JSON line in `logs/metrics.jsonl`, written by `redwater.metrics`.

| field | unit | measured where |
| --- | --- | --- |
| `response_ms` | ms | client: end of user speech -> first audio frame played |
| `stop_ms` | ms | client: speech-over-device detected -> output buffer cleared |
| `interruptions_handled` | count | harness: cut-in where the reply resumed correctly |
| `reconnects_restored` | count | harness: transport drop where the utterance survived |
| `words_heard_correct` | count | harness: reference words matched in the transcript |
| `words_reference` | count | harness: reference word count for the same utterance |

Every row also carries `mode` (`before` or `after`), `scenario`, `ts` and `commit`, so a
number can always be traced back to the code that produced it.
