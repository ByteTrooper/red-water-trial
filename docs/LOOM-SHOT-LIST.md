# Loom shot list: two recordings, one take each

Everything below runs from a clean `main` at the commit you are recording. Open one terminal
in the repo root before you press record. Two windows, two Looms, no editing.

Before you start, once:

```bash
git checkout main && git pull
make check                 # must end with lint=pass, test=pass, evals=pass
```

If that is not green, stop and do not record.

## Loom 1, the agent-team environment (about four minutes)

| # | Screen | Do exactly this | Say, roughly |
| --- | --- | --- | --- |
| 1 | Terminal, repo root | Type `teamctl board` | "This is the queue the work comes from. Each task declares the files it will touch." |
| 2 | Same terminal | Type `teamctl plan` | "Planning seeds the queue from the backlog, and nothing is claimed until a worker takes it." |
| 3 | Same terminal | Type `teamctl demo`, let it finish | "Three throwaway tasks in a scratch clone: one lands, one is stopped by the gate, one by its file scope. It prints what it did." |
| 4 | Same terminal | Scroll to the gate output, stop scrolling | "The gate is the point. A worker that writes a bad test cannot land it." |
| 5 | Same terminal | Type `teamctl stats` | "Its own numbers, read out of the log: runs, tasks, what the gate stopped, how long a check takes." |
| 6 | Same terminal | Type `git log --oneline -12` | "Every task is one commit, and the message says which role and which task produced it." |
| 7 | Stop recording | | |

Do not open an editor in this Loom. Nothing here needs one.

## Loom 2, Red Water (about five minutes)

| # | Screen | Do exactly this | Say, roughly |
| --- | --- | --- | --- |
| 1 | Terminal, repo root | Type `make redwater`, wait for the port line | "One process: the page, the socket, the recogniser and the voice." |
| 2 | Browser, `http://127.0.0.1:8765` | Click **Start listening** once. Wait for the badge to say listening | "The microphone is open with echo cancellation on. It hears me, not itself." |
| 3 | Same tab | Say: "Red Water, we decided to ship Friday, and Ana owns the deck." Wait for the reply | "It answers only when called by name." |
| 4 | Same tab | While it is still speaking, cut in: "stop, Red Water, what is next?" | "That is a cut-in: playback stopped the moment I spoke, and it took the new instruction." |
| 5 | Same tab | Say: "Red Water, follow up for Ana to send the deck." Look at the proposal | "It proposes, it does not act. Nothing is written until I approve." |
| 6 | Same tab | Click **Approve**, then click **Undo** | "Approved writes the task, undo takes it back. Same for reject." |
| 7 | Same tab | Say: "Red Water, summarise the last ten minutes." | "Decisions, owners and open questions, pulled from what was actually said." |
| 8 | Same tab | Click **PM** (persona), ask: "what is the risk of delaying the launch?" | "Second soul, same transcript, a business read instead of a meeting note." |
| 9 | Same tab | Click **Simulate drop**, wait for the recovery line | "The socket drops and comes back with the utterance intact." |
| 10 | Second terminal tab | `curl -s localhost:8765/metrics/summary \| python -m json.tool` | "Every number in evidence.md comes from this log, including the stop time measured in the page, from my speech, not from the detector." |
| 11 | Stop recording | | |

Two things to keep out of both Looms: no keys on screen, and no other person's meeting
content. Use the sentences above, which are fictional.

## If something goes wrong on camera

Say what you expected and keep going; a failed step that you name is stronger than a cut.
If the microphone does not open, type the same sentence in the box and carry on.

## The silent screen recordings

Two silent, captioned screen recordings are in `docs/`, made by driving the real page and the
real commands, so his ten minutes is a voice track laid over the picture:

| file | length | what is on screen |
| --- | --- | --- |
| `docs/loom2.mp4` | 45 s | the local page: microphone opens, wake by name, a follow-up proposed, approve, undo, a recap, a socket drop and recovery, and the page's own metrics |
| `docs/loom1.mp4` | 30 s | the team environment: the queue, `plan --fresh`, `teamctl demo` with one task landed and two stopped, and `teamctl stats` |

Both are 1440x900, H.264, no audio. Captions are burned in, so they are watchable muted.
