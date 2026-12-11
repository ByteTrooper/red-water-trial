# Glossary

- **Red Water** - an AI meeting speaker: speaks only when called (by name or a button),
  stops when interrupted, asks before acting.
- **Wake gate** - the component that decides whether the device may speak at all.
  Two triggers: the wake phrase ("Red Water") and the physical/on-screen button.
- **Barge-in** - the user cutting in while the device is talking. Requires the device to
  hear the user over its own voice (echo cancellation + level gating) and stop fast.
- **Stop time** - milliseconds from the user starting to speak over the device to the
  device being silent at the speaker.
- **Response time** - milliseconds from the user finishing speaking to the first
  reply sound leaving the speaker.
- **Reconnect** - the transport dropping and the conversation resuming without the
  user repeating themselves.
- **Soul / persona** - a role the assistant wears inside one assistant: `secretary`
  (fast, terse, meeting admin) and `pm` (deep research, business insight, proposals).
- **Task scope lease** - the set of files a single agent task is allowed to touch,
  enforced by the board so parallel agents never collide.
- **Overnight run** - an unattended `teamctl overnight` pass over the queue that
  leaves a morning review.
