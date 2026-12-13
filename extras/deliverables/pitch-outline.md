# Pitch outline (~10 min live) and Q&A

Source: docs/PITCH.md (written earlier, 11-12 Dec). This outline adds the openness the brief requires. Never read a number that is not in evidence.md.

## Timeline
1. 0:00-1:00 Provenance. Scaffold by Instinct (WhatsApp assistant): 22 commits 11 Dec (first about 17:07, about 1.5 h after the brief), batch early 12 Dec before 9:30. Trial work, 12-13 Dec: [FILL from git log --since and results/*.md].
2. 1:00-3:00 Environment as a one-person team: shared context (`context/`), file-scope leases, worktree per task, self-check gate, overnight run + morning review. Show diagram.
3. 3:00-4:30 Why a week's work in a day: a legacy team loses time in handoffs, not typing: context in heads, same-file edits, review waits, silent nights. Each became a file, a lease, a command, a report. Evidence: first run 4 tasks in 5.6 s, wall clock, stub worker. Be clear that 5.6 s is the machinery, not model work.
4. 4:30-7:00 Red Water live: wake gate, cut-in, reconnect, propose/approve/undo, PM soul.
5. 7:00-8:30 Numbers: noisy-room false stops 5/5 to 0/5, voice 5/5; interruptions 20/20; reconnects 10/10; wake precision 100%; STT 589 ms warm for 11.0 s. Rows still empty: [FILL/CHECK response_ms, stop_ms, words heard].
6. 8:30-9:30 Surprises and what failed (below).
7. 9:30-10:00 Next: streaming recognition, own echo suppression, keyword spotter; close with two-people-at-once.

## Surprises and what failed (all in repo)
- 9 defects the environment found in itself (evidence.md), including the stop clock measuring from detector fire rather than speech start.
- Cold clone exposed 3 defects (scope check on new folders, PermissionError not counted as failure, gate in repos without linters).
- Flaky 120 ms wait in the device simulator failed `make check` once on a cold run; fixed in 15965b1 (500 ms).
- `tests/test_demo.py` subprocess failure once, cause not found [CONFIRM].
- All overnight runs used the stub worker; no real-model overnight run yet [CONFIRM at presentation].
- Not on the Pi yet [CONFIRM].

## Likely Q&A
- **Is this earlier work presented as new?** No: say what Instinct built and when, point at the dated log. Trial-window commits are the ones after 12 Dec 09:30.
- **One person, really?** One human; Instinct and Claude Code are tools, listed in what-you-used.md. Say who decided what: [FILL].
- **How does shared context work?** `context/` read at the start of every task; decisions are dated entries in DECISIONS.md.
- **Why a week in a day?** Cite the four time sinks above; do not claim a measured ratio. [No baseline measured; say so.]
- **Does it work with a real model?** Machinery proven with the stub; real worker run [FILL or "not yet"].
- **Two people talking at once?** Not handled (docs/LIMITS.md): loudest rise wins, no diarisation.
- **Response time?** [FILL from results/*.md]; transcription is the dominant term (589 ms for 11 s of audio on 1 vCPU), hence streaming recognition next.
- **Why Python/stdlib, no framework?** ~400 lines I can explain; COSTS.md "Not used".
- **What cost?** Nothing extra bought; see what-you-used.md.
- **What would break with ten people?** One JSON board with a lock; needs a real queue.
