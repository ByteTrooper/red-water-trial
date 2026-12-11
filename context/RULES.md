# Rules (read before you touch anything)

These are the non-negotiables for this repo. They are copied from the trial brief
and the author's own constraints, and every agent works inside them.

1. **No secrets in the repo.** Keys live in `.env` (gitignored) or the OS keychain.
   A commit that adds a key is a failed task, not a small mistake.
2. **Nothing from the current employer, and no non-public company material.**
   Not a line of code, not a schema, not a screenshot, not a client name.
3. **No made-up numbers and no recycled earlier work.** Every number in
   `evidence.md` comes from a run whose log is committed under `logs/`.
   If a measurement was not taken, write "not measured yet" - never an estimate
   dressed as a measurement.
4. **Measure the thing you claim.** If the claim is "stops fast", the artifact is
   a stop-time number and the harness that produced it.
5. **One command must prove the repo is healthy:** `make check`.
6. **Agents stay in their lane.** Each task declares the files it may touch.
   Two agents never hold overlapping file scopes at the same time.
7. **Every decision that changes the shape of the build goes in `context/DECISIONS.md`**
   with the date and the reason, so a person who was not in the chat can follow it.
8. **Handoff is a deliverable.** If a new person cannot clone, run `make check`
   and know what to do next in ten minutes, the environment is not finished.
