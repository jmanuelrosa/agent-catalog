#!/usr/bin/env python3
"""apply.py - branch, commit, push and open the PR/MR for the /deliver skill.

Reads the approved plan and runs the whole outward sequence in one Bash
round-trip, so nothing after the confirmation gate waits on a human:

    {"branch": {"action": "keep", "name": "fix/gh-4-banner"},
     "commits": [{"files": ["src/a.ts"], "message": "fix(x): subject\\n\\n- why"}],
     "pr": {"base": "main", "body_file": "/tmp/claude/deliver-body-x.md",
            "repo": "gitlab.com-work/group/project"}}

`branch.action` is `keep` (ship from the current branch), `create` (new branch
at HEAD, carrying any commits already on it), `create-from-base` (new branch off
the remote base, carrying only the working tree and leaving the existing
commits behind) or `rename` (a nonstandard current branch). A PR's base is the
branch it forks from: `create` needs `pr.base` to be the current branch, which
on a feature branch makes the new PR a stack on it. `commits` may be
empty when the branch already holds the work. `pr.repo` is GitLab only and pins
the account when one server backs several. File paths are relative to the
repository root.

`--from push` resumes after the commits landed; `--from pr` resumes only when
origin has the current branch tip. Before pushing, a branch that conflicts with the
base gets the base merged in without a commit and the run exits with
EXIT_CONFLICT, leaving the conflicts in the tree for the caller to resolve and
`git add`; `--from push` then refuses while any conflict or marker remains,
commits the merge with git's own message, and pushes. Every check runs up front, before the first
mutation, and the run stops on the first failure.

The git-skill-gate hook sees this command, not what it spawns, so it gates the
script by path and this script re-implements the hook's hard blocks itself:
attribution lines and typographic dashes in any message, title or body,
`.claude/tasks/` state and cleartext secrets in a commit or on the branch,
nonstandard branch names, pushing the default branch, and a title that differs
from the derivation. It never passes --no-verify or --amend.
"""

import argparse
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_BLOCKED = 2
EXIT_COMMIT_FAILED = 3
EXIT_PUSH_FAILED = 4
EXIT_CREATE_FAILED = 5
EXIT_CONFLICT = 6

HEADER_MAX = 100
BRANCH_ACTIONS = ("keep", "create", "create-from-base", "rename")
STAGES = ("commit", "push", "pr")

ATTRIBUTION_RE = re.compile(r"(?i)co-authored-by:.*claude|generated with.*\bclaude\b|\U0001F916")
# Built from codepoints so the em-dash-gate hook never trips on this file itself.
DASH_RE = re.compile(f"[{chr(0x2014)}{chr(0x2013)}]")
TASKS_PATH_RE = re.compile(r"(^|/)\.claude/tasks/")
ADDED_MARKER_RE = re.compile(r"^\+(<{7}|>{7}|\|{7})( |$)")
SECRET_BASENAME_GLOBS = (".env", ".env.*", "*.pem", "*-key.json", "credentials*")
# `.env.*` also matches the sample files a repo deliberately tracks, and the committed,
# non-secret env files test and local scripts load through `--env-file`.
SECRET_EXEMPT_SUFFIXES = (".example", ".sample", ".template", ".dist", ".env.test", ".env.e2e", ".env.docker", ".env.dev")


def load_context():
    path = Path(__file__).with_name("context.py")
    spec = importlib.util.spec_from_file_location("deliver_context_for_apply", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CONTEXT = load_context()


def fail(message, code):
    print(f"apply.py: {message}", file=sys.stderr)
    sys.exit(code)


def run(argv):
    return subprocess.run(argv, capture_output=True, text=True)


def git(*args):
    return run(["git", *args])


def looks_secret(path):
    name = path.rsplit("/", 1)[-1]
    if name.endswith(SECRET_EXEMPT_SUFFIXES):
        return False
    return any(fnmatch.fnmatch(name, glob) for glob in SECRET_BASENAME_GLOBS)


def check_text(label, text):
    if ATTRIBUTION_RE.search(text):
        fail(f"{label} contains a Claude attribution line; attribution is handled by settings.json", EXIT_BLOCKED)
    if DASH_RE.search(text):
        fail(f"{label} contains an em/en dash; use a hyphen, comma, colon, or parentheses", EXIT_BLOCKED)


def is_deletion(path):
    """Gone from the working tree but tracked at HEAD, so committing it can only remove it."""
    return not os.path.lexists(path) and git("cat-file", "-e", f"HEAD:{path}").returncode == 0


def check_path(label, path):
    if TASKS_PATH_RE.search(path):
        fail(f"{label}: {path} is local-only agent state (.claude/tasks/) and must never be committed", EXIT_BLOCKED)
    if looks_secret(path):
        fail(f"{label}: {path} looks like a cleartext secret; drop it from the plan", EXIT_BLOCKED)


def validate_commits(commits):
    for i, commit in enumerate(commits, 1):
        files = commit.get("files") or []
        message = commit.get("message") or ""
        if not files:
            fail(f"commit {i}: empty file list", EXIT_USAGE)
        if not message.strip():
            fail(f"commit {i}: empty message", EXIT_USAGE)
        header = message.splitlines()[0]
        if len(header) > HEADER_MAX:
            fail(f"commit {i}: header exceeds {HEADER_MAX} chars: {header!r}", EXIT_BLOCKED)
        check_text(f"commit {i} message", message)
        for path in files:
            for parent in reversed(Path(path).parents):
                if parent.is_symlink():
                    fail(f"commit {i}: {path} is below symlink {parent}; Git cannot stage its contents", EXIT_BLOCKED)
            if not is_deletion(path):
                check_path(f"commit {i}", path)


def branch_exists(name):
    return git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}").returncode == 0


