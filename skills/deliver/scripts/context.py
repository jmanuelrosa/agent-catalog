#!/usr/bin/env python3
"""context.py - one-shot repository context for the /deliver skill.

Prints everything the drafting steps need in a single Bash round-trip: host,
base (fetched first) and current branch, the PR/MR the branch already has, the
commits already on the branch (split into pushed and not yet pushed), the working tree (status, stats, filtered diffs, untracked
previews), the resolved GitLab account, and the PR/MR template.

Self-contained on purpose: /deliver is the trial replacement for /commit and /pr,
so it shares no code with them and survives their removal. apply.py imports the
pure derivation functions from here by path.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_NOT_A_REPO = 2
EXIT_NO_REMOTE = 3
EXIT_UNSUPPORTED_HOST = 4
EXIT_NO_BASE = 5
EXIT_NO_BRANCH = 6

RUN_TIMEOUT = 60
DIFF_FILE_CAP = int(os.environ.get("DELIVER_DIFF_FILE_CAP") or 250)
DIFF_BYTE_CAP = int(os.environ.get("DELIVER_DIFF_BYTE_CAP") or 24000)
UNTRACKED_CAP = int(os.environ.get("DELIVER_UNTRACKED_CAP") or 80)
RECENT_SUBJECTS = 10

# Noisy paths excluded from the drafting view only; they still appear in the
# stat sections so they ship with the concern they belong to. The single-star
# form is deliberate: git treats `**/name` as requiring a leading directory.
EXCLUDES = (
    ":(exclude)*package-lock.json",
    ":(exclude)*yarn.lock",
    ":(exclude)*pnpm-lock.yaml",
    ":(exclude)*bun.lock*",
    ":(exclude)*.min.js",
    ":(exclude)*.min.css",
    ":(exclude)*.map",
    ":(exclude)*node_modules/*",
    ":(exclude)*dist/*",
    ":(exclude)*build/*",
    ":(exclude)*.next/*",
    ":(exclude)*.generated.*",
    ":(exclude)*_generated.*",
    ":(exclude)*.pb.ts",
)

BRANCH_TYPES = frozenset(
    {"feature", "fix", "chore", "docs", "refactor", "test", "perf", "ci", "build", "style", "revert"}
)
# Branch types and commitlint's commit types disagree on exactly one member.
COMMIT_TYPE_FOR_BRANCH_TYPE = {"feature": "feat"}
BRANCH_RE = re.compile(
    rf"^({'|'.join(sorted(BRANCH_TYPES))})/"
    r"([A-Z]+-[0-9]+-|gh-[0-9]+-)?[a-z0-9][a-z0-9-]*$"
)

JIRA_TICKET = re.compile(r"^(?P<ref>[A-Z]+-[0-9]+)(?:-|$)")
GITHUB_TICKET = re.compile(r"^(?P<ref>gh-(?P<number>[0-9]+))(?:-|$)")

MONOREPO_ROOTS = ("packages", "apps")
# Container directories that name no feature and make a useless scope.
GENERIC_DIRS = frozenset(
    {"src", "lib", "libs", "app", "apps", "packages", "modules", "source", "test", "tests", "__tests__"}
)

GITHUB_TEMPLATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md")
GITLAB_TEMPLATES = (".gitlab/merge_request_templates/*.md",)

GLAB_ACCOUNT = re.compile(r"Logged in to (\S+) as (\S+)")
GLAB_ENDPOINT = re.compile(r"REST API Endpoint:\s*(\S+)")


def fail(message, code):
    print(f"context.py: {message}", file=sys.stderr)
    sys.exit(code)


def run(argv):
    """A finished process, or a failed stand-in when the binary is absent or hangs."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=RUN_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(argv, 1, "", "")


def git(*args, strip=True):
    proc = run(["git", "-c", "color.ui=never", *args])
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip() if strip else proc.stdout


