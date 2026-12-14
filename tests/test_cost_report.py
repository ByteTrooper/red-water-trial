"""The cost report may price tokens; it may not invent them.

The rule the brief punishes hardest is a made-up number. So the tokens come from the
provider's own usage block, a row without one is not counted, and the price is an input
that is printed back with the answer.
"""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cost_report", REPO / "scripts" / "cost_report.py")
cost_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost_report)


def rows(tmp_path):
    path = tmp_path / "metrics.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in [
        {"scenario": "tokens", "tokens_in": 1200, "tokens_out": 80},
        {"scenario": "tokens", "tokens_in": 800, "tokens_out": 120},
        {"scenario": "live", "response_ms": 350.0},
        {"scenario": "tokens", "note": "engine=rules provider="},
        "not json at all",
    ]) + "\n")
    return path


def test_only_rows_with_a_provider_count_are_counted(tmp_path):
    summary = cost_report.summarise(cost_report.load(rows(tmp_path)))
    assert summary["turns"] == 2
    assert summary["tokens_in"] == 2000 and summary["tokens_out"] == 200
    assert summary["rows_seen"] == 4, "the unparsable line is skipped, not counted"


def test_the_cost_is_the_rate_times_the_tokens(tmp_path):
    summary = cost_report.summarise(cost_report.load(rows(tmp_path)))
    assert cost_report.cost(1_000_000, 0, 59.0, 79.0) == 59.0
    assert cost_report.cost(0, 1_000_000, 59.0, 79.0) == 79.0
    assert cost_report.cost(summary["tokens_in"], summary["tokens_out"], 59.0, 79.0) == 0.1338


def test_a_meeting_figure_states_the_assumption_it_used(tmp_path):
    summary = cost_report.summarise(cost_report.load(rows(tmp_path)))
    out = cost_report.report(summary, 59.0, 79.0, turns_per_meeting=40)
    assert out["turns_per_meeting"] == 40
    assert out["cost_per_meeting"] == round(out["cost_per_turn"] * 40, 4)
    assert out["in_rate_per_million"] == 59.0 and out["out_rate_per_million"] == 79.0


def test_no_token_rows_means_no_number(tmp_path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text(json.dumps({"scenario": "live", "response_ms": 350.0}) + "\n")
    assert cost_report.summarise(cost_report.load(empty))["turns"] == 0
    assert cost_report.main(["--log", str(empty), "--in-rate", "59", "--out-rate", "79"]) == 1