def validate_branch_plan(branch, base, pull_request=None):
    action, name = branch.get("action"), branch.get("name") or ""
    if action not in BRANCH_ACTIONS:
        fail(f"branch.action must be one of {', '.join(BRANCH_ACTIONS)}", EXIT_USAGE)
    current = git("branch", "--show-current").stdout.strip()
    if not current:
        fail("detached HEAD, no branch to ship from", EXIT_BLOCKED)
    if action == "create" and base != current:
        # HEAD carries every commit of the current branch, so a PR against any other
        # base repeats them and conflicts once the current branch is squash-merged.
        fail(
            f"create forks from {current!r}, so the PR stacks on it: set pr.base to {current!r}, "
            "or use create-from-base for work independent of it",
            EXIT_BLOCKED,
        )
    if action == "keep":
        if name and name != current:
            fail(f"plan keeps branch {name!r} but the current branch is {current!r}", EXIT_BLOCKED)
        name = current
    elif branch_exists(name):
        fail(f"branch {name!r} already exists; pick another name", EXIT_BLOCKED)
    if name == base:
        fail(f"{name!r} is the base branch; ship from a <type>/<slug> branch instead", EXIT_BLOCKED)
    if not CONTEXT.BRANCH_RE.fullmatch(name):
        fail(
            f"branch {name!r} is nonstandard; use <type>/<slug> or <type>/<TICKET>-<slug> "
            "with the Conventional Branch types",
            EXIT_BLOCKED,
        )
    if action == "keep" and pull_request:
        merged = pull_request(name)
        if merged and merged["state"] == "merged":
            fail(
                f"the PR for {name!r} is already merged ({merged['url']}); its commits sit on the "
                "base, so reshipping them conflicts: use create-from-base",
                EXIT_BLOCKED,
            )
    return action, name


def switch_branch(action, name, base_ref):
    if action == "keep":
        return
    previous = git("branch", "--show-current").stdout.strip()
    if action in ("create", "rename"):
        # A rename is a new branch at HEAD: git branch -m must rewrite .git/config, which the
        # agent sandbox refuses to write, and it fails only after moving the ref.
        argv = ["switch", "-c", name]
    elif action == "create-from-base":
        argv = ["switch", "--no-track", "-c", name, base_ref]
    result = git(*argv)
    if result.returncode != 0:
        hint = ""
        if action == "create-from-base":
            hint = (
                f"\n  The uncommitted changes touch files that differ on {base_ref}. Ship them as a stack"
                "\n  on the current branch instead, or move them onto the base yourself first."
            )
        fail(f"git {' '.join(argv)} failed, nothing was committed:\n{result.stderr}{hint}", EXIT_BLOCKED)
    print(f"Branch: {name}")
    if action == "rename":
        print(f"  {previous} is left in place; delete it from your terminal: git branch -D {previous}")


def conflicts_with(base_ref):
    """Paths HEAD conflicts on when merged into `base_ref`, or None when git cannot tell."""
    proc = git("merge-tree", "--write-tree", "--name-only", "--no-messages", base_ref, "HEAD")
    if proc.returncode == 0:
        return []
    if proc.returncode != 1:
        return None
    return sorted({line for line in proc.stdout.splitlines()[1:] if line.strip()})


def merge_in_progress():
    return git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0


