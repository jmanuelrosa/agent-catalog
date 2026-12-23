"""The /deliver skill's two scripts: `context.py` gathers, `apply.py` commits, pushes and opens.

The cases run against a throwaway repo whose `origin` has no server behind it,
with `git push`, `gh` and `glab` stubbed on a narrowed PATH so a real remote can
never be reached. Cases assert on the scripts' named exit codes, on the git
state left behind, and on what the stubs recorded, never on message wording.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    """Import a script by path, leaving no __pycache__ inside the shipped skill."""
    cached = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(f"deliver_{name}", SCRIPTS / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.dont_write_bytecode = cached


apply_deliver = _load("apply")
context_deliver = _load("context")

REAL_GIT = shutil.which("git")
URL = "https://example.test/o/r/pull/1"
EXISTING_URL = "https://example.test/o/r/pull/7"
EM_DASH = chr(0x2014)

GIT_STUB = '''#!{interpreter}
import json, os, sys

argv = sys.argv[1:]
if "fetch" in argv:
    with open(os.environ["DELIVER_STUB_LOG"], "a") as log:
        log.write(json.dumps(["git"] + argv) + "\\n")
    sys.exit(int(os.environ.get("DELIVER_STUB_FETCH_CODE", "0")))
if "push" in argv:
    with open(os.environ["DELIVER_STUB_LOG"], "a") as log:
        log.write(json.dumps(["git"] + argv) + "\\n")
    sys.exit(int(os.environ.get("DELIVER_STUB_PUSH_CODE", "0")))
if "ls-remote" in argv:
    sha = os.environ.get("DELIVER_STUB_REMOTE_HEAD")
    if not sha:
        sys.exit(2)
    print(sha + "\\t" + argv[-1])
    sys.exit(0)
os.execv(os.environ["DELIVER_REAL_GIT"], [os.environ["DELIVER_REAL_GIT"]] + argv)
'''

CLI_STUB = '''#!{interpreter}
import json, os, sys

with open(os.environ["DELIVER_STUB_LOG"], "a") as log:
    log.write(json.dumps([os.path.basename(sys.argv[0])] + sys.argv[1:]) + "\\n")
if "list" in sys.argv:
    sys.stdout.write(os.environ.get("DELIVER_STUB_LIST", "[]") + "\\n")
    sys.exit(0)
code = int(os.environ.get("DELIVER_STUB_CREATE_CODE", "0"))
if code:
    sys.stderr.write("refused\\n")
    sys.exit(code)
sys.stdout.write(os.environ["DELIVER_STUB_URL"] + "\\n")
'''


def git_out(cwd, *args):
    return subprocess.run([REAL_GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def write(project, path, text="content\n"):
    target_path = project / path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(text)


def commit(project, message):
    git_out(project, "add", "-A")
    git_out(project, "commit", "-q", "-m", message)


def subjects(project, count):
    return git_out(project, "log", f"-n{count}", "--pretty=%s").splitlines()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repo on `main` with a GitHub origin and no server behind it."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    project = tmp_path / "project"
    project.mkdir()
    git_out(project, "init", "-q", "-b", "main")
    for key, value in (
        ("user.email", "t@example.test"),
        ("user.name", "Tester"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", "/dev/null"),
    ):
        git_out(project, "config", key, value)
    write(project, "README.md", "# project\n")
    commit(project, "chore: init")
    git_out(project, "remote", "add", "origin", "git@github.com:owner/project.git")
    git_out(project, "update-ref", "refs/remotes/origin/main", "main")
    git_out(project, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    return project


@pytest.fixture
def stubs(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "git").write_text(GIT_STUB.format(interpreter=sys.executable))
    for name in ("gh", "glab"):
        (bindir / name).write_text(CLI_STUB.format(interpreter=sys.executable))
    for name in ("git", "gh", "glab"):
        (bindir / name).chmod(0o755)
    log = tmp_path / "calls.log"

    def run(*argv, cwd, extra_env=None):
        env = {
            **os.environ,
            "PATH": f"{bindir}:/usr/bin:/bin",
            "DELIVER_STUB_LOG": str(log),
            "DELIVER_REAL_GIT": REAL_GIT,
            "DELIVER_STUB_URL": URL,
            **(extra_env or {}),
        }
        return subprocess.run([sys.executable, *argv], cwd=str(cwd), env=env, capture_output=True, text=True)

    def calls():
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines() if line]

    run.calls = calls
    return run


def target(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("=="):
            if found:
                break
            continue
        key, sep, value = line.partition("=")
        if sep:
            found[key] = value
    return found


def gather(stubs, project, *argv):
    return stubs(str(SCRIPTS / "context.py"), *argv, cwd=project)


def plan_file(tmp_path, branch, commits, body="Adds the banner.\n", **pr):
    body_file = tmp_path / "body.md"
    body_file.write_text(body)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "branch": branch,
        "commits": commits,
        "pr": {"base": "main", "body_file": str(body_file), **pr},
    }))
    return plan


def execute(stubs, project, plan, *extra, env=None):
    return stubs(str(SCRIPTS / "apply.py"), str(plan), *extra, cwd=project, extra_env=env)


def created(stubs):
    return [call for call in stubs.calls() if call[:3] == ["gh", "pr", "create"]]


def pushes(stubs):
    return [call for call in stubs.calls() if call[0] == "git" and "push" in call]


def fetches(stubs):
    return [call for call in stubs.calls() if call[0] == "git" and "fetch" in call]


# context.py


def test_context_reports_unpushed_commits_and_a_dirty_tree(stubs, repo):
    git_out(repo, "switch", "-q", "-c", "fix/banner")
    write(repo, "src/banner.ts")
    commit(repo, "fix(banner): keep state")
    write(repo, "src/other.ts")

    found = target(gather(stubs, repo).stdout)

    assert found["BRANCH_CONVENTION"] == "ok"
    assert found["UNPUSHED_COMMITS"] == "1"
    assert found["PUSHED_COMMITS"] == "0"
    assert found["WORKTREE"] == "dirty"


def test_context_labels_symlinks_without_previewing_their_targets(stubs, repo, tmp_path):
    write(tmp_path, "external/SKILL.md", "linked target contents\n")
    (repo / "ask-work").symlink_to(tmp_path / "external", target_is_directory=True)
    (repo / "linked.md").symlink_to(tmp_path / "external/SKILL.md")

    report = gather(stubs, repo)

    assert report.returncode == 0, report.stderr
    for path in ("ask-work", "linked.md"):
        assert f"--- {path}\n[symlink;" in report.stdout
    assert "linked target contents" not in report.stdout


def test_context_splits_pushed_from_unpushed_commits(stubs, repo):
    git_out(repo, "switch", "-q", "-c", "fix/banner")
    write(repo, "a.ts")
    commit(repo, "fix: a")
    git_out(repo, "update-ref", "refs/remotes/origin/fix/banner", "HEAD")
    git_out(repo, "branch", "-q", "--set-upstream-to=origin/fix/banner")
    write(repo, "b.ts")
    commit(repo, "fix: b")

    found = target(gather(stubs, repo).stdout)

    assert (found["PUSHED_COMMITS"], found["UNPUSHED_COMMITS"]) == ("1", "1")


def test_context_flags_the_default_branch(stubs, repo):
    write(repo, "a.ts")
    assert target(gather(stubs, repo).stdout)["BRANCH_CONVENTION"] == "default"


def test_context_counts_local_commits_on_the_default_branch_as_unpushed(stubs, repo):
    write(repo, "a.ts")
    commit(repo, "fix: a")
    assert target(gather(stubs, repo).stdout)["UNPUSHED_COMMITS"] == "1"


def file_diff(name, lines):
    return f"diff --git a/{name} b/{name}\n" + "".join(f"+line {n}\n" for n in range(lines))


def shown_files(capped):
    return [line.split()[2] for line in capped.splitlines() if line.startswith("diff --git ")]


def test_a_long_file_diff_is_cut_at_the_line_cap():
    capped = context_deliver.cap_per_file(file_diff("a.py", 30), 10, 10_000)

    added = [line for line in capped.splitlines() if line.startswith("+line")]
    assert shown_files(capped) == ["a/a.py"]
    assert len(added) == 10


def test_files_past_the_byte_budget_are_dropped_whole():
    diff = "".join(file_diff(f"f{n}.py", 20) for n in range(5))
    one_file = len(file_diff("f0.py", 20).encode())

    capped = context_deliver.cap_per_file(diff, 100, one_file * 2)

    assert shown_files(capped) == ["a/f0.py", "a/f1.py"]


def test_the_first_file_shows_even_when_it_alone_exceeds_the_budget():
    capped = context_deliver.cap_per_file(file_diff("big.py", 50) + file_diff("next.py", 5), 100, 10)

    assert shown_files(capped) == ["a/big.py"]


def test_an_empty_diff_stays_empty():
    assert context_deliver.cap_per_file("", 10, 100) == ""


# apply.py: the full run


def test_staged_only_never_takes_later_worktree_edits(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/banner")
    write(repo, "src/app.ts", "approved\n")
    git_out(repo, "add", "src/app.ts")
    context = gather(stubs, repo)
    token = next((line.partition("=")[2] for line in context.stdout.splitlines()
                  if line.startswith("STAGED_SNAPSHOT=")), "missing")
    plan = plan_file(tmp_path, {"action": "keep", "name": "fix/banner"},
                     [{"files": ["src/app.ts"], "message": "fix: banner"}])
    plan.write_text(json.dumps({**json.loads(plan.read_text()), "staged_snapshot": token}))
    write(repo, "src/app.ts", "not approved\n")

    result = execute(stubs, repo, plan)

    assert result.returncode == 0, result.stderr
    assert (repo / "src/app.ts").read_text() == "not approved\n"
    assert subprocess.check_output([REAL_GIT, "show", "HEAD:src/app.ts"], cwd=repo, text=True) == "approved\n"


def test_a_kept_branch_is_committed_pushed_and_opened_in_order(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/banner")
    write(repo, "src/banner/state.ts")
    write(repo, "src/banner/state.test.ts")
    write(repo, "package.json", "{}\n")
    plan = plan_file(tmp_path, {"action": "keep", "name": "fix/banner"}, [
        {"files": ["package.json"], "message": "build: add manifest"},
        {"files": ["src/banner/state.ts", "src/banner/state.test.ts"], "message": "fix(banner): keep state\n\n- why"},
    ])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert subjects(repo, 2) == ["fix(banner): keep state", "build: add manifest"]
    assert [call[-1] for call in pushes(stubs)] == ["fix/banner"]
    create = created(stubs)
    assert len(create) == 1
    assert create[0][create[0].index("--title") + 1] == "fix: banner"
    assert f"Created: {URL}" in result.stdout


def test_work_on_the_default_branch_moves_to_a_new_branch(stubs, repo, tmp_path):
    write(repo, "src/banner.ts")
    plan = plan_file(tmp_path, {"action": "create", "name": "feature/banner"}, [
        {"files": ["src/banner.ts"], "message": "feat: add banner"},
    ])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert git_out(repo, "branch", "--show-current") == "feature/banner"
    assert subjects(repo, 1) == ["feat: add banner"]
    assert git_out(repo, "rev-parse", "main") == git_out(repo, "rev-parse", "origin/main")
    assert created(stubs)[0][created(stubs)[0].index("--title") + 1] == "feat: banner"


def test_leaving_existing_commits_out_branches_off_the_base(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "chore/bump-deps")
    write(repo, "deps.txt")
    commit(repo, "chore: bump deps")
    write(repo, "src/banner.ts")
    plan = plan_file(tmp_path, {"action": "create-from-base", "name": "fix/banner"}, [
        {"files": ["src/banner.ts"], "message": "fix: keep banner"},
    ])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert git_out(repo, "log", "origin/main..HEAD", "--pretty=%s").splitlines() == ["fix: keep banner"]
    assert subjects(repo, 1) == ["fix: keep banner"]
    assert git_out(repo, "log", "-n1", "--pretty=%s", "chore/bump-deps") == "chore: bump deps"


def test_a_nonstandard_branch_is_renamed_before_committing(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "my-work")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "rename", "name": "fix/a"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert git_out(repo, "branch", "--show-current") == "fix/a"
    assert git_out(repo, "branch", "--list", "my-work") != ""
    assert "git branch -D my-work" in result.stdout


def test_existing_commits_alone_are_pushed_and_opened(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    commit(repo, "fix: a")
    plan = plan_file(tmp_path, {"action": "keep"}, [])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert len(pushes(stubs)) == 1 and len(created(stubs)) == 1


def test_an_open_pr_for_the_branch_is_reused(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan, env={"DELIVER_STUB_LIST": json.dumps([{"url": EXISTING_URL}])})

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert created(stubs) == []
    assert f"Updated: {EXISTING_URL}" in result.stdout


def test_a_github_issue_branch_closes_its_issue(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/gh-42-banner")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    create = created(stubs)[0]
    assert create[create.index("--title") + 1] == "fix: banner"
    assert apply_deliver.with_closes("Body.\n", "Closes #42").endswith("Closes #42\n")
    assert apply_deliver.with_closes("Body.\nCloses #42\n", "Closes #42") == "Body.\nCloses #42\n"


# apply.py: refusals happen before the first write


def head(project):
    return git_out(project, "rev-parse", "HEAD")


def test_keeping_the_default_branch_is_refused(stubs, repo, tmp_path):
    write(repo, "a.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before and stubs.calls() == []


@pytest.mark.parametrize("name", ["my-work", "feat/a", "fix/A"])
def test_a_nonstandard_new_branch_name_is_refused(stubs, repo, tmp_path, name):
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "create", "name": name}, [{"files": ["a.ts"], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert git_out(repo, "branch", "--show-current") == "main"


def test_a_typographic_dash_in_a_message_is_refused_before_any_commit(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    write(repo, "b.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [
        {"files": ["a.ts"], "message": "fix: a"},
        {"files": ["b.ts"], "message": f"fix: b {EM_DASH} c"},
    ])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before


def test_a_path_under_a_symlink_in_the_second_commit_is_refused_before_any_changes(stubs, repo, tmp_path):
    write(repo, "settings.ts")
    write(tmp_path, "catalog/ask-work/SKILL.md")
    skills = repo / ".agents/skills"
    skills.mkdir(parents=True)
    (skills / "ask-work").symlink_to(tmp_path / "catalog/ask-work", target_is_directory=True)
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "create", "name": "fix/settings"}, [
        {"files": ["settings.ts"], "message": "fix: settings"},
        {"files": [".agents/skills/ask-work/SKILL.md"], "message": "docs: add skill"},
    ])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_BLOCKED
    assert "commit 2:" in result.stderr and ".agents/skills/ask-work" in result.stderr
    assert head(repo) == before
    assert git_out(repo, "branch", "--show-current") == "main"
    assert git_out(repo, "diff", "--cached", "--name-only") == ""
    assert pushes(stubs) == [] and created(stubs) == []


def test_an_explicit_repo_symlink_is_committed_as_a_link(stubs, repo, tmp_path):
    (repo / "README-link.md").symlink_to("README.md")
    plan = plan_file(tmp_path, {"action": "create", "name": "docs/readme-link"}, [
        {"files": ["README-link.md"], "message": "docs: link the readme"},
    ])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert git_out(repo, "ls-tree", "HEAD", "README-link.md").startswith("120000 blob ")
    assert git_out(repo, "show", "HEAD:README-link.md") == "README.md"


def test_an_attribution_line_in_the_body_is_refused(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(
        tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}],
        body="Body.\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n",
    )

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert stubs.calls() == []


@pytest.mark.parametrize("path", [".env", "keys/service-key.json", ".claude/tasks/1.json"])
def test_secrets_and_agent_state_are_refused(stubs, repo, tmp_path, path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, path)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": [path], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED


def test_deleting_a_file_named_like_a_secret_ships(stubs, repo, tmp_path):
    write(repo, "docs/credentials.md")
    commit(repo, "docs: add credentials guide")
    git_out(repo, "update-ref", "refs/remotes/origin/main", "main")
    git_out(repo, "switch", "-q", "-c", "chore/a")
    (repo / "docs/credentials.md").unlink()
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["docs/credentials.md"], "message": "chore: drop guide"}])

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert subjects(repo, 1) == ["chore: drop guide"]


def test_a_branch_that_adds_a_secret_is_refused_on_resume(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "config/credentials.yml")
    commit(repo, "fix: a")
    plan = plan_file(tmp_path, {"action": "keep"}, [])

    assert execute(stubs, repo, plan, "--from", "push").returncode == apply_deliver.EXIT_BLOCKED
    assert pushes(stubs) == []


def test_an_existing_branch_name_is_refused(stubs, repo, tmp_path):
    git_out(repo, "branch", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "create", "name": "fix/a"}, [{"files": ["a.ts"], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED


def test_a_branch_with_nothing_to_ship_is_refused(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    plan = plan_file(tmp_path, {"action": "keep"}, [])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert pushes(stubs) == [] and created(stubs) == []


# apply.py: failure and resume


def test_a_failed_push_keeps_the_commits_and_never_opens_a_pr(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    failed = execute(stubs, repo, plan, env={"DELIVER_STUB_PUSH_CODE": "1"})

    assert failed.returncode == apply_deliver.EXIT_PUSH_FAILED
    assert subjects(repo, 1) == ["fix: a"]
    assert created(stubs) == []

    for remote_head in (None, git_out(repo, "rev-parse", "main")):
        env = {"DELIVER_STUB_REMOTE_HEAD": remote_head} if remote_head else {}
        premature = execute(stubs, repo, plan, "--from", "pr", env=env)
        assert premature.returncode == apply_deliver.EXIT_PUSH_FAILED
        assert created(stubs) == []

    resumed = execute(stubs, repo, plan, "--from", "pr", env={"DELIVER_STUB_REMOTE_HEAD": head(repo)})

    assert resumed.returncode == apply_deliver.EXIT_OK, resumed.stderr
    assert subjects(repo, 2) == ["fix: a", "chore: init"]
    assert len(pushes(stubs)) == 1 and len(created(stubs)) == 1


def test_github_https_origin_rewritten_to_ssh_is_fetched_and_pushed_over_https(stubs, repo, tmp_path):
    https = "https://github.com/owner/project.git"
    git_out(repo, "config", "remote.origin.url", https)
    git_out(repo, "config", "--global", "url.git@github.com:.insteadOf", "https://github.com/")
    assert git_out(repo, "remote", "get-url", "--push", "origin") == "git@github.com:owner/project.git"
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan)
    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    push, = pushes(stubs)
    assert git_out(repo, *push[1:push.index("push")], "remote", "get-url", "--push", "origin") == https

    assert gather(stubs, repo).returncode == 0
    fetch, = fetches(stubs)
    assert git_out(repo, *fetch[1:fetch.index("fetch")], "remote", "get-url", "origin") == https


@pytest.mark.parametrize("push_url", ["https://github.com/owner/other.git", "git@github.com:owner/project.git"])
def test_an_unverified_https_push_is_refused_before_committing(stubs, repo, tmp_path, push_url):
    git_out(repo, "config", "remote.origin.pushurl", push_url)
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before
    assert pushes(stubs) == [] and created(stubs) == []


def test_https_origin_with_userinfo_is_refused_before_committing(stubs, repo, tmp_path):
    git_out(repo, "config", "remote.origin.url", "https://test-credential@github.com/owner/project.git")
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan)
    assert result.returncode == apply_deliver.EXIT_BLOCKED
    assert "test-credential" not in result.stderr
    assert head(repo) == before
    assert pushes(stubs) == []


def test_a_refused_create_is_a_named_failure(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    result = execute(stubs, repo, plan, env={"DELIVER_STUB_CREATE_CODE": "1"})

    assert result.returncode == apply_deliver.EXIT_CREATE_FAILED


def test_a_stray_staged_path_stops_the_commit_loop(stubs, repo, tmp_path):
    git_out(repo, "switch", "-q", "-c", "fix/a")
    write(repo, "a.ts")
    write(repo, "stray.ts")
    git_out(repo, "add", "stray.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["a.ts"], "message": "fix: a"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_COMMIT_FAILED
    assert head(repo) == before


# Fork point and base: a second PR from the same session must not repeat the first one's commits


def pr_list(state, base="main"):
    return json.dumps([{"url": EXISTING_URL, "state": state, "baseRefName": base}])


def feature_branch_with_a_commit(project, name="feature/a"):
    git_out(project, "switch", "-q", "-c", name)
    slug = name.rpartition("/")[2]
    write(project, f"{slug}.ts")
    commit(project, f"feat: {slug}")
    git_out(project, "update-ref", f"refs/remotes/origin/{name}", "HEAD")
    git_out(project, "branch", "-q", f"--set-upstream-to=origin/{name}")


def test_context_fetches_the_base_and_the_upstream_first(stubs, repo):
    feature_branch_with_a_commit(repo)

    found = target(gather(stubs, repo).stdout)

    assert found["BASE_FRESH"] == "yes"
    assert [call[-2:] for call in fetches(stubs)] == [["main", "feature/a"]]


def test_context_keeps_going_on_a_stale_base_when_the_fetch_fails(stubs, repo):
    write(repo, "a.ts")

    result = stubs(str(SCRIPTS / "context.py"), cwd=repo, extra_env={"DELIVER_STUB_FETCH_CODE": "128"})

    assert result.returncode == 0
    assert target(result.stdout)["BASE_FRESH"].startswith("stale")


def test_context_marks_a_branch_with_an_open_pr_as_a_stack_candidate(stubs, repo):
    feature_branch_with_a_commit(repo)
    write(repo, "b.ts")

    result = stubs(str(SCRIPTS / "context.py"), cwd=repo, extra_env={"DELIVER_STUB_LIST": pr_list("OPEN")})
    found = target(result.stdout)

    assert (found["BRANCH_PR"], found["BRANCH_PR_STATE"], found["BRANCH_PR_BASE"]) == (EXISTING_URL, "open", "main")
    assert found["STACK_CANDIDATE"] == "feature/a"
    assert found["BASE"] == "main"


def test_context_reports_a_merged_pr_for_the_branch(stubs, repo):
    feature_branch_with_a_commit(repo)

    result = stubs(str(SCRIPTS / "context.py"), cwd=repo, extra_env={"DELIVER_STUB_LIST": pr_list("MERGED")})

    assert target(result.stdout)["BRANCH_PR_STATE"] == "merged"


def test_context_keeps_a_stacked_branch_on_its_parent_base(stubs, repo):
    feature_branch_with_a_commit(repo)
    feature_branch_with_a_commit(repo, "feature/b")

    result = stubs(str(SCRIPTS / "context.py"), cwd=repo, extra_env={"DELIVER_STUB_LIST": pr_list("OPEN", "feature/a")})
    found = target(result.stdout)

    assert (found["BASE"], found["BASE_REF"]) == ("feature/a", "origin/feature/a")
    assert found["UNPUSHED_COMMITS"] == "0"


def test_context_never_offers_a_stack_from_the_default_branch(stubs, repo):
    write(repo, "a.ts")
    assert target(gather(stubs, repo).stdout)["STACK_CANDIDATE"] == "<none>"


def test_a_new_branch_off_a_feature_branch_against_the_default_is_refused(stubs, repo, tmp_path):
    feature_branch_with_a_commit(repo)
    write(repo, "b.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "create", "name": "feature/b"}, [{"files": ["b.ts"], "message": "feat: b"}])

    assert execute(stubs, repo, plan).returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before
    assert git_out(repo, "branch", "--show-current") == "feature/a"


def test_a_new_branch_off_a_feature_branch_stacks_on_it(stubs, repo, tmp_path):
    feature_branch_with_a_commit(repo)
    write(repo, "b.ts")
    plan = plan_file(
        tmp_path, {"action": "create", "name": "feature/b"}, [{"files": ["b.ts"], "message": "feat: b"}],
        base="feature/a",
    )

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    create = created(stubs)[0]
    assert create[create.index("--base") + 1] == "feature/a"
    assert git_out(repo, "log", "--pretty=%s", "origin/feature/a..HEAD") == "feat: b"


def test_independent_work_on_a_shipped_branch_leaves_its_commits_behind(stubs, repo, tmp_path):
    feature_branch_with_a_commit(repo)
    write(repo, "b.ts")
    plan = plan_file(
        tmp_path, {"action": "create-from-base", "name": "feature/b"}, [{"files": ["b.ts"], "message": "feat: b"}],
    )

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_OK, result.stderr
    assert git_out(repo, "log", "--pretty=%s", "origin/main..HEAD") == "feat: b"


def test_keeping_a_branch_whose_pr_is_merged_is_refused(stubs, repo, tmp_path):
    feature_branch_with_a_commit(repo)
    write(repo, "b.ts")
    before = head(repo)
    plan = plan_file(tmp_path, {"action": "keep"}, [{"files": ["b.ts"], "message": "feat: b"}])

    result = execute(stubs, repo, plan, env={"DELIVER_STUB_LIST": pr_list("MERGED")})

    assert result.returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before and pushes(stubs) == []


def conflicting_branch(project, tmp_path):
    """`fix/readme` about to commit a README line that origin/main rewrote meanwhile."""
    git_out(project, "switch", "-q", "-c", "fix/readme")
    git_out(project, "switch", "-q", "main")
    write(project, "README.md", "# theirs\n")
    commit(project, "docs: theirs")
    git_out(project, "update-ref", "refs/remotes/origin/main", "HEAD")
    git_out(project, "reset", "-q", "--hard", "HEAD~1")
    git_out(project, "switch", "-q", "fix/readme")
    write(project, "README.md", "# ours\n")
    return plan_file(tmp_path, {"action": "keep"}, [{"files": ["README.md"], "message": "docs: ours"}])


def merging(project):
    return subprocess.run([REAL_GIT, "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=project).returncode == 0


def test_a_branch_that_conflicts_with_the_base_is_left_mid_merge_before_the_push(stubs, repo, tmp_path):
    plan = conflicting_branch(repo, tmp_path)

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_CONFLICT
    assert subjects(repo, 1) == ["docs: ours"] and pushes(stubs) == []
    assert "README.md" in result.stderr and merging(repo)


def test_an_unresolved_merge_is_never_pushed(stubs, repo, tmp_path):
    plan = conflicting_branch(repo, tmp_path)
    execute(stubs, repo, plan)

    conflicted = execute(stubs, repo, plan, "--from", "push")
    write(repo, "README.md", "<<<<<<< HEAD\n# ours\n=======\n# theirs\n>>>>>>> origin/main\n")
    git_out(repo, "add", "README.md")
    marked = execute(stubs, repo, plan, "--from", "push")

    assert conflicted.returncode == marked.returncode == apply_deliver.EXIT_CONFLICT
    assert pushes(stubs) == [] and merging(repo)


def test_a_resolved_merge_is_committed_and_pushed(stubs, repo, tmp_path):
    plan = conflicting_branch(repo, tmp_path)
    execute(stubs, repo, plan)
    write(repo, "README.md", "# ours and theirs\n")
    git_out(repo, "add", "README.md")

    resumed = execute(stubs, repo, plan, "--from", "push")

    assert resumed.returncode == apply_deliver.EXIT_OK, resumed.stderr
    assert [call[-1] for call in pushes(stubs)] == ["fix/readme"]
    assert not merging(repo)
    assert subprocess.run([REAL_GIT, "merge-base", "--is-ancestor", "origin/main", "HEAD"], cwd=repo).returncode == 0
    assert subjects(repo, 1) != ["docs: ours"]


def test_a_fresh_run_refuses_to_commit_over_a_merge_in_progress(stubs, repo, tmp_path):
    plan = conflicting_branch(repo, tmp_path)
    execute(stubs, repo, plan)
    before = head(repo)

    result = execute(stubs, repo, plan)

    assert result.returncode == apply_deliver.EXIT_BLOCKED
    assert head(repo) == before and pushes(stubs) == []
