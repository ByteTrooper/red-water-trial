"""Compare repeated rules questions with and without a reusable meeting summary."""
import statistics
import tempfile
import time
from pathlib import Path

from redwater.config import Config
from redwater.session import Session


def measure(session, reuse):
    times = []
    for _ in range(100):
        if not reuse:
            session._summary_key = None
        start = time.perf_counter()
        events = session.on_transcript("Red Water, who owns the budget?")
        times.append(1000 * (time.perf_counter() - start))
        assert "Ben" in next(e["text"] for e in events if e["type"] == "speak")
        session.on_speech_done()
    return statistics.median(times), sorted(times)[94]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        session = Session(Config(log_path=str(Path(tmp) / "metrics.jsonl")))
        for i in range(200):
            session.brain.observe("user", f"We decided on option {i}. Ben owns the budget for team {i}.")
        for reuse in (False, True):
            median, p95 = measure(session, reuse)
            print(f"reuse={reuse} n=100 median={median:.3f}ms p95={p95:.3f}ms")


if __name__ == "__main__":
    main()
