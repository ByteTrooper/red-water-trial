# Loom 1 - demo (target 4:30, hard cap 5:00)

Draft. Placeholders in [BRACKETS] are filled from results/*.md or evidence.md before recording. Say no number that is not in evidence.md.

## 0:00-0:25 Provenance first (say this before anything else)
"Before the demo, what is new and what is not. The scaffold, the agent-team harness and the first version of Red Water were built earlier by a WhatsApp assistant I run, called Instinct. The git log shows it: 22 commits dated 11 Dec starting about 17:07, roughly 1.5 hours after the brief reached me, and a further batch early on 12 Dec before the 9:30 start. What I did during the trial, 12-13 Dec, is [FILL: list from results/trial-work.md and git log --since='2026-12-12 09:30']. I will mark each thing on screen as scaffolded or built-in-trial."
On screen: `git log --format='%h %ad %s' --date=iso` scrolled, with the 09:30 line marked.

## 0:25-1:10 The environment (scaffolded earlier; one run shown live)
- `teamctl demo` (about 11 s in the cold-clone measurement, evidence.md): one task lands, one stopped by the gate, one stopped by file scope. Point at the two refusals.
- `teamctl morning`: say the worker line out loud: "deterministic stub, no model". Every overnight run so far used the stub; [FILL: result of any real-model run from results/overnight-*.md, or say there is none].

## 1:10-3:20 Red Water live (browser page, mic)
1. Room talk is ignored; "Red Water, what did we decide?" gets an answer. (wake gate)
2. **Interruption shown:** cut in mid-answer. Point at the stop time in the panel: [FILL stop_ms from results/device-*.md; if still empty, say "not measured yet on a speaker and mic" and show the row]. Say "go on" and it resumes.
3. Simulated drop: it reconnects with the utterance intact (device run, real Chrome, 10/10 per evidence.md; the drop is a page-initiated socket close, not a pulled cable, say so).
4. Propose, approve, undo on the mock tool.
5. PM soul takes over on a business question, announced.

## 3:20-4:15 A failure, shown not described
Pick one, live, and do not hide it:
- **A (preferred, real):** the naive barge-in detector in `before` mode: steady room noise stops the device 5 of 5 times when nobody spoke; `after` mode 0 of 5, voice still 5 of 5 (evidence.md, logs/replay-*.json). Cost: detection 20 ms to 40 ms.
- **B:** a gate refusal from `teamctl demo` shown with its reason.
- **C:** a row in evidence.md still reading "not measured yet" (response time, stop time, words heard) [CHECK whether still empty when recording].
Say: "this is the part the brief calls fail-able if I invented it, so it stays empty or real."

## 4:15-4:40 Close
"Honest limits: one conversation at a time, no diarisation, not yet run on the Pi [CONFIRM], stub worker is not a model. Repo and evidence.md have the rest."

## Pre-record checklist
- [ ] `make check` green on the machine being recorded (flakiness note: tests have failed once on a cold run, see loom2).
- [ ] mic working, else type in the box and say so.
- [ ] Numbers on screen match evidence.md at recording time.
