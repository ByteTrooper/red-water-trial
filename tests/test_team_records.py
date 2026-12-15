"""The receipts: a record per executed task, a verdict on it, and an index of them.

The brief for this repository is an agent team, and a team that leaves nothing behind
is a claim rather than a record. These tests hold the three parts that make the claim
checkable, and they hold the failure too: a task the harness executed with no
committed record has to fail the check rather than go quietly missing.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from team import records

REPO = Path(__file__).resolve().parents[1]
OK = (("smoke", [sys.executable, "-c", "print('ok')"]),)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True,
                          text=True).stdout.strip()


def commit_all(repo: Path, message: str = "commit") -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def throwaway_repo(tmp_path: Path, tasks: list[dict]) -> Path:
    """A real git repo the runner can work in, with the roles and context it reads."""
    repo = tmp_path / "repo"
    (repo / "team" / "roles").mkdir(parents=True)
    (repo / "context").mkdir()
    (repo / "context" / "RULES.md").write_text("# rules\nno secrets\n")
    for role in ("planner", "builder", "tester", "reviewer"):
        (repo / "team" / "roles" / f"{role}.md").write_text(f"# {role}\n")
    (repo / "team" / "backlog.json").write_text(json.dumps({"tasks": tasks}))
    (repo / "team" / "board.json").write_text('{"tasks": [], "version": 1}')
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T"),
                 ("add", "-A"), ("commit", "-q", "-m", "seed")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    return repo


def run_them(repo: Path) -> list[dict]:
    """Seed the board from the backlog and work it, with a gate the repo can pass."""
    from team.board import Board
    from team.runner import Runner

    board = Board(repo / "team" / "board.json")
    for item in json.loads((repo / "team" / "backlog.json").read_text())["tasks"]:
        board.add(item["title"], item["role"], item["files"], item.get("action", "noop"),
                  item.get("payload"))
    return Runner(repo, adapter="stub", parallel=2, checks=OK).drain()


def test_every_executed_task_in_this_repo_has_a_committed_record():
    """The receipts this repository ships have to match the runs it committed."""
    problems = records.verify(REPO)
    assert problems == [], "\n".join(problems)


def test_a_finished_task_with_no_record_fails_the_check(tmp_path):
    """The gate has to notice a run that left no receipt, or the index means nothing."""
    repo = throwaway_repo(tmp_path, [])
    run = repo / "logs" / "run-20260101-000000"
    run.mkdir(parents=True)
    (run / "events.jsonl").write_text(json.dumps({
        "event": "finish", "id": "t-abc", "status": "review", "commit": "1234567",
        "duration_s": 1.0, "check": "lint=pass, test=pass, evals=pass", "out_of_scope": [],
    }) + "\n")
    commit_all(repo, "a run with no receipts")

    problems = records.verify(repo)
    assert any("t-abc" in p and "no record" in p for p in problems), problems


def test_a_record_without_a_verdict_is_not_a_record(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    path = records.path_for(repo, "run-20260101-000000", "t-abc")
    path.parent.mkdir(parents=True)
    path.write_text('<!-- record\n{"run": "run-20260101-000000", "task": "t-abc", '
                    '"transcript": "present"}\n-->\n\n# t-abc\n')
    records.index(repo)
    commit_all(repo, "a record with no verdict")

    problems = records.verify(repo)
    assert any("no reviewer verdict" in p for p in problems), problems


def test_a_task_with_no_output_says_so_instead_of_looking_clean(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    path = records.write_task(
        repo, run_id="run-20260101-000000", adapter="cli", worker="external CLI (cli adapter)",
        task_id="t-quiet", title="a worker that said nothing", role="builder", status="blocked",
        duration_s=3.0, files_changed=[], out_of_scope=[], silenced_tests=[],
        selfcheck="lint=pass", check_results=[], commit="", worker_log="")
    facts = records.parse(path)
    assert facts["transcript"] == "missing"
    assert "produced no output" in facts["transcript_note"]
    assert "No transcript." in path.read_text()
    records.index(repo)
    commit_all(repo, "a record that admits the gap")
    assert records.verify(repo) == []
    assert "missing" in (repo / "team" / "runs" / "INDEX.md").read_text()


def test_a_real_run_leaves_a_record_a_verdict_and_a_commit(tmp_path):
    """Run the harness for real: the receipt has to come out of the run, not a fixture."""
    repo = throwaway_repo(tmp_path, [
        {"title": "write a note", "role": "builder", "files": ["docs/note.md"],
         "payload": {"write": {"docs/note.md": "# note\n"}}},
        {"title": "silence a failing test", "role": "builder",
         "files": ["tests/test_quiet.py"],
         "payload": {"write": {"tests/test_quiet.py":
                               "import pytest\n\n\n@pytest.mark.xfail(reason='not today')\n"
                               "def test_broken():\n    assert 1 == 2\n"}}},
    ])
    results = {r["status"] for r in run_them(repo)}
    assert results == {"review", "blocked"}, results

    made = sorted((repo / "team" / "runs").glob("run-*/*.md"))
    assert len(made) == 2, made
    verdicts = {}
    for path in made:
        facts = records.parse(path)
        verdicts[facts["title"]] = facts["verdict"]["verdict"]
        assert facts["transcript"] == "present", path
        assert facts["worker"] == "deterministic stub, no model"
    assert verdicts == {"write a note": "APPROVE", "silence a failing test": "CHANGES"}

    silenced = next(p for p in made if "silence" in records.parse(p)["title"])
    assert "silenced a failing test" in records.parse(silenced)["verdict"]["reason"]

    # the receipt is committed, and it travels with the run's own prompt
    tracked = git(repo, "ls-files", "team/runs").splitlines()
    assert len(tracked) == 3, tracked          # two records and the index
    assert any(t.endswith("INDEX.md") for t in tracked)
    assert records.verify(repo) == []


def test_the_index_is_built_from_the_records_not_typed(tmp_path):
    repo = throwaway_repo(tmp_path, [
        {"title": "write a note", "role": "builder", "files": ["docs/note.md"],
         "payload": {"write": {"docs/note.md": "# note\n"}}},
    ])
    run_them(repo)
    index = repo / "team" / "runs" / "INDEX.md"
    assert "write a note" in index.read_text()

    for path in (repo / "team" / "runs").glob("run-*/*.md"):
        path.unlink()
    records.index(repo)
    assert "write a note" not in index.read_text()
    assert "0 task record(s)" in index.read_text()


# ---- backfilling a run that already happened -----------------------------
def a_run(repo: Path, *, run_id: str = "run-20260101-000000", task_id: str = "t-abc",
          owner: str = "stub-101", body: str = "[stub] wrote docs/a.md (12 bytes)",
          status: str = "review", commit: str = "1234567", run_json: dict | None = None,
          with_log: bool = True, with_prompt: bool = True) -> Path:
    """A run directory in the shape the runner leaves, for the backfill to read."""
    run = repo / "logs" / run_id
    run.mkdir(parents=True, exist_ok=True)
    (run / "events.jsonl").write_text("\n".join([
        json.dumps({"event": "claim", "id": task_id, "owner": owner, "files": ["docs/a.md"]}),
        json.dumps({"event": "finish", "id": task_id, "status": status, "commit": commit,
                    "duration_s": 1.5, "check": "lint=pass, test=pass, evals=pass",
                    "out_of_scope": []}),
    ]) + "\n")
    if run_json is not None:
        (run / "run.json").write_text(json.dumps(run_json))
    if with_log:
        (run / f"{task_id}.log").write_text("\n".join([
            f"task: {task_id} write a note",
            f"role: builder owner: {owner} duration: 1.5s",
            "files changed: ['docs/a.md']",
            "out of scope: []",
            "silenced tests: []",
            "selfcheck: lint=pass, test=pass, evals=pass",
            f"commit: {commit}",
            "",
            "--- worker log ---",
            body,
            "",
            "--- selfcheck detail ---",
            '[{"check": "lint", "passed": true}]',
        ]))
    if with_prompt:
        (run / f"{task_id}.prompt.md").write_text(
            "# builder\n\n===== your task =====\nid: t-abc\ntitle: write a note\n")
    return run


def test_backfill_names_the_worker_the_log_names(tmp_path):
    """The oldest runs have no run.json; the owner prefix is what says who worked."""
    repo = throwaway_repo(tmp_path, [])
    a_run(repo, owner="stub-101")
    a_run(repo, run_id="run-20260101-000100", owner="openai-576",
          body="[openai] model=openai/gpt-oss-120b role=builder\n[openai] wrote ['docs/a.md']")

    made = records.backfill(repo)
    assert len(made) == 2
    who = {records.parse(p)["worker"] for p in made}
    assert who == {"deterministic stub, no model", "HTTP model (openai adapter)"}
    first = records.parse(next(p for p in made if "000000" in str(p)))
    assert first["title"] == "write a note"
    assert first["files_changed"] == ["docs/a.md"]
    assert first["role"] == "builder"
    assert first["verdict"]["verdict"] == "APPROVE"
    assert "id: t-abc" in next(p for p in made if "000000" in str(p)).read_text()


def test_a_run_that_does_not_say_who_worked_is_not_given_a_model_name(tmp_path):
    """A receipt that guesses "model" where a stub worked is the one lie that matters."""
    repo = throwaway_repo(tmp_path, [])
    a_run(repo, owner="", body="did something, no marker")
    facts = records.parse(records.backfill(repo)[0])
    assert facts["adapter"] == "unknown" and facts["worker"] == "unknown"


def test_a_run_with_no_task_log_still_leaves_a_record_that_admits_it(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    a_run(repo, with_log=False, with_prompt=False)
    facts = records.parse(records.backfill(repo)[0])
    assert facts["transcript"] == "missing"
    assert facts["title"] == "(title not kept)"
    records.index(repo)
    commit_all(repo, "a record that admits the gap")
    assert records.verify(repo) == []
    assert "missing" in (repo / "team" / "runs" / "INDEX.md").read_text()


def test_the_verdict_returns_work_that_broke_a_rule():
    """Each reason the gate returns a task, checked on its own."""
    outside = records.verdict_for(status="blocked", files_changed=["docs/a.md"],
                                  out_of_scope=["context/RULES.md"], silenced_tests=[],
                                  selfcheck="lint=pass, test=pass, evals=pass")
    assert outside["verdict"] == "CHANGES" and "outside its scope" in outside["reason"]

    red = records.verdict_for(status="blocked", files_changed=["docs/a.md"], out_of_scope=[],
                              silenced_tests=[], selfcheck="lint=pass, test=FAIL, evals=pass")
    assert red["verdict"] == "CHANGES" and "not green" in red["reason"]

    idle = records.verdict_for(status="blocked", files_changed=[], out_of_scope=[],
                               silenced_tests=[], selfcheck="lint=pass, test=pass, evals=pass")
    assert idle["verdict"] == "CHANGES" and "changed no files" in idle["reason"]

    green = records.verdict_for(status="review", files_changed=["docs/a.md"], out_of_scope=[],
                                silenced_tests=[], selfcheck="lint=pass, test=pass, evals=pass")
    assert green["verdict"] == "APPROVE"


def test_a_record_with_a_broken_facts_block_is_not_a_record(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    path = records.path_for(repo, "run-20260101-000000", "t-abc")
    path.parent.mkdir(parents=True)
    path.write_text("<!-- record\n{not json\n-->\n\n# t-abc\n")
    assert records.parse(path) is None
    problems = records.verify(repo)
    assert any("not a record" in p for p in problems), problems


def test_an_index_that_was_edited_by_hand_fails_the_check(tmp_path):
    """The index is generated; a hand edit is a claim the records do not support."""
    repo = throwaway_repo(tmp_path, [])
    a_run(repo)
    records.backfill(repo)
    index = records.index(repo)
    commit_all(repo, "records and index")
    assert records.verify(repo) == []

    index.write_text(index.read_text().replace("write a note", "a task nobody ran"))
    problems = records.verify(repo)
    assert any("does not match the records" in p for p in problems), problems


def test_an_index_that_was_never_committed_fails_the_check(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    a_run(repo)
    records.backfill(repo)
    records.index(repo)
    git(repo, "add", "team/runs/run-20260101-000000")
    git(repo, "commit", "-q", "-m", "records only")
    problems = records.verify(repo)
    assert any("INDEX.md: not committed" in p for p in problems), problems


def test_a_run_that_recorded_its_worker_is_taken_at_its_word(tmp_path):
    repo = throwaway_repo(tmp_path, [])
    a_run(repo, run_json={"adapter": "cli", "worker": "external CLI (cli adapter)"})
    facts = records.parse(records.backfill(repo)[0])
    assert (facts["adapter"], facts["worker"]) == ("cli", "external CLI (cli adapter)")


def test_a_receipt_that_cannot_be_written_is_loud_not_silent(tmp_path, monkeypatch):
    """The work still counts; the missing receipt has to show up as a missing receipt."""
    repo = throwaway_repo(tmp_path, [
        {"title": "write a note", "role": "builder", "files": ["docs/note.md"],
         "payload": {"write": {"docs/note.md": "# note\n"}}},
    ])

    def broken(*args, **kwargs):
        raise OSError("no space left on device")

    monkeypatch.setattr(records, "write_task", broken)
    results = run_them(repo)
    assert [r["status"] for r in results] == ["review"], "the work itself still counted"

    run = next((repo / "logs").glob("run-*"))
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    failed = [e for e in events if e.get("event") == "record-failed"]
    assert failed and "no space left" in failed[0]["error"]
    problems = records.verify(repo)
    assert any("has no record" in p for p in problems), problems
