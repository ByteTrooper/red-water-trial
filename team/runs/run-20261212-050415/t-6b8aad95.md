<!-- record
{
  "run": "run-20261212-050415",
  "task": "t-6b8aad95",
  "title": "Write the on-device runbook",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "review",
  "duration_s": 0.0,
  "commit": "7c0d86a",
  "files_changed": [
    "docs/ON-DEVICE.md"
  ],
  "out_of_scope": [],
  "silenced_tests": [],
  "selfcheck": "lint=pass, test=pass, evals=pass",
  "prompt": "logs/run-20261212-050415/t-6b8aad95.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261212-050415 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "APPROVE",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the gate is green: lint=pass, test=pass, evals=pass"
  }
}
-->

# t-6b8aad95 - Write the on-device runbook

**review** · builder · deterministic stub, no model · 0.0s · commit `7c0d86a`

**Verdict: APPROVE** by gate: lint, tests, evals, scope, suppression - the gate is green: lint=pass, test=pass, evals=pass

## What the worker produced

```text
[stub] role=builder task=t-6b8aad95 action=The exact steps to run and measure on a laptop or the Pi, in order.
[stub] wrote docs/ON-DEVICE.md (1474 bytes)
```

## What the gate measured

`lint=pass, test=pass, evals=pass`

## What the worker was asked

Full prompt: `logs/run-20261212-050415/t-6b8aad95.prompt.md` (committed with the run).

```text
id: t-6b8aad95
title: Write the on-device runbook
action: The exact steps to run and measure on a laptop or the Pi, in order.
files you may touch (nothing else): docs/ON-DEVICE.md
payload: {'write': {'docs/ON-DEVICE.md': '# On the device\n\nThe order matters: get the loop working, then measure, then make it pretty.\n\n## 1. Bring it up\n\n```bash\npip install -e ".[dev,server,stt]"\nmake check\nmake redwater                       # http://127.0.0.1:8765\ncurl -s localhost:8765/health       # stt_ready must be true\n```\n\nIf `stt_ready` is false, the microphone will not be understood and the page will say why.\n\n## 2. Prove the microphone reaches the server\n\n```bash\n./scripts/check_audio_path.sh       # note the frame count\n# press Start listening in the page, then run it again: the count must go up\n```\n\n## 3. Measure, in this order\n\nMode **before** first (echo cancellation off), then switch and repeat.\n\n| Measure | What to do | Where it lands |\n| --- | --- | --- |\n| Stop time | call it, let it talk, cut in. Twenty times. | one `stop_ms` row per cut-in |\n| Response time | ask a question and let it answer, ten times | one `response_ms` row per turn |\n| Words heard | press *Heard test (5 sentences)* and read each sentence aloud while it talks | one words row per sentence |\n| Reconnects | press *Reconnect test (10 drops)* | ten reconnect rows |\n\n## 4. Report\n\n```bash\npython scripts/measure_report.py     # the three rows, ready to paste into evidence.md\n```\n\n## On the Pi\n\nThe Pi is a remote desktop, so the audio devices are the Pi\'s. Check it has a microphone\nbefore promising a voice demo on it. If it does not, run the browser on the laptop and say\nwhich machine produced which number.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