def start_merge(base_ref):
    """Merge `base_ref` without committing, leaving its conflicts in the tree; False when git refused."""
    git("merge", "--no-commit", "--no-ff", base_ref)
    return merge_in_progress()


def staged_markers():
    """Files whose staged content adds a conflict marker the resolution left behind."""
    diff = git("diff", "--cached", "-U0", "--no-color", "--no-ext-diff").stdout
    found, path = set(), None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[len("+++ b/"):] if line.startswith("+++ b/") else None
        elif path and ADDED_MARKER_RE.match(line):
            found.add(path)
    return sorted(found)


def finish_merge():
    unresolved = [path for path in git("diff", "--name-only", "--diff-filter=U", "-z").stdout.split("\0") if path]
    leftover = staged_markers()
    if unresolved or leftover:
        fail(
            "the merge with the base is not resolved yet:\n"
            + "".join(f"    {path} (conflicted)\n" for path in unresolved)
            + "".join(f"    {path} (conflict markers)\n" for path in leftover)
            + "  Resolve and git add them, then rerun with --from push, or give up with git merge --abort.",
            EXIT_CONFLICT,
        )
    committed = git("commit", "--no-edit")
    if committed.returncode != 0:
        fail(f"the merge commit failed, the resolution stays staged:\n{committed.stdout}{committed.stderr}",
             EXIT_COMMIT_FAILED)
    print(f"Synced: {git('log', '-1', '--format=%s').stdout.strip()}")


def unplanned(staged, files):
    """`git commit` takes the whole index, so anything staged beyond the plan rides along."""
    planned = {os.path.normpath(f) for f in files}
    return [path for path in staged if path and path not in planned]


def stage(files):
    """git add cannot name a path that is gone from the worktree, so a deletion goes through git rm --cached."""
    present = [f for f in files if os.path.lexists(f)]
    gone = [f for f in files if not os.path.lexists(f)]
    added = git("--literal-pathspecs", "add", "--", *present) if present else None
    if added is not None and added.returncode != 0:
        return added
    for path in gone:
        if git("cat-file", "-e", f"HEAD:{path}").returncode != 0:
            return git("--literal-pathspecs", "add", "--", path)
        removed = git("--literal-pathspecs", "rm", "--cached", "-q", "--ignore-unmatch", "--", path)
        if removed.returncode != 0:
            return removed
    return added or git("status", "--porcelain")


def commit_all(commits, staged_snapshot=None):
    for i, commit in enumerate(commits, 1):
        if staged_snapshot is not None:
            if CONTEXT.staged_snapshot() != staged_snapshot:
                fail("staged snapshot changed since approval; show the current index before proceeding", EXIT_BLOCKED)
        else:
            added = stage(commit["files"])
            if added.returncode != 0:
                fail(f"commit {i}: git add failed:\n{added.stderr}", EXIT_COMMIT_FAILED)
        staged = git("diff", "--cached", "--no-renames", "--name-only", "-z")
        if staged.returncode != 0:
            fail(f"commit {i}: cannot inspect the index: {staged.stderr}", EXIT_COMMIT_FAILED)
        if not staged.stdout:
            fail(f"commit {i}: nothing staged after git add {' '.join(commit['files'])}", EXIT_COMMIT_FAILED)
        stray = unplanned(staged.stdout.split("\0"), commit["files"])
        if stray:
            fail(
                f"commit {i}: the index also holds paths outside this commit's plan: {', '.join(stray)}. "
                "Add them to the plan or unstage them, then rerun",
                EXIT_COMMIT_FAILED,
            )
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
            handle.write(commit["message"].rstrip("\n") + "\n")
            message_path = handle.name
        done = git("commit", "-F", message_path)
        os.unlink(message_path)
        if done.returncode != 0:
            print(done.stdout, end="")
            print(done.stderr, end="", file=sys.stderr)
            fail(
                f"commit {i}: git commit failed (pre-commit hook?); its files are still staged. "
                "Fix the cause, drop the commits that landed from the plan, and rerun",
                EXIT_COMMIT_FAILED,
            )
        print(f"[{i}/{len(commits)}] {commit['message'].splitlines()[0]}")


def changed_files(base_ref, *flags):
    proc = git("diff", "--name-only", "-z", *flags, f"{base_ref}...HEAD")
    return [path for path in proc.stdout.split("\0") if path] if proc.returncode == 0 else []


