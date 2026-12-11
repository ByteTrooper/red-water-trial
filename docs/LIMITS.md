# What this does not do

Written down so nobody has to discover it in Q&A.

1. **One conversation at a time.** Two people talking over each other is not handled. The
   detector picks the loudest rise and the brain answers one instruction.
2. **No diarisation.** The transcript does not say who spoke. The meeting summary says
   "user" because it cannot do better.
3. **The board is one file with a lock.** Fine for one person; a team needs a real queue
   with leases that survive a machine dying mid-task.
4. **Echo cancellation is the browser's.** With it off there is none, so the before/after
   pair compares "nothing" with "Chrome's canceller", not two of my own designs.
5. **The stub worker is not a model.** The unattended runs in `logs/` prove the machinery.
   The run with a real worker is the one whose judgement means anything, and it is the one
   you start yourself.
6. **No wake word model.** The gate transcribes first and decides on text. Accurate, and
   the reason the roadmap puts a spotter in front of it.
7. **Not on the Pi yet.** Everything measured here ran on a container or a laptop. The Pi
   is MUST's device and reachable only over AnyDesk.
