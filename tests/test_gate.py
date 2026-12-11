"""The self-check has to fail. A gate that cannot fail is decoration."""
import subprocess
import sys
from pathlib import Path

from team import selfcheck

REPO = Path(__file__).resolve().parent.parent


def _ok_cmd():
    return [sys.executable, "-c", "print('fine')"]


def _fail_cmd():
    return [sys.executable, "-c", "raise SystemExit(3)"]


def test_a_passing_check_passes(tmp_path):
    result = selfcheck.run(tmp_path, checks=(("smoke", _ok_cmd()),))
    assert result["ok"] is True


def test_a_failing_check_fails_and_stops_the_run(tmp_path):
    result = selfcheck.run(tmp_path, checks=(("first", _fail_cmd()), ("second", _ok_cmd())))
    assert result["ok"] is False
    assert [r["check"] for r in result["results"]] == ["first"], "it must stop at the failure"


def test_a_missing_tool_is_a_failure_not_a_crash(tmp_path):
    result = selfcheck.run(tmp_path, checks=(("nope", ["definitely-not-a-real-binary"]),))
    assert result["ok"] is False
    assert "definitely-not-a-real-binary" in " ".join(result["results"][0]["tail"])


def test_the_real_gate_is_lint_tests_and_evals():
    names = [name for name, _ in selfcheck.CHECKS]
    assert names == ["lint", "test", "evals"]


def test_the_report_is_written_where_evidence_lives(tmp_path):
    result = selfcheck.run(tmp_path, checks=(("smoke", _ok_cmd()),))
    path = selfcheck.write_report(tmp_path, result)
    assert path.exists() and "logs/checks" in str(path).replace("\\", "/")


def test_make_check_is_the_gate_and_leaves_a_record():
    """The pitch says the number cannot rot because the check writes it down, so the
    documented command must be the one that writes it."""
    makefile = (REPO / "Makefile").read_text()
    assert "team.cli check" in makefile, "make check must run the gate that writes a report"
    assert subprocess.run(["make", "-n", "check"], cwd=str(REPO), capture_output=True
                          ).returncode == 0
