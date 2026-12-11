# Metrics schema

Every metric lands as one JSON line in `logs/metrics.jsonl`, written by `redwater.metrics`.

| field | unit | measured where |
| --- | --- | --- |
| `response_ms` | ms | client: end of user speech -> first audio frame played |
| `stop_ms` | ms | client: the frame where the user's voice rose over the room -> speaker quiet |
| `interruptions_handled` | count | harness: cut-in where the reply resumed correctly |
| `reconnects_restored` | count | harness: transport drop where the utterance survived |
| `words_heard_correct` | count | device: reference words the mic picked up during the heard test |
| `words_reference` | count | device: word count of the sentence shown on screen |

Every row also carries `mode` (`before` or `after`), `scenario`, `ts` and `commit`, so a
number can always be traced back to the code that produced it.