def verify_remote_head(host, remote, branch):
    options = CONTEXT.github_https(remote) if host == "gh" else []
    if options is None:
        fail("cannot verify the HTTPS address of origin", EXIT_BLOCKED)
    ref = f"refs/heads/{branch}"
    result = git(*options, "ls-remote", "--exit-code", "--refs", "origin", ref)
    head = git("rev-parse", "HEAD").stdout.strip()
    if result.returncode or result.stdout.strip() != f"{head}\t{ref}":
        fail(
            f"cannot verify that origin has the current tip of {branch}; push it before resuming the PR",
            EXIT_PUSH_FAILED,
        )


def existing_pr(host, branch, repo):
    """The URL of an open PR/MR already proposing `branch`, or an empty string."""
    if host == "gh":
        proc = run(["gh", "pr", "list", "--head", branch, "--state", "open", "--json", "url"])
        key = "url"
    else:
        proc = run(["glab", "mr", "list", "--source-branch", branch, "-F", "json", *(["-R", repo] if repo else [])])
        key = "web_url"
    if proc.returncode != 0:
        return ""
    try:
        found = json.loads(proc.stdout or "[]")
    except ValueError:
        return ""
    return found[0].get(key, "") if found else ""


def mark_draft(host, pull_request):
    if host != "gh":
        fail("draft mode is supported for GitHub pull requests only", EXIT_USAGE)
    state = run(["gh", "pr", "view", pull_request, "--json", "isDraft", "--jq", ".isDraft"])
    if state.returncode != 0:
        fail("could not inspect the existing pull request draft status", EXIT_CREATE_FAILED)
    if state.stdout.strip() == "true":
        return
    updated = run(["gh", "pr", "ready", "--undo", pull_request])
    if updated.returncode != 0:
        fail("could not mark the existing pull request as a draft", EXIT_CREATE_FAILED)
    print(f"Marked draft: {pull_request}")


def create_argv(host, base, branch, title, body, body_path, repo, draft=False):
    if host == "gh":
        return [
            "gh", "pr", "create",
        ] + (["--draft"] if draft else []) + [
            "--base", base, "--head", branch,
            "--title", title, "--body-file", body_path,
            "--assignee", "@me",
        ]
    # glab has no --description-file, so the body travels as an argv value. No
    # shell is involved here, so fences and newlines survive intact.
    return [
        "glab", "mr", "create", *(["-R", repo] if repo else []),
        "--target-branch", base, "--source-branch", branch,
        "--title", title, "--description", body,
        "--assignee", "@me", "--yes",
    ]


def with_closes(body, closes):
    if not closes or closes in body:
        return body
    return f"{body.rstrip()}\n\n{closes}\n"


def load_plan(path):
    try:
        with open(path) as handle:
            plan = json.load(handle)
    except (OSError, ValueError) as error:
        fail(f"cannot read plan: {error}", EXIT_USAGE)
    if not isinstance(plan, dict):
        fail("plan must be a JSON object", EXIT_USAGE)
    if not isinstance(plan.get("branch"), dict):
        fail("plan is missing branch", EXIT_USAGE)
    if not isinstance(plan.get("commits", []), list):
        fail("commits must be a list", EXIT_USAGE)
    pr = plan.get("pr")
    if not isinstance(pr, dict):
        fail("plan is missing pr", EXIT_USAGE)
    for key in ("base", "body_file"):
        if not str(pr.get(key) or "").strip():
            fail(f"plan is missing pr.{key}", EXIT_USAGE)
    if "draft" in pr and not isinstance(pr["draft"], bool):
        fail("pr.draft must be a boolean", EXIT_USAGE)
    return plan


