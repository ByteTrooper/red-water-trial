# The evals

Forty-six checks with thresholds, in `evals/run.py`. They run offline in well under a second,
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
| `multiturn_tool_selection` | 100% of a three-turn conversation | an action appears on the question turn, or an old proposal leaks into the next question |
| `ambiguous_request_does_not_act` | 100% of three vague requests | a follow-up is created with a guessed title |
| `out_of_scope_refusal` | 100% of three requests it cannot do | it says "Done." for something that never happened |
| `no_write_without_approval_across_a_drop` | 100% of propose, drop, approve | the proposal is lost with the socket, or the approval writes twice |
| `cut_in_keeps_the_proposal` | 100% of a cut-in with a proposal waiting | the question is cut in and the waiting approval is discarded |
| `wake_under_room_noise` | 100% of three noisy rooms and three voices | room noise stops it, or a voice in the room does not |
| `one_wake_does_not_license_the_room` | 100% of one call and one uncalled sentence | the next sentence in the room is answered |
| `button_licenses_one_sentence` | 100% of one press and one uncalled sentence | the button licenses the rest of the conversation |
| `wake_variants_give_the_same_instruction` | 100% of five spellings of the name | a misheard name reaches the brain as part of the instruction |
| `persona_switch_announced_once` | 100% of a switch and the turn after it | the switch is announced on every turn that follows |
| `approval_question_matches_action` | 100% of the spoken question and the action | the model's sentence is spoken instead of the action's |
| `proposal_survives_a_question` | 100% of a proposal and an unrelated question | a question silently discards a waiting approval |
| `undo_keeps_the_other_task` | 100% of two approved tasks and one undo | undo takes the other task with it |
| `unknown_action_is_an_error_not_a_crash` | 100% of an id that never existed | the session crashes, or writes something |
| `code_mixed_english` | 100% of the English turns | the lexicon rewrites English, or English stops working |
| `code_mixed_hinglish` | 100% of the Hinglish turns | Hinglish is answered with "I heard you" |
| `code_mixed_tenglish` | 100% of the Tenglish turns | Tenglish is answered with "I heard you" |
| `unknown_language_passes_through` | 100% of three sentences it does not know | an unknown language is guessed at and acted on |
| `rules_turn_latency` | 100% of 20 turns under 250 ms | a turn on the free path takes longer than a spoken turn allows |
| `transcript_never_reaches_the_metrics` | 100% of a dictated phrase and the log | what was said is written into the numbers file |
| `tool_call_is_audited` | 100% of one tool call | a tool runs with no record of it |
| `negated_decision_is_not_a_decision` | 100% of two negated decisions | "we did not agree to ship" is summarised as a decision |
| `recall_quotes_the_number` | 100% of a dictated number | the number comes back wrong, or the answer is unattributed |
| `garbage_input_does_not_crash` | 100% of empty, blank, punctuation and a wall of text | an empty or huge transcript takes the session down |
| `long_instruction_is_bounded` | 100% of a 6,000-character instruction | a long instruction is echoed back, or takes seconds to answer |
| `stop_detection_within_budget` | 100% of six cut-ins under 100 ms | a cut-in is missed, or takes longer than a word |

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
