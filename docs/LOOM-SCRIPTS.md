# The two Looms

Both are mandatory and both are capped at 5 minutes. Record the screen, talk over it,
and do not edit out a failure: the brief asks for one.

## Loom 1 - the prototype demo (target 4:30)

**0:00-0:20** "This is Red Water. It is a meeting speaker that is only allowed to speak
when it is called. Everything you are about to see is measured on screen as it happens."

**0:20-1:00 - it stays quiet.** Leave it running while you talk about something else for
twenty seconds. "Nothing. That is the feature." Then say "Red Water, what did we decide?"
and let it answer.

**1:00-2:00 - you cut in.** Start a longer answer, cut in mid-sentence. Point at the stop
time that appears. Then say "go on" and let it finish the rest. "That is the resume, not a
retry: it kept the sentence."

**2:00-2:40 - the network drops.** Press *Simulate drop*, wait, and show it coming back
with the utterance intact. Say what the counter says.

**2:40-3:30 - it asks first.** "Red Water, follow up for Ana to send the deck." It
proposes. Do not approve yet: "nothing is written yet." Approve, show the task, then
undo, and show the list is exactly as it was.

**3:30-4:00 - the room noise failure, shown on purpose.** Run the replay harness in
`before` mode, then `after`. "Same code, one flag: 5 false stops out of 5, then zero."
This is the "including a failure" the brief asks for, and it is more convincing than a
happy path.

**4:00-4:30 - the numbers.** Scroll `evidence.md`. Say which rows are measured on the
device and which are still "not measured yet". Do not skip that sentence.

## Loom 2 - how AI was used (target 4:30)

**0:00-0:40** "I used AI for the whole build, and here is the shape of it: an agent team
in the repo, and me as the reviewer. Two things went wrong in ways worth showing."

**0:40-2:00 - the environment.** Show `context/`, then `teamctl board`, then a task's
prompt file in `logs/run-*/`. "Every agent reads the same rules file, and a task cannot
claim a file another task holds. That is the difference between four agents and four
agents that produce a diff I can merge."

**2:00-3:20 - the wrong answer that a test caught.** Show
`test_before_mode_fires_on_noise_that_after_ignores` failing, then the fix, then the
5/5 to 0/5 result. "The first fix looked right and passed a hand run. The test is what
killed it."

**3:20-4:10 - the wrong answer that only an end-to-end test caught.** Show the smoke test
failing on the button step, `docs/INCIDENTS.md`, and the fix. "Every unit test was green
because each one set up its own state. Nothing had ever asked what happens after the
device finishes talking."

**4:10-4:30** "What I changed about how I work: no claim without a log, and the harness
runs the check, not the worker." Then show `make check` green.
