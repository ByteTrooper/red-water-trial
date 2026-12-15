# Metrics schema

Every metric lands as one JSON line in `logs/metrics.jsonl`, written by `redwater.metrics`.

| field | unit | measured where |
| --- | --- | --- |
| `response_ms` | ms | client: end of user speech -> first audio frame played. No row carries it yet |
| `stop_ms` | ms | client: the frame where the user's voice rose over the room -> speaker quiet. No row carries it yet |
| `words_heard_correct` | count | device: reference words the mic picked up during the heard test. No row carries it yet |
| `words_reference` | count | device: word count of the sentence shown on screen. No row carries it yet |
| `interruptions_handled` | count | harness: cut-ins where the reply resumed correctly |
| `interruptions_tried` | count | harness: cut-ins attempted, so the first field can be read as a rate |
| `reconnects_restored` | count | device: transport drops where the utterance survived |
| `reconnects_tried` | count | device: drops attempted, so the first field can be read as a rate |
| `false_wakes` | count | harness or device: times it answered a line that never said its name |
| `idle_utterances` | count | harness or device: room lines it stayed quiet through |

Every row also carries four fields that describe the row rather than the measurement:

- `mode`: `before` or `after`, which side of a change the row belongs to.
- `scenario`: `replay`, `live`, `reconnect`, or the heard test.
- `source`: who measured it, `harness` or `device`. The method labels in `evidence.md` come
  from this field, and the two are never averaged together.
- `ts` and `commit`: when the row was written, and the commit that produced it, so a number
  can always be traced back to the code that produced it.
- `note`: free text, why the row exists or what happened during it. Empty when there is
  nothing worth saying.

`tests/test_docs.py` reads this file against the rows in `logs/metrics.jsonl`, so a field
that starts appearing in the data without a line here fails the suite.
