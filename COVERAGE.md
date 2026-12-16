# Coverage

What the suite actually pins down, area by area, and the break each test was shown to
catch. A count says how much there is; this page says what it is worth.

The rule the repo already holds tests to (`docs/TESTING-PLAYBOOK.md`): a test exists
because a plausible implementation gets it wrong. On the night of 16-17 December that
rule was applied literally to every test and eval added here: the behaviour was broken
on purpose in the working copy, the named test was run and required to fail, the file
was restored and the same test required to pass again. The mutation is named in the
table so it can be repeated by hand.

## Areas and the tests that hold them

| Area | Tests | The wrong version it catches |
| --- | --- | --- |
| Wake classes kept apart | `tests/test_wake.py`, `tests/test_wake_set.py`, evals `wake_set_recall`, `off_name_false_wakes`, `mention_false_wakes`, `wake_precision` | one score for "did it wake" that hides which class broke: a missed call, a name mentioned in passing, or room talk |
| Code-mixed turns | `tests/test_code_mixed.py`, eval `code_mixed_task_success` | a room that speaks Hinglish and Tenglish gets "I heard you" on the free path, or a sentence about the device is answered as one to it |
| Lease expiry and handover | `tests/test_lease_reclaim.py`, `tests/test_lease_handover.py`, `tests/test_team_leases.py`, `tests/test_leases_concurrency.py` | an abandoned claim holds its files forever, or a worker that lost its claim writes the verdict onto the new owner's task |
| Out-of-scope refusal | `tests/test_team_scope.py`, `tests/test_overnight.py` (`a task cannot write outside its scope`), `tests/test_assistant_tools.py` (`an unknown tool is a recorded refusal`) | a worker edits a file it did not lease, or a model invents a tool and the session crashes |
| Silenced-test gate | `tests/test_suppression_gate.py` | a builder deletes or xfails a failing test to get past the gate |
| Reconnect and half-finished work | `tests/test_socket_recovery.py`, `tests/test_recovery.py`, `tests/test_session.py` (`drop_and_resume_keeps_the_utterance`), `tests/test_lease_reclaim.py` (`a run after a killed run finishes the work`) | the user hears the first sentence twice after a drop, or a killed run leaves a task nobody can pick up |
| Approval and undo | `tests/test_approval_paths.py`, `tests/test_approval_trail.py`, `tests/test_approval_question.py`, `tests/test_tools.py`, evals `permission_flow`, `rejected_proposal_writes_nothing` | something is written before a person says yes, a second approve writes twice, or undo takes an unrelated task with it |
| The ten-defect self test | `tests/test_gate_selftest.py`, `scripts/gate_selftest.py` | the self test's anchors rot, every defect reports "not applied", and the mechanism that proves the gate works is dead while looking maintained |
| The gate itself | `tests/test_gate.py`, `tests/test_merge_gate.py` | a failing check is treated as a pass, or a task whose check failed is merged anyway |

## The code-mixed eval

`evals/code_mixed.py` scores one turn at a time in English, Hinglish and Tenglish
through the real `Session`: the wake gate, the router, the rules brain, the proposal
path and the permission rule are the ones the device runs. Every row in
`logs/evals/code-mixed.json` carries the sentence, the exact transcript the session
handed the brain, the English the language layer produced from it, the outcome, and -
when the turn missed - which of three things failed:

| Class | Meaning |
| --- | --- |
| `transcript` | the sentence never reached the brain intact: the gate sliced it, or the tail after the name was empty |
| `language` | the words arrived intact, are not English, and the lexicon did not know them |
| `reasoning` | readable English arrived and the brain chose the wrong action anyway |

That column is why the eval exists. `intent_and_arguments` already scores intent and
arguments in English; a miss there is one number. A miss here is a bug report that
names the layer.

The turns are labelled before the lexicon was written, and the lexicon is deliberately
closed: a sentence it does not recognise is passed through unchanged, so the failure
mode of a gap is the old behaviour, never a guess. `tests/test_code_mixed.py` holds
that promise, holds the English no-op, and holds the three classes apart.

## The mutation checks

Each row was run as: apply the mutation, run the named test, require failure, restore,
run it again, require a pass. All of them caught.

