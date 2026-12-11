# Testing playbook

The rule in this repo: a test exists because a plausible implementation gets it wrong.
If you cannot name the wrong version it catches, delete it.

## The four shapes of test here

| Shape | When | Example |
| --- | --- | --- |
| Behaviour | the product promises something a user would notice | `test_stays_quiet_until_called` |
| Contract | two parts must agree | `test_web_ids.py` (page and script) |
| Machinery | a mechanism the team depends on | `test_two_processes_cannot_claim_the_same_files` |
| Gate | the check that gates everything must itself fail | `test_a_failing_check_fails_and_stops_the_run` |

## Writing one

1. Write the wrong version first, in your head or in the file: what would a rushed
   implementation do? For barge-in that was "any energy counts".
2. Assert the behaviour that version breaks, not the internals.
3. Run it against the current code and watch it pass for the right reason.
4. Break the code on purpose and confirm the test fails. If it does not, the test is
   decoration.
5. If the test needs a clock, a network or a model, pass it in. That is why `Session`
   takes a clock and the evals run offline.

## What not to test

- Private helpers, unless a bug lived there.
- Exact strings in replies. Assert the fact the reply carries.
- Numbers that change per run. Assert the bound, and let the harness record the number.