def staged_snapshot():
    head = git("rev-parse", "HEAD")
    index = run(["git", "ls-files", "--stage", "--full-name", "-z"])
    if not head or index.returncode != 0:
        return None
    return hashlib.sha256(f"{head}\0{index.stdout}".encode()).hexdigest()


def detect_host(remote):
    if "github" in remote:
        return "gh"
    if "gitlab" in remote:
        return "glab"
    return ""


def parse_remote(url):
    """(host, namespace) from either an scp-style or a URL-style remote."""
    if "://" in url:
        parts = urlsplit(url)
        host, path = parts.hostname or "", parts.path
    else:
        userhost, _, path = url.partition(":")
        host = userhost.rpartition("@")[2]
    return host, path.strip("/").removesuffix(".git")


def origin_head():
    return git("symbolic-ref", "--short", "refs/remotes/origin/HEAD").removeprefix("origin/")


def default_branch(host):
    base = origin_head()
    if not base:
        git("remote", "set-head", "origin", "-a")
        base = origin_head()
    if base:
        return base
    if host == "gh":
        argv = ["gh", "repo", "view", "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"]
    else:
        argv = ["glab", "repo", "view", "-F", "json", "--jq", ".default_branch"]
    proc = run(argv)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def resolve_ref(base):
    """The comparable ref for `base`, preferring the remote's copy.

    The PR lands on the remote base, and on the default branch itself the local
    ref would hide every commit that is not pushed yet.
    """
    for candidate in (f"origin/{base}", base):
        if run(["git", "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}"]).returncode == 0:
            return candidate
    return ""


def upstream():
    return git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")


def github_https(remote, *, push=False):
    """Command-local HTTPS options, only if origin still resolves to the same repo."""
    name, project = parse_remote(remote)
    raw = git("config", "--get-all", "remote.origin.url").splitlines()
    if not name or not project or len(raw) != 1:
        return None
    web_urls = (urlsplit(url) for url in (raw[0], remote) if url.startswith(("http://", "https://")))
    if any(url.username is not None or url.query or url.fragment for url in web_urls):
        return None
    lookup = ["remote", "get-url", *(["--push"] if push else []), "--all", "origin"]
    if push:
        destinations = git(*lookup).splitlines()
        if len(destinations) != 1 or parse_remote(destinations[0]) != (name, project):
            return None
    target = remote if remote.startswith("https://") else f"https://{name}/{project}.git"
    key = "pushInsteadOf" if push else "insteadOf"
    # Git matches rewrites against the stored URL, not the result of a prior rewrite.
    options = [
        "-c", f"url.{target}.{key}={raw[0]}",
        "-c", "credential.helper=",
        "-c", "credential.helper=!gh auth git-credential",
    ]
    return options if git(*options, *lookup) == target else None


def fetch(host, remote, refs):
    """Refresh the remote copies of `refs`; the base moves under a long session."""
    options = github_https(remote) if host == "gh" else []
    if options is None:
        return "stale (cannot verify the HTTPS address of origin)"
    proc = run(["git", *options, "fetch", "--quiet", "--no-tags", "origin", *refs])
    if proc.returncode == 0:
        return "yes"
    reason = (proc.stderr.strip().splitlines() or ["fetch failed"])[-1]
    return f"stale ({reason})"


PR_STATES = {"open": "open", "opened": "open", "merged": "merged", "closed": "closed", "locked": "closed"}


def branch_pr(host, branch, repo=""):
    """The newest PR/MR whose head is `branch`, in any state, or None.

    A merged PR means the branch's commits already reached the base, squashed or
    not, so anything shipped from it again conflicts with that copy.
    """
    if host == "gh":
        argv = ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "1",
                "--json", "url,state,baseRefName"]
        keys = ("url", "state", "baseRefName")
    else:
        argv = ["glab", "mr", "list", "--source-branch", branch, "--all", "-F", "json",
                *(["-R", repo] if repo else [])]
        keys = ("web_url", "state", "target_branch")
    proc = run(argv)
    if proc.returncode != 0:
        return None
    try:
        found = json.loads(proc.stdout or "[]")
    except ValueError:
        return None
    if not found or not isinstance(found, list):
        return None
    url, state, base = (found[0].get(key) or "" for key in keys)
    return {"url": url, "state": PR_STATES.get(state.lower(), state.lower()), "base": base}


