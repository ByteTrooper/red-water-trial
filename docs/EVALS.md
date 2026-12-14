# The evals

Nine checks with thresholds, in `evals/run.py`. They run offline in well under a second,
which is why `make check` can afford to run them on every change.

| Eval | Threshold | What breaking it would look like |
| --- | --- | --- |
| `wake_precision` | 100% of 20 utterances: 14 idle lines and 6 wake lines | it answers to room chatter, or misses its own name |
| `persona_routing` | at least 80% of 10 labelled requests | the PM soul answers a question that wanted a one-liner |
| `interruptions_carry_on` | at least 90% of 20 cut-ins | a cut-in leaves the conversation dead |
| `reconnects_restored` | 100% of 10 drops | the user has to repeat themselves |
| `summary_extraction` | 100% of decision, action, open question | a summary that misses the decision is worse than none |
| `permission_flow` | 100% of propose, approve, undo | something gets written before a person says yes |
| `intent_and_arguments` | at least 80% of 15 instructions, with the right title and owner | a tool call that fires with the wrong argument |
| `talk_over_during_generation` | 100% of 5 cut-ins while the reply is being written | the stale answer is spoken over the person who interrupted |
| `endpoint_judgement` | 100% of 10 labelled sentence tails | a turn ends on "remind me to", or never ends at all |

Each eval writes its own log under `logs/evals/`, separate from the device log, because
test data must never be mistaken for a measurement.

The idle lines in `wake_precision` each get their own session. One session for the whole set
measures the first false wake and then nothing, because the device is already awake and the
rest of the lines are ignored for a different reason, which is how eight sentences that name
the device stayed in the clean column for a day. Eight of the fourteen idle lines now mention
the device inside somebody else's sentence, which is the shape that used to wake it.

## Adding one

Give it a threshold that would fail today if the behaviour regressed, then break the code
on purpose and watch it fail. An eval that cannot fail is a demo, not a check.
