"""The paste-ready table may not turn a missing measurement into a zero.

A zero in that table would be a lie a reviewer could check, and it is the kind of lie the
brief punishes hardest. A measure with no rows has to say so, and the median has to come
from the rows that were actually recorded.
"""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("measure_report", REPO / "scripts" / "measure_report.py")
measure_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure_report)


def log(tmp_path, rows):
    path = tmp_path / "metrics.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return path


def test_a_measure_with_no_rows_says_so_and_is_not_zero():
    assert measure_report.cell(None) == "**not measured yet**"
    assert measure_report.cell(0.0) == "0.0"


def test_the_median_comes_from_the_rows_recorded(tmp_path):
    rows = measure_report.load(log(tmp_path, [
        {"source": "device", "mode": "after", "response_ms": 300.0},
        {"source": "device", "mode": "after", "response_ms": 400.0},
        {"source": "device", "mode": "after", "response_ms": 500.0},
        {"source": "device", "mode": "before", "response_ms": 900.0},
        {"source": "device", "mode": "after", "stop_ms": 67.0},
    ]))
    assert measure_report.collect(rows, "after", "median", "response_ms") == 400.0
    assert measure_report.collect(rows, "before", "median", "response_ms") == 900.0
    assert measure_report.collect(rows, "after", "median", "stop_ms") == 67.0


def test_rates_are_reported_as_a_fraction_of_what_was_tried(tmp_path):
    rows = measure_report.load(log(tmp_path, [
        {"source": "device", "mode": "after", "interruptions_handled": 18,
         "interruptions_tried": 20},
        {"source": "device", "mode": "after", "interruptions_handled": 2,
         "interruptions_tried": 2},
    ]))
    assert measure_report.collect(rows, "after", "interruptions", None) == (20, 22)
    assert measure_report.cell((20, 22)) == "90.9% (20/22)"


def test_words_are_a_percentage_of_the_reference(tmp_path):
    rows = measure_report.load(log(tmp_path, [
        {"source": "device", "mode": "after", "words_heard_correct": 7, "words_reference": 8},
        {"source": "device", "mode": "after", "words_heard_correct": 8, "words_reference": 8},
    ]))
    assert measure_report.collect(rows, "after", "words", None) == 93.8