def glab_accounts():
    """(host, account, api_host) per authenticated host, from `glab auth status`.

    glab writes the block to stderr and, when sandboxed, appends an unrelated
    config-write error, so both streams are scanned and the exit code ignored.
    """
    proc = run(["glab", "auth", "status"])
    found = []
    for line in f"{proc.stderr}\n{proc.stdout}".splitlines():
        account = GLAB_ACCOUNT.search(line)
        if account:
            found.append([account.group(1), account.group(2), account.group(1)])
            continue
        endpoint = GLAB_ENDPOINT.search(line)
        if endpoint and found:
            found[-1][2] = urlsplit(endpoint.group(1)).hostname or found[-1][2]
    return [tuple(entry) for entry in found]


def glab_candidates(accounts, remote_host):
    """Authenticated hosts whose key or API endpoint matches the remote host."""
    return [(host, account) for host, account, api in accounts if remote_host in (host, api)]


def find_template(root, host):
    """The repo's PR/MR template, the host's own shape first."""
    own, other = (GITLAB_TEMPLATES, GITHUB_TEMPLATES) if host == "glab" else (GITHUB_TEMPLATES, GITLAB_TEMPLATES)
    for pattern in own + other:
        for match in sorted(root.glob(pattern)):
            if match.is_file():
                return match
    return None


def split_ticket(rest):
    """(ticket ref, kind, issue number, remaining slug) for a branch tail."""
    for kind, pattern in (("github", GITHUB_TICKET), ("jira", JIRA_TICKET)):
        match = pattern.match(rest)
        if match:
            number = match.groupdict().get("number") or ""
            return match.group("ref"), kind, number, rest[match.end("ref") :].lstrip("-")
    return "", "none", "", rest


def prose(slug):
    return " ".join(re.sub(r"[-_]+", " ", slug).split())


def monorepo_package(paths):
    names = set()
    for path in paths:
        parts = path.split("/")
        if len(parts) < 3 or parts[0] not in MONOREPO_ROOTS:
            return ""
        names.add(parts[1])
    return names.pop() if len(names) == 1 else ""


def shared_directory(paths):
    directories = [path.split("/")[:-1] for path in paths]
    common = []
    for level in zip(*directories):
        if len(set(level)) != 1:
            break
        common.append(level[0])
    for name in reversed(common):
        if name.lower() not in GENERIC_DIRS:
            return name
    return ""


def shared_areas(paths):
    """Path segments every file has in common, longest first."""
    if len(paths) < 2:
        return []
    per_path = []
    for path in paths:
        parts = path.split("/")
        segments = {segment.lower() for segment in parts[:-1]}
        segments.add(parts[-1].split(".")[0].lower())
        per_path.append({s for s in segments if s and s not in GENERIC_DIRS})
    shared = set.intersection(*per_path)
    return sorted(shared, key=lambda segment: (-len(segment), segment))


def derive_scope(paths):
    """(scope, candidates) from the changed files, by the three-rule precedence."""
    paths = [path for path in paths if path]
    if not paths:
        return "", []
    package = monorepo_package(paths)
    if package:
        return package, []
    directory = shared_directory(paths)
    if directory:
        return directory, []
    areas = shared_areas(paths)
    if len(areas) == 1:
        return areas[0], []
    return "", areas


