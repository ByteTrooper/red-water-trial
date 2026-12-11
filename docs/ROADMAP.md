# Roadmap

Each item comes from a gap in `evidence.md`, in the order that buys the most.

## 1. Streaming recognition
The measurement says transcription is the dominant term in the response budget. Sending
audio to the recogniser while the person is still speaking leaves only the last chunk on
the critical path. Success: response time measured on a device drops without the model
changing.

## 2. Own echo suppression
Today the cancellation is the browser's. Implementing a reference-signal canceller makes
the before/after pair two of my own designs instead of "off" versus "Chrome's".
Success: words heard while the device talks, with the device's own audio as the only
interference, measured in the page.

## 3. A keyword spotter in front of the recogniser
Right now every utterance in the room goes to the recogniser and the gate decides on the
text. That is accurate and it is a privacy decision nobody has agreed to. A small
on-device spotter that only wakes the recogniser on its name removes both the compute
and the question. Success: same wake precision, with recogniser calls down by an order
of magnitude.

## 4. Real resume after a cut-in
The current behaviour answers the new instruction, and a bare "go on" replays the rest.
A person would merge the two: keep the plan, fold in the interruption. Success: an eval
where a cut-in mid-plan changes one step and the rest of the plan survives.

## 5. The board for more than one person
One JSON file with a lock is honest for one person. For a team it needs a real queue
with leases that survive a machine dying mid-task. Say so before someone finds out.