| # | Area | Mutation applied | Caught by |
| --- | --- | --- | --- |
| M1 | language | the rule list is empty: nothing is ever rewritten | `test_a_code_mixed_instruction_is_read_as_the_english_it_carries` |
| M2 | language | a rule that rewrites "what did we decide" | `test_an_english_instruction_is_never_rewritten` |
| M3 | language | an unknown sentence returns a fixed guess instead of itself | `test_a_sentence_the_lexicon_does_not_know_is_passed_through` |
| M4 | language | the object loses its article ("about the pricing page" -> "about pricing page") | `test_a_code_mixed_instruction_is_read_as_the_english_it_carries` |
| M5 | language | `language_of` answers "en" for everything | `test_language_is_read_from_distinctive_words_only` |
| M6 | wake | the gate no longer accepts a code-mixed instruction after the name | `test_a_code_mixed_call_after_the_name_wakes_the_device` |
| M7 | wake | the gate accepts any tail after the name | `test_a_code_mixed_sentence_about_the_device_still_does_not_wake_it` |
| M8 | evals | a lost transcript is reported as a reasoning error | `test_a_miss_is_classified_by_the_transcript_the_agent_read` |
| M9 | evals | the row stops carrying the transcript the agent read | `test_every_turn_logs_the_transcript_beside_the_outcome` |
| M10 | brain | recall keeps the question in the list of things it may quote | `test_recall_quotes_the_detail_and_not_the_question` |
| M11 | evals | one Tenglish verb form stops matching | eval `code_mixed_task_success` |
| M12 | evals | the rewrite column is dropped from the row | eval `code_mixed_task_success` (column check) |
| M13 | leases | a stale token may write a verdict onto another worker's claim | `test_a_worker_that_lost_its_lease_cannot_finish_the_task` |
| M14 | leases | a dead worker's heartbeat keeps the new claim alive | `test_the_old_heartbeat_cannot_keep_the_new_claim_alive` |
| M15 | leases | the token outlives the claim it named | `test_the_holder_can_finish_and_the_claim_ends_with_the_status` |
| M16 | leases | every claim shares one token | `test_a_fresh_claim_gets_a_token_that_names_only_itself` |
| M17 | leases | the runner skips the ownership check before it commits | `test_the_runner_does_not_finish_a_task_it_no_longer_owns` |
| M18 | recovery | the resume speaks the whole reply instead of the remainder | `test_a_drop_mid_reply_resumes_only_the_sentences_not_yet_spoken` |
| M19 | recovery | a resume with nothing to restore claims it restored something | `test_a_drop_in_a_quiet_room_restores_nothing_and_claims_nothing` |
| M20 | self test | a defect anchor is reverted to the line it used to point at | `test_every_defect_anchor_still_matches_the_line_it_breaks` |
| M21 | self test | an injected line loses its `injected` marker | `test_every_defect_names_what_breaks_and_marks_its_own_line` |

M20 was not hypothetical. Two of the ten defects in `scripts/gate_selftest.py` - the
wake gate and the summary - were anchored to lines that no longer existed, so
`make gate-selftest` would have reported them "not applied" and caught eight defects
while claiming ten. Both anchors now point at the code that runs, and the test above
fails the gate the day one of them rots again.

## What this does not cover, and why

- **The two device latency rows.** Response time and stop time need a microphone, a
  speaker and the page's clock. `scripts/measure_device.py` measures the server half
  over a loopback socket with recorded speech, and says in its own docstring what it
  leaves out. Neither row is measured on the physical Pi, and no number here stands in
  for one.
- **Open-ended Hindi and Telugu.** The lexicon covers the instruction shapes a meeting
  produces, not the language. Anything else falls through to the old behaviour. The
  hosted model handles the rest when it is selected; the free path does not.
- **Devanagari and Telugu script.** A recogniser can return them and the wake gate
  works on Latin text, so those transcripts are not read. Written down in
  `docs/LIMITS.md`.
- **Approval and undo in code-mixed speech.** "Theek hai" is said constantly in a
  meeting and a mis-heard one must never approve or undo an action, so those words stay
  English on purpose.
- **Two people talking at once, diarisation, and the Pi itself.** Already listed in
  `docs/LIMITS.md`; nothing here changes them.
