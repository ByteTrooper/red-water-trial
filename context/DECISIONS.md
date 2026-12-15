# Decisions

Newest first. Each entry: what, why, what it costs. A decision here is binding
until a later entry replaces it.

## 2026-12-11 - Local-first stack, cloud as an upgrade
**What:** default stack is browser `speechSynthesis` for TTS, local `faster-whisper`
for STT, and a deterministic rule brain; Groq/Sarvam/Deepgram/ElevenLabs are optional
adapters behind the same interfaces.
**Why:** the trial's own rules say no secrets in the repo and everything measured for
real. A local stack means the numbers can be reproduced by a reviewer with no keys,
and the Pi 5 can run the same code. Cloud adapters stay for quality comparison.
**Cost:** the rule brain is dumber than an LLM; the demo's research/persona quality
depends on adding a Groq key (free tier).

## 2026-12-11 - Git worktree per task instead of branches in one checkout
**What:** every claimed task runs in its own `git worktree` under `.wt/`.
**Why:** parallel agents editing one working tree corrupt each other's state; worktrees
give each agent a real filesystem with real `git status`, so a task's diff is exact.
**Cost:** a little disk per task, and a merge step the reviewer owns.

## 2026-12-11 - File-scope leases on the board, not locks in the prompt
**What:** a task declares `files: [...]`; the board refuses a claim that overlaps a
live lease.
**Why:** "don't step on each other" has to be machinery, not a polite instruction.
**Cost:** planning has to name files. Planner's job.

## 2026-12-11 - Measure stop time at the speaker, not in the server
**What:** stop time is computed in the browser client from the audio frame where
speech-over-device begins to the moment the output buffer is actually cleared.
**Why:** a server-side number would measure the wrong thing - the user hears the
speaker, and the queue in the client is what keeps it talking after the server stops.
**Cost:** the honest number is larger than a server-side one. That is the point.

## 2026-12-11 - Deterministic stub adapter so CI needs no model
**What:** `team/adapters/stub.py` performs real, checkable work with no LLM.
**Why:** `make check` must pass on a fresh clone with no keys, and the harness itself
must be testable.
**Cost:** the stub is not a model. It proves plumbing, not intelligence, and evidence
says so wherever it is used.

## 2026-12-11 - Reconnect keeps the utterance, not just the socket
**What:** on a transport drop the server keeps the in-flight user utterance and the pending reply for 30 s and replays it when the socket returns.
**Why:** "resumes the conversation" fails if the user has to repeat themselves. Keeping the utterance is what makes it a resume instead of a retry.
**Cost:** a small server-side session buffer, and a rule that a resumed session may not change persona mid-utterance.

## 2026-12-15 - The demo's ceilings are per address, and the turn ceiling answers anyway
**What:** sixty turns and five minutes of audio an hour from one address, two hundred paid
answers a day for the whole demo. Over the turn ceiling the turn is still answered, from the
built-in rules and the browser's voice; only the audio ceiling refuses, and that sentence says
typing still works.
**Why:** the ceiling was per address and a panel sits behind one address, so ten turns an hour
was ten for the whole room and the eleventh was refused. Sixty is what a room cannot reach in
ten minutes. The daily cap stops a link that travelled: Sarvam's speech is the only line that
can run out, at about forty-five paise a turn, so two hundred a day is roughly six days of
worst-case burn on the balance that was left.
**Cost:** a refused reviewer is worse than a slow one, so the refusal had to become an answer.
The arithmetic and the balances it came from sit in the README next to the numbers.

## 2026-12-15 - Evals gate promises, and the docs are held to the code by tests
**What:** the offline evals went from twelve to nineteen, and every one added measures a
promise the page or the docs make rather than another way of counting the same behaviour: the
free path over the ceiling, the audio ceiling telling the truth, a proposal nobody approved
writing nothing, a rejected proposal writing nothing, the persona button changing the words and
not only the badge, the configured wake phrase being the one that wakes it, and no markup in
anything the device speaks. Two tests now bind the documents to the code: the eval table in
`docs/EVALS.md` must list every eval in the tuple and the right number of them, and the three
ceilings in the README must equal the defaults the code enforces.
**Why:** a document that says twelve when the tree has nineteen is the same class of small lie
as a test count in prose, and a reviewer who counts gets a different answer from the page than
from the code.
**Cost:** every new eval needs a mutation that proves it can fail, or it is decoration.

## 2026-12-15 - Snapshots are dated tags, and a release carries the account
**What:** each snapshot that passes is tagged `as-submitted-YYYY-MM-DD`, and the newest one is
also published as a release with what changed in it. `START-HERE` names the dated tags and says
the undated `known-good` tag is older than the branch and is not the way back.
**Why:** the recovery instruction pointed at a tag 186 commits and a different line of history
away, so the one instruction for getting to something green led somewhere the rest of the page
did not describe. The undated tag stays because deleting a published tag breaks any link to it.
**Cost:** the tag and the branch head drift apart as work continues; a snapshot is a point, not
a moving pointer, and the release says which commit it is.

## 2026-12-15 - Changes go through a pull request, including documents
**What:** from this date every change is a branch and a pull request against `demo-live`,
merged only when `make check` is green on the branch, and the head branch is deleted after the
merge. A branch that cannot get green is not merged.
**Why:** the review trail had three pull requests and then a long run of direct commits, which
is a trail that stops rather than one that was never started.
**Cost:** slower for a one-line change, and no retrospective pull requests for work already
merged, because a trail reconstructed after the fact is theatre.