def derive_title(branch, files):
    """The title, ticket and scope implied by a branch name and its diff.

    Pure: no git, no filesystem, no environment. A GitHub issue never becomes a
    title suffix because GitHub appends its own `(#<pr-number>)` on squash merge,
    so `(#456)` in a title reads as a PR number; its link goes in the body.
    """
    derived = {
        "conventional": False,
        "type": "",
        "scope": "",
        "scope_candidates": [],
        "slug": "",
        "ticket": "",
        "ticket_kind": "none",
        "closes": "",
        "title": "",
    }
    if not BRANCH_RE.fullmatch(branch):
        return derived
    branch_type, _, rest = branch.partition("/")

    ticket, kind, number, tail = split_ticket(rest)
    commit_type = COMMIT_TYPE_FOR_BRANCH_TYPE.get(branch_type, branch_type)
    slug = prose(tail)
    scope, candidates = derive_scope(files)

    title = f"{commit_type}({scope})" if scope else commit_type
    if slug:
        title = f"{title}: {slug}"
    if kind == "jira":
        title = f"{title} ({ticket})"

    derived.update(
        conventional=True,
        type=commit_type,
        scope=scope,
        scope_candidates=candidates,
        slug=slug,
        ticket=ticket,
        ticket_kind=kind,
        closes=f"Closes #{number}" if kind == "github" else "",
        title=title,
    )
    return derived


def branch_convention(branch, base):
    if branch == base:
        return "default"
    return "ok" if BRANCH_RE.fullmatch(branch) else "nonstandard"


def cap_file(section, cap):
    head, _, rest = section.partition("\n")
    body = rest.splitlines()
    if len(body) <= cap:
        return section
    kept = body[:cap]
    return "\n".join([head, *kept, f"... [capped at {cap} lines; run git diff -- <path> for the rest]"]) + "\n"


def cap_per_file(diff, cap, budget):
    sections = [s for s in re.split(r"(?=^diff --git )", diff, flags=re.MULTILINE) if s]
    out, used = [], 0
    for index, section in enumerate(sections):
        capped = cap_file(section, cap)
        size = len(capped.encode())
        if out and used + size > budget:
            left = sum(1 for s in sections[index:] if s.startswith("diff --git "))
            out.append(f"... [{left} more files omitted, diff reached {budget} bytes; run git diff -- <path> for each]\n")
            break
        out.append(capped)
        used += size
    return "".join(out)


def untracked_previews(cap):
    out = []
    for path in git("ls-files", "--others", "--exclude-standard").splitlines():
        out.append(f"--- {path}")
        file = Path(path)
        if file.is_symlink():
            out.append("[symlink; Git tracks the link, not its target]")
            continue
        if not file.is_file():
            out.append("[directory or non-regular file]")
            continue
        try:
            lines = file.read_text(errors="replace").splitlines()
        except OSError:
            out.append("[unreadable]")
            continue
        out.extend(lines[:cap])
        if len(lines) > cap:
            out.append(f"... [capped: {len(lines)} lines total]")
    return "\n".join(out)


def emit(key, value):
    print(f"{key}={value}")


def section(title, body):
    print(f"\n== {title} ==")
    print(body)


class Parser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error, which is the not-a-repo code here."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"context.py: {message}\n")


