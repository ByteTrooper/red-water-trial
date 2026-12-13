Synthetic test clips for the "Upload an audio file" option (16 kHz mono WAV, each under 15 s).
They are NOT real recordings. Speech: Piper text-to-speech (en_US-lessac-medium as speaker A; en_US-lessac-low,
pitch-lowered, as speaker B; both are one underlying speaker family, so the two voices are similar). Background:
DEMAND room noise (living room / cafeteria) mixed at 20 dB (clips 1-4) and 6 dB (clip 5) signal-to-noise.

1-wake-question.wav (4.9 s)
  "Red Water, what time is the meeting?"
  Expected: wakes, replies with the rules-engine answer (it has no clock).
2-meeting-decision.wav (12.5 s)  A, B, A, B
  "Should we ship on Friday?" / "I think we should wait for QA." / "Fair. We decided: we ship on Monday." / "Agreed."
  Expected: no reply (no wake word); the text is kept as meeting context.
3-action-item.wav (6.7 s)  A, B
  "We still need to send the deck." / "Red Water, follow up for Ana to send the deck."
  Expected: wakes, proposes a follow-up and waits for approval.
4-summary-request.wav (7.0 s)  A, B
  "We decided to ship on Friday." / "Red Water, summarize the meeting."
  Expected: wakes, replies with a summary listing the decision.
5-noisy-chatter.wav (12.5 s)  A, B, A, B
  "Did you see the game last night?" / "No, I fell asleep. Was it good?" / "Wild ending. Lunch on Friday?" / "Sure, the usual place."
  Expected: no reply (no wake word), over loud cafeteria babble.
