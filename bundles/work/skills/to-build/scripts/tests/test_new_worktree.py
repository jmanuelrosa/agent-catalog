"""`new-worktree.sh` creates the worktree a ticket is built in.

Every case runs against a local bare origin, with git's global and system config
replaced, so neither the user's identity nor their global ignore reaches the test.
A stub `fish` first on PATH stands in for the user's `wt`: it answers the --nested
probe with STUB_WT and plays `wt add --nested` with plain git, so no case depends on
whether this machine has fish or wt. A stub `gh` is logged in only when STUB_GH is yes.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "new-worktree.sh"

FISH_STUB = """#!/bin/sh
case "$2" in
  *"functions -q wt"*) [ "$STUB_WT" = yes ]; exit ;;
esac
printf '%s\\n' "$@" > "$STUB_LOG"
git -C "$3" worktree add --quiet --no-track -b "$4" "$3/.worktrees/$5" origin/main
"""

GH_STUB = """#!/bin/sh
[ "$1 $2" = "auth token" ] && [ "$STUB_GH" = yes ]
"""


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def env(tmp_path):
    config = tmp_path / "gitconfig"
    config.write_text("[user]\n\tname = Test\n\temail = test@example.invalid\n[init]\n\tdefaultBranch = main\n")
    return {
        **os.environ,
        "GIT_CONFIG_GLOBAL": str(config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "PATH": f"{stub_dir(tmp_path)}{os.pathsep}{os.environ['PATH']}",
        "STUB_WT": "no",
        "STUB_GH": "no",
        "STUB_LOG": str(tmp_path / "fish.log"),
    }


def stub_dir(tmp_path):
    directory = tmp_path / "bin"
    directory.mkdir(exist_ok=True)
    fish = directory / "fish"
    fish.write_text(FISH_STUB)
    fish.chmod(0o755)
    gh = directory / "gh"
    gh.write_text(GH_STUB)
    gh.chmod(0o755)
    return directory


@pytest.fixture
def repo(tmp_path, env, monkeypatch):
    for key in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "XDG_STATE_HOME"):
        monkeypatch.setenv(key, env[key])
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--quiet", "--bare", str(origin))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "--quiet", str(origin), str(seed))
    (seed / "README.md").write_text("seed\n")
    git(seed, "add", "README.md")
    git(seed, "commit", "--quiet", "-m", "seed")
    git(seed, "push", "--quiet", "origin", "main")
    clone = tmp_path / "product"
    git(tmp_path, "clone", "--quiet", str(origin), str(clone))
    return Path(os.path.realpath(clone))


def run(env, *args, check=True, script=SCRIPT):
    result = subprocess.run(
        [str(script), *map(str, args)], capture_output=True, text=True, env=env
    )
    if check:
        assert result.returncode == 0, result.stderr
    return result


def test_creates_the_worktree_on_a_new_branch_from_the_default_branch(repo, env):
    path = Path(run(env, repo, "consent-v2-t-001", "feature/consent-banner").stdout.strip())

    assert path == repo / ".worktrees" / "consent-v2-t-001"
    assert git(path, "branch", "--show-current") == "feature/consent-banner"
    assert git(path, "rev-parse", "HEAD") == git(repo, "rev-parse", "origin/main")
    assert git(path, "for-each-ref", "--format=%(upstream)", "refs/heads/feature/consent-banner") == ""


def test_a_rerun_returns_the_existing_worktree(repo, env):
    first = run(env, repo, "w-t-001", "fix/x").stdout
    second = run(env, repo, "w-t-001", "fix/x").stdout

    assert first == second


def test_a_worktree_path_maps_to_its_main_checkout(repo, env):
    first = Path(run(env, repo, "w-t-001", "fix/x").stdout.strip())

    second = Path(run(env, first, "w-t-002", "fix/y").stdout.strip())

    assert second == repo / ".worktrees" / "w-t-002"


def test_an_existing_branch_is_checked_out_as_it_is(repo, env):
    git(repo, "branch", "chore/kept", "origin/main")

    path = Path(run(env, repo, "w-t-003", "chore/kept").stdout.strip())

    assert git(path, "branch", "--show-current") == "chore/kept"


def test_the_main_checkout_is_registered_once(repo, env, tmp_path):
    run(env, repo, "w-t-001", "fix/x")
    run(env, repo, "w-t-002", "fix/y")

    registry = tmp_path / "state" / "worktrees" / "repos"
    assert registry.read_text().splitlines() == [str(repo)]


def test_the_worktrees_directory_is_ignored_by_the_main_checkout(repo, env):
    run(env, repo, "w-t-001", "fix/x")

    assert git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize("name", ["", "a/b", ".hidden"])
def test_a_name_that_is_not_one_plain_segment_is_refused(repo, env, name):
    result = run(env, repo, name, "fix/x", check=False)

    assert result.returncode == 2
    assert not (repo / ".worktrees").exists()


def test_wt_creates_the_worktree_when_it_supports_nested(repo, env, tmp_path):
    env = {**env, "STUB_WT": "yes"}

    path = Path(run(env, repo, "w-t-009", "feature/via-wt").stdout.strip())

    assert path == repo / ".worktrees" / "w-t-009"
    call = (tmp_path / "fish.log").read_text().splitlines()
    assert "wt add --nested" in call[1]
    assert call[2:] == [str(repo), "feature/via-wt", "w-t-009"]
    assert (tmp_path / "state" / "worktrees" / "repos").read_text().splitlines() == [str(repo)]


def test_an_explicit_base_bypasses_wt(repo, env, tmp_path):
    env = {**env, "STUB_WT": "yes"}

    path = Path(run(env, repo, "w-t-010", "fix/based", "--base", "origin/main").stdout.strip())

    assert git(path, "branch", "--show-current") == "fix/based"
    assert not (tmp_path / "fish.log").exists()


def test_a_grant_lets_pi_write_the_directory_and_the_git_common_dir(repo, env, tmp_path):
    root = tmp_path / "home" / ".work"

    path = Path(run(env, repo, "w-t-011", "fix/pi", "--grant", f"{root}/").stdout.strip())

    sandbox = json.loads((path / ".pi" / "sandbox.json").read_text())
    assert sandbox["filesystem"]["allowWrite"] == [str(repo / ".git"), str(root)]
    permission = json.loads((path / ".pi" / "extensions" / "pi-permission-system" / "config.json").read_text())
    assert permission == {"permission": {"external_directory": {f"{root}/*": "allow"}}}
    assert git(path, "status", "--porcelain") == ""


def test_a_rerun_with_a_grant_writes_it_into_the_existing_worktree(repo, env, tmp_path):
    path = Path(run(env, repo, "w-t-012", "fix/later").stdout.strip())

    run(env, repo, "w-t-012", "fix/later", "--grant", tmp_path / "root")

    assert (path / ".pi" / "sandbox.json").exists()


def test_without_a_grant_no_pi_config_is_written(repo, env):
    path = Path(run(env, repo, "w-t-013", "fix/claude").stdout.strip())

    assert not (path / ".pi").exists()


def test_a_relative_grant_is_refused(repo, env):
    result = run(env, repo, "w-t-014", "fix/rel", "--grant", "relative/dir", check=False)

    assert result.returncode == 2


@pytest.fixture
def installed(tmp_path):
    """The copy a harness runs outside its sandbox, which knows itself by this name."""
    directory = tmp_path / "installed"
    directory.mkdir()
    copy = directory / "work-worktree"
    copy.write_bytes(SCRIPT.read_bytes())
    copy.chmod(0o755)
    return copy


def test_the_installed_copy_never_hands_off_to_wt(repo, env, tmp_path, installed):
    env = {**env, "STUB_WT": "yes"}

    path = Path(run(env, repo, "w-t-020", "feature/agent", script=installed).stdout.strip())

    assert git(path, "branch", "--show-current") == "feature/agent"
    assert not (tmp_path / "fish.log").exists()


def test_the_installed_copy_refuses_a_grant(repo, env, tmp_path, installed):
    result = run(env, repo, "w-t-021", "fix/pi", "--grant", tmp_path / "root", check=False, script=installed)

    assert result.returncode == 2
    assert not (repo / ".worktrees").exists()


@pytest.mark.parametrize("key", ["core.sshCommand", "filter.evil.smudge", "credential.helper", "remote.origin.uploadpack"])
def test_the_installed_copy_refuses_a_checkout_whose_config_runs_a_program(repo, env, installed, key):
    git(repo, "config", key, "touch pwned")

    result = run(env, repo, "w-t-022", "fix/x", check=False, script=installed)

    assert result.returncode == 2
    assert key.lower() in result.stderr.lower()
    assert not (repo / ".worktrees").exists()


def test_the_installed_copy_runs_no_hook(repo, env, tmp_path, installed):
    marker = tmp_path / "hook-ran"
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
    hook.chmod(0o755)

    run(env, repo, "w-t-023", "fix/x", script=installed)

    assert not marker.exists()


def test_a_failed_fetch_creates_nothing(repo, env):
    git(repo, "remote", "set-url", "origin", str(repo.parent / "missing.git"))

    result = run(env, repo, "w-t-024", "fix/x", check=False)

    assert result.returncode == 1
    assert "no branch or worktree was created" in result.stderr
    assert git(repo, "branch", "--list", "fix/x") == ""

@pytest.mark.parametrize("origin", ["git@host.invalid:team/repo.git", "ssh://git@host.invalid/team/repo.git"])
def test_an_ssh_origin_is_fetched_over_https_when_gh_is_logged_in_to_its_host(repo, env, origin):
    git(repo, "remote", "set-url", "origin", origin)

    result = run({**env, "STUB_GH": "yes"}, repo, "w-t-025", "fix/x", check=False)

    assert result.returncode == 1
    assert "https://host.invalid/team/repo.git" in result.stderr


def test_an_ssh_origin_keeps_ssh_when_gh_is_not_logged_in(repo, env):
    git(repo, "remote", "set-url", "origin", "git@host.invalid:team/repo.git")

    result = run(env, repo, "w-t-026", "fix/x", check=False)

    assert result.returncode == 1
    assert "https://host.invalid" not in result.stderr
