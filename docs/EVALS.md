# The evals

Twenty checks with thresholds, in `evals/run.py`. They run offline in well under a second,
which is why `make check` can afford to run them on every change.

| Eval | Threshold | What breaking it would look like |
| --- | --- | --- |
| `wake_precision` | 100% of 20 utterances: 14 idle lines and 6 wake lines | it answers to room chatter, or misses its own name |
| `wake_set_recall` | at least 95% of 30 ways of being called | a greeting in front of the name is ignored, which is how "morning red water" and "Red Water?" were missed |
| `off_name_false_wakes` | 0 of 32 room lines that never say the name | it answers the meeting instead of being called |
| `mention_false_wakes` | 0 of 20 lines with the name inside somebody else's sentence | a sentence about the device is answered as a sentence to it |
| `persona_routing` | at least 80% of 10 labelled requests | the PM soul answers a question that wanted a one-liner |
| `interruptions_carry_on` | at least 90% of 20 cut-ins | a cut-in leaves the conversation dead |
| `reconnects_restored` | 100% of 10 drops | the user has to repeat themselves |
| `summary_extraction` | 100% of decision, action, open question | a summary that misses the decision is worse than none |
| `permission_flow` | 100% of propose, approve, undo | something gets written before a person says yes |
| `intent_and_arguments` | at least 80% of 15 instructions, with the right title and owner | a tool call that fires with the wrong argument |
| `talk_over_during_generation` | 100% of 5 cut-ins while the reply is being written | the stale answer is spoken over the person who interrupted |
| `endpoint_judgement` | 100% of 10 labelled sentence tails | a turn ends on "remind me to", or never ends at all |
| `persona_button_changes_the_answer` | 100% of a cue-free question, both personas | the persona button changes the badge and not the words |
| `wake_phrase_is_the_configured_one` | 100% of two: the configured name wakes it, the old one does not | a deployment that renames the device still answers to its old name |
| `spoken_text_has_no_markup` | 0 of 16 spoken replies, both personas | the voice reads out an asterisk |
| `summary_invents_nothing` | 100% of empty, small talk and one decision | small talk is summarised as a decision |
| `ceiling_free_path` | 100% of six: over the ceiling, the turn is still answered | a turn over the ceiling is refused instead of answered from the built-in rules |
| `audio_ceiling_is_honest` | 100% of four: the audio budget refuses and says so | the microphone pauses without saying that typing still works |
| `rejected_proposal_writes_nothing` | 100% of turned down and never answered | a proposal nobody approved still writes |
| `code_mixed_task_success` | 100% of 37 turns in English, Hinglish and Tenglish | a follow-up asked for in Hinglish is answered with "I heard you", or a sentence about the device is answered as one to it |

Each eval writes its own log under `logs/evals/`, separate from the device log, because
test data must never be mistaken for a measurement.

The idle lines in `wake_precision` each get their own session. One session for the whole set
measures the first false wake and then nothing, because the device is already awake and the
rest of the lines are ignored for a different reason, which is how eight sentences that name
the device stayed in the clean column for a day. Eight of the fourteen idle lines now mention
the device inside somebody else's sentence, which is the shape that used to wake it.

`code_mixed_task_success` drives every turn through the real `Session` in English,
Hinglish and Tenglish and scores the outcome the person asked for, not the reply's
wording. It writes one row per turn to `logs/evals/code-mixed.json` with the sentence,
the transcript the session handed the brain, the rewrite the language layer produced and,
when the turn missed, which of `transcript`, `language` or `reasoning` failed. A miss
there is a bug report rather than a number. `COVERAGE.md` maps the areas to the tests
that hold them.

`wake_set_recall`, `off_name_false_wakes` and `mention_false_wakes` score the same
`evals/wake_set.py` in three classes, one fresh session per line, because the three fail
for different reasons and averaging them hides which one broke. They are text, not audio:
the gate decides on the transcript, so the transcript is what is scored. Recognition is
measured separately by `scripts/measure_stt.py`, and the two are never averaged.

## Adding one

Give it a threshold that would fail today if the behaviour regressed, then break the code
on purpose and watch it fail. An eval that cannot fail is a demo, not a check.
