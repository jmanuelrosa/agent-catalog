"""`tree-fingerprint.sh` names the exact tree the acceptance criteria were checked against.

It must move with any shipped change and stay put across a commit, because evidence is
recorded on an uncommitted tree and read again after the user commits it.
"""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "tree-fingerprint.sh"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    config = tmp_path / "gitconfig"
    config.write_text("[user]\n\tname = Test\n\temail = test@example.invalid\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "--quiet")
    (root / ".gitignore").write_text("build/\n")
    (root / "app.py").write_text("print('one')\n")
    git(root, "add", "-A")
    git(root, "commit", "--quiet", "-m", "init")
    return root


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def fingerprint(root):
    return subprocess.run(
        [str(SCRIPT), str(root)], check=True, capture_output=True, text=True, env=os.environ
    ).stdout.strip()


def test_is_stable_when_nothing_changes(repo):
    assert fingerprint(repo) == fingerprint(repo)


def test_survives_committing_the_same_content(repo):
    (repo / "app.py").write_text("print('two')\n")
    before = fingerprint(repo)
    git(repo, "commit", "--quiet", "-am", "change")
    assert fingerprint(repo) == before


def test_moves_when_a_tracked_file_changes(repo):
    before = fingerprint(repo)
    (repo / "app.py").write_text("print('two')\n")
    assert fingerprint(repo) != before


def test_moves_when_an_untracked_file_appears(repo):
    before = fingerprint(repo)
    (repo / "new.py").write_text("x = 1\n")
    assert fingerprint(repo) != before


def test_ignores_ignored_files(repo):
    before = fingerprint(repo)
    (repo / "build").mkdir()
    (repo / "build" / "out.js").write_text("generated\n")
    assert fingerprint(repo) == before


def test_moves_when_a_tracked_file_is_deleted(repo):
    before = fingerprint(repo)
    (repo / "app.py").unlink()
    assert fingerprint(repo) != before


def test_moves_when_a_file_is_renamed(repo):
    before = fingerprint(repo)
    (repo / "app.py").rename(repo / "main.py")
    assert fingerprint(repo) != before
