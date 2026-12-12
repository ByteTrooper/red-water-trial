"""Aggregation: what evidence.md quotes must come from the rows on disk."""
from redwater.metrics import Metrics, Row


def test_p90_uses_nearest_rank_with_a_small_sample(tmp_path):
    m = Metrics(tmp_path / "m.jsonl")
    for v in (20, 10, 130):
        m.write(Row(scenario="short", mode="after", response_ms=v))
    assert m.summary()["short|after"]["response"]["p90"] == 130


def test_summary_aggregates_by_scenario_and_mode(tmp_path):
    m = Metrics(tmp_path / "m.jsonl")
    for i in range(3):
        m.write(Row(scenario="stop", mode="before", stop_ms=200 + i * 10))
        m.write(Row(scenario="stop", mode="after", stop_ms=80 + i * 5))
    s = m.summary()
    assert s["stop|before"]["stop"]["n"] == 3
    assert s["stop|before"]["stop"]["median"] == 210.0
    assert s["stop|after"]["stop"]["median"] == 85.0


def test_percentages_and_counts(tmp_path):
    m = Metrics(tmp_path / "m.jsonl")
    m.write(Row(scenario="int", mode="after", interruptions_handled=18, interruptions_tried=20))
    s = m.summary()["int|after"]
    assert s["interruptions_pct"] == 90.0 and s["interruptions_n"] == "18/20"


def test_words_heard_percentage(tmp_path):
    m = Metrics(tmp_path / "m.jsonl")
    m.write(Row(scenario="heard", mode="before", words_heard_correct=61, words_reference=100))
    m.write(Row(scenario="heard", mode="after", words_heard_correct=93, words_reference=100))
    s = m.summary()
    assert s["heard|before"]["words_pct"] == 61.0
    assert s["heard|after"]["words_pct"] == 93.0


def test_rows_without_a_metric_do_not_create_fake_zeros(tmp_path):
    m = Metrics(tmp_path / "m.jsonl")
    m.write(Row(scenario="x", mode="after"))
    s = m.summary()["x|after"]
    assert s["stop"] is None and s["response"] is None


def test_sqlite_sink_matches_jsonl_summary(tmp_path):
    from redwater.metricsdb import evidence
    m = Metrics(tmp_path / "m.jsonl", db=tmp_path / "m.db")
    for v in (100, 200, 300, 400):
        m.write(Row(scenario="r", mode="before", response_ms=v))
    m.sink.flush()
    e = evidence(tmp_path / "m.db")["r|before"]
    assert e == {"n": 4, "median": 250.0, "p95": 400.0}
    assert m.summary()["r|before"]["response"]["median"] == e["median"]
