"""The git plumbing under one task: a worktree, what changed in it, one commit.

Everything the harness knows about a worker's output comes through these four
functions, so a mistake here is not a crash: it is work silently missing from the
diff, a task that looks finished when it changed nothing, or a commit that cannot be
made because the machine has no git identity. Each case below is one of those.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from team import worktree


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "T")):
        subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
    (repo / "docs").mkdir()
    (repo / "docs" / "keep.md").write_text("# keep\n")
    (repo / "old-name.md").write_text("move me\n")
    subprocess.run(["git", "add", "-A"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=str(repo), check=True,
                   capture_output=True)
    return repo


def test_a_new_directory_is_listed_as_the_file_inside_it(tmp_path):
    """Without `-uall` git collapses the folder to `docs/new/` and the task looks scoped wrong."""
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-one")
    (wt / "docs" / "new").mkdir()
    (wt / "docs" / "new" / "a.md").write_text("# a\n")
    assert worktree.changed_files(wt) == ["docs/new/a.md"]


def test_a_rename_is_reported_as_where_the_file_ended_up(tmp_path):
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-two")
    subprocess.run(["git", "mv", "old-name.md", "new-name.md"], cwd=str(wt), check=True,
                   capture_output=True)
    assert worktree.changed_files(wt) == ["new-name.md"]


def test_a_path_with_a_space_comes_back_unquoted(tmp_path):
    """git quotes such paths in porcelain output; a scope check against `"docs/a b.md"` never matches."""
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-three")
    (wt / "docs" / "a b.md").write_text("# spaced\n")
    assert worktree.changed_files(wt) == ["docs/a b.md"]


def test_a_worker_that_changed_nothing_makes_no_commit(tmp_path):
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-four")
    assert worktree.changed_files(wt) == []
    assert worktree.commit_all(wt, "nothing to do") == ""
    head = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=str(wt),
                          capture_output=True, text=True).stdout.strip()
    assert head == "1", "an empty task must not add a commit"


def test_a_machine_with_no_git_identity_can_still_commit(tmp_path, monkeypatch):
    """The harness runs on machines that were never set up for a person to commit on."""
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-five")
    (wt / "docs" / "keep.md").write_text("# keep, edited\n")
    home = tmp_path / "empty-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / "no-such-gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    short = worktree.commit_all(wt, "edit the doc")
    assert short, "the commit has to happen without a global identity"
    author = subprocess.run(["git", "log", "-1", "--format=%an <%ae>"], cwd=str(wt),
                            capture_output=True, text=True).stdout.strip()
    assert author == "Red Water <harness@redwater.invalid>", author


def test_create_reuses_the_worktree_and_attaches_an_existing_branch(tmp_path):
    repo = _repo(tmp_path)
    first = worktree.create(repo, "t-six")
    (first / "docs" / "keep.md").write_text("# edited in the first worktree\n")
    worktree.remove(repo, "t-six")            # the branch survives, the directory does not
    assert not first.exists()
    again = worktree.create(repo, "t-six")
    assert again.exists()
    assert (again / "docs" / "keep.md").read_text() == "# keep\n", (
        "the second attempt starts from the commit, not from the abandoned files")
    branch = subprocess.run(["git", "branch", "--list", "agent/t-six"], cwd=str(repo),
                            capture_output=True, text=True).stdout
    assert "agent/t-six" in branch


def test_remove_can_take_the_branch_with_it(tmp_path):
    repo = _repo(tmp_path)
    worktree.create(repo, "t-seven")
    worktree.remove(repo, "t-seven", delete_branch=True)
    branches = subprocess.run(["git", "branch", "--list", "agent/t-seven"], cwd=str(repo),
                              capture_output=True, text=True).stdout
    assert branches.strip() == ""
    listed = subprocess.run(["git", "worktree", "list"], cwd=str(repo), capture_output=True,
                            text=True).stdout
    assert "t-seven" not in listed, "a removed worktree must not stay registered"


def test_diffstat_against_a_base_that_does_not_exist_is_empty_not_an_exception(tmp_path):
    repo = _repo(tmp_path)
    wt = worktree.create(repo, "t-eight")
    (wt / "docs" / "keep.md").write_text("# edited\n")
    assert worktree.diffstat(wt, base="no-such-base") == ""
    assert worktree.diffstat(wt, base="main") == "", "uncommitted work is not on the branch yet"
    worktree.commit_all(wt, "edit the doc")
    assert "keep.md" in worktree.diffstat(wt, base="main")