def main():
    parser = Parser(prog="context.py", description=__doc__.splitlines()[0])
    parser.add_argument("base", nargs="?", help="base branch, overrides origin/HEAD")
    args = parser.parse_args()

    toplevel = git("rev-parse", "--show-toplevel")
    if not toplevel:
        fail("not inside a git repository", EXIT_NOT_A_REPO)
    os.chdir(toplevel)
    root = Path(toplevel)

    remote = git("remote", "get-url", "origin")
    if not remote:
        fail("no origin remote, nothing to open a PR against", EXIT_NO_REMOTE)
    host = detect_host(remote)
    if not host:
        fail(f"unsupported remote host: {remote}", EXIT_UNSUPPORTED_HOST)

    branch = git("branch", "--show-current")
    if not branch:
        fail("detached HEAD, no branch to ship from", EXIT_NO_BRANCH)

    default = default_branch(host)
    pull_request = branch_pr(host, branch) if branch != default else None
    stacked_base = pull_request["base"] if pull_request and pull_request["state"] == "open" else ""
    base = args.base or (stacked_base if stacked_base and stacked_base != default else default)
    if not base:
        fail("could not determine the default branch", EXIT_NO_BASE)

    tracking = upstream()
    refs = [base] + ([tracking.removeprefix("origin/")] if tracking.startswith("origin/") else [])
    freshness = fetch(host, remote, refs)
    base_ref = resolve_ref(base)
    if not base_ref:
        fail(f"base branch {base} resolves to nothing locally, fetch it first", EXIT_NO_BASE)

    unpushed_range = [f"{base_ref}..HEAD"] + ([f"^{tracking}"] if tracking else [])
    unpushed = git("log", *unpushed_range, "--pretty=%h %s")
    pushed = git("log", f"{base_ref}..{tracking}", "--pretty=%h %s") if tracking else ""
    status = git("status", "--porcelain=v1", strip=False).rstrip("\n")

    files = [line for line in git("diff", "--name-only", f"{base_ref}...HEAD").splitlines() if line]
    derived = derive_title(branch, files)

    print("== target ==")
    emit("HOST", host)
    emit("BASE", base)
    emit("BASE_REF", base_ref)
    emit("BASE_FRESH", freshness)
    emit("DEFAULT_BRANCH", default or "<unknown>")
    emit("BRANCH", branch)
    emit("STAGED_SNAPSHOT", staged_snapshot() or "unavailable")
    emit("BRANCH_CONVENTION", branch_convention(branch, default or base))
    emit("UPSTREAM", tracking or "<none>")
    emit("WORKTREE", "dirty" if status else "clean")
    emit("UNPUSHED_COMMITS", len(unpushed.splitlines()))
    emit("PUSHED_COMMITS", len(pushed.splitlines()))
    emit("BRANCH_PR", pull_request["url"] if pull_request else "<none>")
    emit("BRANCH_PR_STATE", pull_request["state"] if pull_request else "none")
    emit("BRANCH_PR_BASE", pull_request["base"] if pull_request else "<none>")
    shipped = pushed or (pull_request and pull_request["state"] in ("open", "merged"))
    emit("STACK_CANDIDATE", branch if branch != default and shipped else "<none>")
    emit("TITLE", derived["title"])
    emit("TICKET", derived["ticket"])
    emit("TICKET_KIND", derived["ticket_kind"])

    if host == "glab":
        remote_host, namespace = parse_remote(remote)
        emit("NS", namespace)
        candidates = glab_candidates(glab_accounts(), remote_host)
        if len(candidates) == 1:
            host_key, _ = candidates[0]
            emit("GLHOST", host_key)
            emit("REPO", f"{host_key}/{namespace}")
        else:
            emit("GLHOST", "")
            emit("GLHOST_CANDIDATES", ", ".join(f"{key} ({account})" for key, account in candidates))
            if candidates:
                emit("GIT_EMAIL", git("config", "--get", "user.email"))
            else:
                emit("NOT_LOGGED_IN", remote_host)

    section("unpushed commits already on the branch", unpushed or "<none>")
    section("pushed commits already on the branch", pushed or "<none>")
    section("status (porcelain)", status or "<clean>")
    section("staged stat", git("diff", "--cached", "--stat") or "<none>")
    section("unstaged stat", git("diff", "--stat") or "<none>")
    section(
        "staged diff (noisy paths excluded, capped per file and in total)",
        cap_per_file(git("diff", "--cached", "--", ".", *EXCLUDES, strip=False), DIFF_FILE_CAP, DIFF_BYTE_CAP),
    )
    section(
        "unstaged diff (noisy paths excluded, capped per file and in total)",
        cap_per_file(git("diff", "--", ".", *EXCLUDES, strip=False), DIFF_FILE_CAP, DIFF_BYTE_CAP),
    )
    section(f"untracked previews (first {UNTRACKED_CAP} lines each)", untracked_previews(UNTRACKED_CAP))
    section("recent subjects", git("log", "-n", str(RECENT_SUBJECTS), "--pretty=%h %s") or "<no commits yet>")

    template = find_template(root, host)
    print("\n== template ==")
    if template is None:
        print("PATH=<none>")
    else:
        emit("PATH", template.relative_to(root))
        print()
        print(template.read_text(), end="")

    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
