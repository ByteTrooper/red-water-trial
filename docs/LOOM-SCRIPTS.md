# The two Looms

Both are mandatory and both are capped at 5 minutes. Record the screen, talk over it,
and do not edit out a failure: the brief asks for one.

## Before you press record

- [ ] `make check` is green, so nothing surprises you mid-sentence.
- [ ] `make redwater` is running and the page is open at `http://127.0.0.1:8765`.
- [ ] The browser has microphone permission, and `curl -s localhost:8765/health` shows
      `"stt_ready": true`. If it is false, record the typed path and say why.
- [ ] Notifications off, one window, terminal at 16pt so the numbers are readable.
- [ ] `curl -s localhost:8765/metrics/raw` returns empty, so the counters start at zero.

## Loom 1 - the prototype demo (target 4:30)

**0:00-0:20** "This is Red Water. It is a meeting speaker that is only allowed to speak
when it is called. Everything you are about to see is measured on screen as it happens."

**0:20-1:00 - it stays quiet.** Leave it running while you talk about something else for
twenty seconds. "Nothing. That is the feature." Then say "Red Water, what did we decide?"
and let it answer.

**1:00-2:00 - you cut in.** Start a longer answer, cut in mid-sentence. Point at the
stop time that appears in the panel. Then say "go on" and let it finish the rest. (The
counter under *Interruptions* is what the 20-trial number comes from.) "That is the resume, not a
retry: it kept the sentence."

**2:00-2:40 - the network drops.** Press *Reconnect test (10 drops)*. It closes the socket
ten times mid-reply and the conversation comes back each time. While it runs, say what is
happening: "each of those is a real socket close, the page reconnects on its own, and the
server hands back the same conversation because it kept the utterance." Then read the
*Reconnects* counter, which should read 10 / 10. If you are short of time, *Simulate drop*
does one, but ten is the number the brief asks for.

**2:40-3:30 - it asks first.** Say "Red Water, follow up for Ana to send the deck." It
proposes. Do not press *Approve* yet: "nothing is written yet." Then *Approve*, show the
task exists, then *Undo*, and show the list is exactly as it was.

**3:30-4:00 - the room noise failure, shown on purpose.** Run these two, in this order,
and let the output sit on screen:

```
python -m redwater.replay --mode before --tries 5
python -m redwater.replay --mode after  --tries 5
```

"Same code, one flag: five false stops out of five in a noisy room, then zero, and the
voice is still detected five out of five in both." This is the failure the brief asks to
see, and it is more convincing than a happy path.

**4:00-4:30 - the numbers.** Scroll `evidence.md`. Say which rows are measured on the
device and which are still "not measured yet". Do not skip that sentence; a reviewer who
hears you be straight about a gap trusts the rows that are filled.

## Loom 2 - how AI was used (target 4:30)

**0:00-0:40** "I used AI for the whole build, and here is the shape of it: an agent team
in the repo, and me as the reviewer. Two things went wrong in ways worth showing."

**0:40-2:00 - the environment.** Run `teamctl demo` and let it finish on screen: three
tasks in a scratch clone, one that lands and two the environment refuses. Then show
`context/` and a task's prompt file in `logs/run-*/`. "Every agent reads the same rules
file, and a task cannot claim a file another task holds. The third line is the part that
matters: a worker that reaches outside its scope is stopped, not merged. That is the
difference between four agents and four agents that produce a diff I can merge."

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