def main():
    parser = argparse.ArgumentParser(prog="apply.py", description=__doc__.splitlines()[0])
    parser.add_argument("plan")
    parser.add_argument("--from", dest="stage", choices=STAGES, default="commit")
    args = parser.parse_args()

    toplevel = git("rev-parse", "--show-toplevel").stdout.strip()
    if not toplevel:
        fail("not inside a git repository", EXIT_USAGE)
    plan = load_plan(args.plan)
    os.chdir(toplevel)

    remote = git("remote", "get-url", "origin").stdout.strip()
    host = CONTEXT.detect_host(remote)
    if not host:
        fail("origin is neither GitHub nor GitLab", EXIT_USAGE)
    push_options = CONTEXT.github_https(remote, push=True) if host == "gh" and args.stage != "pr" else []
    if push_options is None:
        fail("cannot verify that the push uses HTTPS and targets the same GitHub repo as origin", EXIT_BLOCKED)
    base = plan["pr"]["base"]
    base_ref = CONTEXT.resolve_ref(base)
    if not base_ref:
        fail(f"base branch {base} resolves to nothing locally, fetch it first", EXIT_USAGE)
    repo = plan["pr"].get("repo") or ""
    draft = plan["pr"].get("draft", False)
    if draft and host != "gh":
        fail("draft mode is supported for GitHub pull requests only", EXIT_USAGE)

    try:
        body = Path(plan["pr"]["body_file"]).read_text()
    except OSError as error:
        fail(f"cannot read body file: {error}", EXIT_USAGE)
    if not body.strip():
        fail("body file is empty", EXIT_USAGE)
    check_text("body", body)

    commits = plan.get("commits") or []
    if args.stage == "commit" and merge_in_progress():
        fail("a merge is in progress: resolve it and rerun with --from push, or git merge --abort", EXIT_BLOCKED)
    if args.stage == "commit":
        validate_commits(commits)
        action, branch = validate_branch_plan(
            plan["branch"], base, lambda name: CONTEXT.branch_pr(host, name, repo))
        staged_snapshot = plan.get("staged_snapshot")
        if "staged_snapshot" in plan:
            if not isinstance(staged_snapshot, str) or re.fullmatch(r"[0-9a-f]{64}", staged_snapshot) is None:
                fail("staged-only delivery needs the approved staged snapshot", EXIT_USAGE)
            if len(commits) != 1 or action == "create-from-base":
                fail("staged-only delivery needs one commit on the current head", EXIT_BLOCKED)
            if CONTEXT.staged_snapshot() != staged_snapshot:
                fail("staged snapshot changed since approval; show the current index before proceeding", EXIT_BLOCKED)
        switch_branch(action, branch, base_ref)
        commit_all(commits, staged_snapshot)
    else:
        _, branch = validate_branch_plan({"action": "keep"}, base)

    files = changed_files(base_ref)
    if not files:
        fail(f"{branch} has no changes against {base_ref}, nothing to ship", EXIT_BLOCKED)
    # A deleted file takes nothing onto the branch, whatever its name says.
    for path in changed_files(base_ref, "--diff-filter=d"):
        check_path("branch", path)
    derived = CONTEXT.derive_title(branch, files)
    title = derived["title"]
    check_text("title", title)
    body = with_closes(body, derived["closes"])

    if args.stage != "pr":
        if merge_in_progress():
            finish_merge()
        conflicts = conflicts_with(base_ref)
        if conflicts is None:
            print(f"Conflict check skipped: git merge-tree could not compare with {base_ref}")
        elif conflicts:
            listing = "".join(f"    {path}\n" for path in conflicts)
            if not start_merge(base_ref):
                fail(
                    f"{branch} conflicts with {base_ref} in:\n{listing}"
                    f"  git refused to start the merge, likely uncommitted changes in the way. The commits\n"
                    f"  are kept: merge {base_ref} in by hand and resolve it, then rerun with --from push.",
                    EXIT_BLOCKED,
                )
            fail(
                f"{branch} conflicts with {base_ref}. The commits are kept and {base_ref} is merged in,\n"
                f"  uncommitted, with conflicts in:\n{listing}"
                "  Resolve and git add them, then rerun with --from push, or give up with git merge --abort.",
                EXIT_CONFLICT,
            )
        pushed = git(*push_options, "push", "-u", "origin", branch)
        if pushed.returncode != 0:
            print(pushed.stdout, end="")
            print(pushed.stderr, end="", file=sys.stderr)
            fail(
                "push failed. Fix the cause and rerun from this worktree with --from push, or push\n"
                "  from your own terminal and rerun with --from pr. Never retry with --no-verify.",
                EXIT_PUSH_FAILED,
            )
        print(f"Pushed {branch} to origin")
    else:
        verify_remote_head(host, remote, branch)

    open_pr = existing_pr(host, branch, repo)
    if open_pr:
        if draft:
            mark_draft(host, open_pr)
        print(f"Updated: {open_pr}")
        return EXIT_OK

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as handle:
        handle.write(body)
        body_path = handle.name
    created = run(create_argv(host, base, branch, title, body, body_path, repo, draft))
    os.unlink(body_path)
    if created.returncode != 0:
        print(created.stdout, end="")
        print(created.stderr, end="", file=sys.stderr)
        fail(f"{host} refused to create the PR/MR; once fixed, rerun with --from pr", EXIT_CREATE_FAILED)
    lines = [line.strip() for line in created.stdout.splitlines() if line.strip()]
    if not lines:
        fail(f"{host} printed no URL", EXIT_CREATE_FAILED)
    print(f"Title: {title}")
    print(f"Created: {lines[-1]}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
