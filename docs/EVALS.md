# The evals

Six checks with thresholds, in `evals/run.py`. They run offline in well under a second,
which is why `make check` can afford to run them on every change.

| Eval | Threshold | What breaking it would look like |
| --- | --- | --- |
| `wake_precision` | 100% of 12 utterances | it answers to room chatter, or misses its own name |
| `persona_routing` | at least 80% of 10 labelled requests | the PM soul answers a question that wanted a one-liner |
| `interruptions_carry_on` | at least 90% of 20 cut-ins | a cut-in leaves the conversation dead |
| `reconnects_restored` | 100% of 10 drops | the user has to repeat themselves |
| `summary_extraction` | 100% of decision, action, open question | a summary that misses the decision is worse than none |
| `permission_flow` | 100% of propose, approve, undo | something gets written before a person says yes |

Each eval writes its own log under `logs/evals/`, separate from the device log, because
test data must never be mistaken for a measurement.

## Adding one

Give it a threshold that would fail today if the behaviour regressed, then break the code
on purpose and watch it fail. An eval that cannot fail is a demo, not a check.
