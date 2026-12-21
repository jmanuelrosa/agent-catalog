#!/usr/bin/env python3
"""context.py - one-shot CodeRabbit thread context for the /coderabbit skill.

Resolves the repo and PR, fetches every review thread with its resolved and
outdated state, drops the threads a previous run already handled or a later
commit made outdated (one outdated only by a base change is kept), strips
CodeRabbit's collapsed boilerplate, and groups what survives by file path.
It also lifts the "outside diff range" findings out of the bot's review bodies,
since GitHub gives those no thread and the threads query never sees them.

Default output is a compact text report the triage step reads directly.
--json emits the same model as structured data.
"""

import argparse
import json
import os
import re
import subprocess
import sys

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_NO_REMOTE = 2
EXIT_NOT_GITHUB = 3
EXIT_NO_PR = 4
EXIT_GH_FAILED = 5

# GraphQL reports a Bot actor's login without the "[bot]" suffix that REST uses,
# and this script reads authors from GraphQL. Accept both so a change of source
# does not silently classify every thread as not-coderabbit.
BOT_LOGINS = ("coderabbitai", "coderabbitai[bot]")
SKILL_MARKER = "<!-- cr-skill -->"
HANDLED_OUTSIDE_RE = re.compile(r"<!--\s*cr-skill:outside:([0-9A-Za-z]+)\s*-->")
PAGE_SIZE = 100
MAX_PAGES = 20

BODY_CAP = int(os.environ.get("CODERABBIT_BODY_CAP", "1600"))
DIFF_CAP = int(os.environ.get("CODERABBIT_DIFF_CAP", "24"))
WALKTHROUGH_CAP = int(os.environ.get("CODERABBIT_WALKTHROUGH_CAP", "1200"))

# Resolved and outdated state exists on no `gh` subcommand and no REST endpoint;
# the GraphQL reviewThreads connection is the only source of truth for what to
# process and what to skip. Passing the document as a JSON request body on stdin
# keeps the `!` non-null markers intact, which a shell would corrupt to `\!`.
THREADS_QUERY = """
query($owner:String!,$name:String!,$pr:Int!,$endCursor:String){
  repository(owner:$owner,name:$name){
    pullRequest(number:$pr){
      headRefOid
      reviewThreads(first:%d, after:$endCursor){
        pageInfo{ hasNextPage endCursor }
        nodes{
          id isResolved isOutdated path line originalLine
          comments(first:%d){
            nodes{ databaseId author{login} body path line originalLine diffHunk originalCommit{oid} }
          }
        }
      }
    }
  }
}
""" % (PAGE_SIZE, PAGE_SIZE)

DETAILS_TAG_RE = re.compile(r"</?details\b[^>]*>", re.IGNORECASE)
SUMMARY_RE = re.compile(r"<summary\b[^>]*>.*?</summary>", re.IGNORECASE | re.DOTALL)
STRAY_TAG_RE = re.compile(r"</?(?:summary|blockquote|dl|dd|dt)\b[^>]*>", re.IGNORECASE)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
SUGGESTION_FENCE_RE = re.compile(
    r"^ {0,3}`{3,}[ \t]*suggestion\b[^\n]*\n.*?^ {0,3}`{3,}[ \t]*$\n?",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)
AI_PROMPT_RE = re.compile(
    r"^[^\n]*Prompt for AI Agents[^\n]*\n[ \t]*\n?"
    r"(?:^ {0,3}`{3,}[^\n]*\n.*?^ {0,3}`{3,}[ \t]*$\n?)?",
    re.MULTILINE | re.DOTALL,
)
BLANK_RUN_RE = re.compile(r"\n{3,}")

# A review body nests its findings in a quote block, under headings shaped
# "<kind> comments (<count>)". A finding belongs to the nearest heading before it.
QUOTE_PREFIX_RE = re.compile(r"^>[ \t]?", re.MULTILINE)
SECTION_RE = re.compile(r"([A-Za-z][A-Za-z ]*?) comments \(\d+\)")
FINDING_ID_RE = re.compile(r"<!--\s*cr-comment:v1:([0-9A-Za-z]+)\s*-->")
LOCATION_RE = re.compile(r"^`([^`\s]+?):(\d+(?:-\d+)?)`[ \t]*$", re.MULTILINE)
SUMMARY_LOCATION_RE = re.compile(r"<code>([^<\s]+?):(\d+(?:-\d+)?)</code>")
TAG_RE = re.compile(r"<[^>]+>")
SUMMARY_SEPARATOR = chr(0xB7)

# The grouped layout (marked actionable-findings-layout) has no counted headings.
# Each group is a <details> whose summary carries a badge image naming the group,
# and each finding in it is an <li> ending in its cr-comment marker.
OUTSIDE_BADGE_RE = re.compile(r'\balt="outside diff"', re.IGNORECASE)
LIST_ITEM_RE = re.compile(r"<li\b[^>]*>", re.IGNORECASE)
DIV_RE = re.compile(r"<div\b[^>]*>(.*?)</div>", re.IGNORECASE | re.DOTALL)
DIV_CLOSE_RE = re.compile(r"</div>", re.IGNORECASE)
STRONG_RE = re.compile(r"<strong>(.*?)</strong>", re.IGNORECASE | re.DOTALL)
CODE_TAG_RE = re.compile(r"<code>(.*?)</code>", re.IGNORECASE | re.DOTALL)
LAYOUT_TAG_RE = re.compile(r"</?(?:div|strong|em|li|ol|ul|p|br|sub)\b[^>]*>", re.IGNORECASE)
# The line range is printed with an en dash.
LINE_RANGE_RE = re.compile(
    r"\blines?\s*<code>(\d+)(?:\s*[-" + chr(0x2013) + r"]\s*(\d+))?</code>", re.IGNORECASE
)
LEVELS = ("critical", "major", "minor", "trivial", "info")

# The grouped layout heads an inline comment with a level badge instead of the
# older "Potential issue" or "Nitpick" labels, so the badge is read first.
BADGE_LEVEL_RE = re.compile(
    r"</picture>\s*(" + "|".join(LEVELS) + r")\s*\*\*", re.IGNORECASE
)
BADGE_SEVERITIES = {
    "critical": "potential",
    "major": "potential",
    "minor": "warning",
    "trivial": "nitpick",
    "info": "nitpick",
}

# Ordered: CodeRabbit stacks several markers on one comment and the most severe
# one decides how the triage step prioritises it.
SEVERITIES = (
    ("potential issue", "potential"),
    ("critical", "potential"),
    ("warning", "warning"),
    ("refactor suggestion", "refactor"),
    ("outside diff range", "outside-diff"),
    ("nitpick", "nitpick"),
)


def fail(message, code):
    print(f"context.py: {message}", file=sys.stderr)
    sys.exit(code)


def run(args, stdin=None):
    return subprocess.run(args, input=stdin, capture_output=True, text=True)


def gh_json(args, stdin=None):
    """(parsed stdout, error) from a gh call that answers in JSON."""
    proc = run(["gh", *args], stdin=stdin)
    if proc.returncode != 0:
        return None, proc.stderr.strip() or proc.stdout.strip()
    try:
        return json.loads(proc.stdout or "null"), None
    except ValueError as e:
        return None, f"unparseable gh output: {e}"


def graphql(query, variables):
    payload, err = gh_json(
        ["api", "graphql", "--input", "-"],
        stdin=json.dumps({"query": query, "variables": variables}),
    )
    if err:
        return None, err
    payload = payload or {}
    if payload.get("errors"):
        return None, "; ".join(e.get("message", "?") for e in payload["errors"])
    return payload.get("data"), None


def drop_details(text):
    """Remove balanced <details> regions, including nested ones."""
    parts = []
    depth = 0
    pos = 0
    for m in DETAILS_TAG_RE.finditer(text):
        if depth == 0:
            parts.append(text[pos:m.start()])
        if m.group(0).startswith("</"):
            depth = max(0, depth - 1)
        else:
            depth += 1
        pos = m.end()
    if depth == 0:
        parts.append(text[pos:])
    return "".join(parts)


def strip_noise(body):
    text = HTML_COMMENT_RE.sub("", body or "")
    text = SUMMARY_RE.sub("", text)
    text = drop_details(text)
    # Dropped rather than summarised: it is CodeRabbit's instruction block aimed
    # at an agent, so keeping it out of context also keeps it out of the reply.
    text = AI_PROMPT_RE.sub("", text)
    text = SUGGESTION_FENCE_RE.sub("", text)
    text = STRAY_TAG_RE.sub("", text)
    text = BLANK_RUN_RE.sub("\n\n", text)
    return text.strip()


def severity_of(body):
    badge = BADGE_LEVEL_RE.search(body or "")
    if badge:
        return BADGE_SEVERITIES[badge.group(1).lower()]
    low = (body or "").lower()
    for needle, label in SEVERITIES:
        if needle in low:
            return label
    return "comment"


def cap_text(text, limit):
    if limit <= 0 or len(text) <= limit:
        return text
    return text[:limit].rstrip() + f"\n... [capped at {limit} chars]"


def cap_lines(text, limit):
    lines = (text or "").splitlines()
    if limit <= 0 or len(lines) <= limit:
        return "\n".join(lines)
    kept = lines[:limit]
    kept.append(f"... [capped at {limit} lines]")
    return "\n".join(kept)


def resolve_repo():
    remote = run(["git", "remote", "get-url", "origin"])
    if remote.returncode != 0:
        fail("no origin remote", EXIT_NO_REMOTE)
    url = remote.stdout.strip()
    if "github" not in url.lower():
        fail(f"coderabbit only supports GitHub remotes (got: {url})", EXIT_NOT_GITHUB)
    data, err = gh_json(["repo", "view", "--json", "nameWithOwner"])
    if err or not (data or {}).get("nameWithOwner"):
        fail(f"cannot resolve repo: {err or 'no nameWithOwner in response'}", EXIT_GH_FAILED)
    return data["nameWithOwner"]


def resolve_pr(explicit):
    if explicit is not None:
        return explicit
    # Safe under a user alias like `pr = pr create --web`: gh gives a core command
    # precedence over a same-named alias and never expands it, verified on 2.96.0.
    data, err = gh_json(["pr", "view", "--json", "number"])
    if err or not (data or {}).get("number"):
        fail(
            "no PR for the current branch; pass a PR number or run /pr first",
            EXIT_NO_PR,
        )
    return int(data["number"])


def fetch_threads(owner, name, pr):
    """(every review thread, the PR's head commit oid)."""
    nodes = []
    head = None
    cursor = None
    for _ in range(MAX_PAGES):
        data, err = graphql(
            THREADS_QUERY,
            {"owner": owner, "name": name, "pr": pr, "endCursor": cursor},
        )
        if err:
            fail(f"reviewThreads query failed: {err}", EXIT_GH_FAILED)
        pull = ((data or {}).get("repository") or {}).get("pullRequest") or {}
        head = pull.get("headRefOid") or head
        conn = pull.get("reviewThreads")
        if conn is None:
            fail(f"no pull request #{pr} on this repo", EXIT_NO_PR)
        nodes.extend(conn.get("nodes") or [])
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            break
        cursor = page.get("endCursor")
    return nodes, head


def comments_of(thread):
    return [c for c in (thread.get("comments") or {}).get("nodes") or [] if c]


def author_of(comment):
    return (comment.get("author") or {}).get("login")


def by_bot(comment):
    return author_of(comment) in BOT_LOGINS


def outdated_by_base(comments, head):
    """True when the thread was posted on the current head and is outdated anyway.

    No new commit can have moved the code under it, so GitHub re-anchored it
    because the base branch changed, and the finding is still unanswered work.
    """
    reviewed = (comments[0].get("originalCommit") or {}).get("oid")
    return bool(head) and reviewed == head


def skip_reason(thread, comments, head=None):
    if not comments:
        return "empty"
    if not by_bot(comments[0]):
        return "not-coderabbit"
    if thread.get("isResolved"):
        return "resolved"
    if thread.get("isOutdated") and not outdated_by_base(comments, head):
        return "outdated"
    for c in comments[1:]:
        if SKILL_MARKER in (c.get("body") or "") or not by_bot(c):
            return "answered"
    return None


def build(thread, comments):
    root = comments[0]
    raw = "\n\n".join(c.get("body") or "" for c in comments if by_bot(c))
    return {
        "thread": thread.get("id"),
        "reply_to": root.get("databaseId"),
        "path": thread.get("path") or root.get("path") or "(no path)",
        "line": thread.get("line")
        or thread.get("originalLine")
        or root.get("line")
        or root.get("originalLine"),
        "severity": severity_of(raw),
        "outdated": bool(thread.get("isOutdated")),
        "body": cap_text(strip_noise(raw), BODY_CAP),
        "diff_hunk": cap_lines(root.get("diffHunk") or "", DIFF_CAP),
    }


def fetch_pr(pr):
    """Title, description, reviews and conversation comments, empty if unreadable.

    A PR whose metadata cannot be read is not fatal: the threads are the work, and
    they came from a query that already succeeded.
    """
    data, err = gh_json(["pr", "view", str(pr), "--json", "title,body,reviews,comments"])
    return data if not err and data else {}


def bot_review_bodies(data):
    return [
        r.get("body") or ""
        for r in data.get("reviews") or []
        if by_bot(r) and (r.get("body") or "").strip()
    ]


def walkthrough(data):
    bodies = bot_review_bodies(data)
    latest = strip_noise(bodies[-1]) if bodies else ""
    return {
        "title": data.get("title") or "",
        "body": cap_text(strip_noise(data.get("body") or ""), WALKTHROUGH_CAP),
        "walkthrough": cap_text(latest, WALKTHROUGH_CAP),
    }


def details_spans(text):
    spans = []
    opened = []
    for m in DETAILS_TAG_RE.finditer(text):
        if not m.group(0).startswith("</"):
            opened.append(m.start())
        elif opened:
            spans.append((opened.pop(), m.end()))
    return spans


def parse_finding(finding_id, block):
    summary = SUMMARY_RE.search(block)
    summary_html = summary.group(0) if summary else ""
    inner = block[summary.end():] if summary else block
    parts = [p.strip() for p in TAG_RE.sub("", summary_html).split(SUMMARY_SEPARATOR)]
    has_level = len(parts) >= 3
    location = LOCATION_RE.search(inner) or SUMMARY_LOCATION_RE.search(summary_html)
    return {
        "id": finding_id,
        "path": location.group(1) if location else "(no path)",
        "lines": location.group(2) if location else None,
        "severity": "outside-diff",
        "level": parts[0].lower() if has_level else "",
        "title": parts[1] if has_level else parts[0],
        "body": cap_text(strip_noise(inner), BODY_CAP),
    }


def parse_grouped_finding(finding_id, item):
    divs = DIV_RE.findall(item)
    title_div = next((d for d in divs if STRONG_RE.search(d)), "")
    meta = next((d for d in divs if SUMMARY_SEPARATOR in d), "")
    rest = item
    for used in (title_div, meta):
        if used:
            rest = rest.replace(used, "", 1)
    path = CODE_TAG_RE.search(meta)
    lines = LINE_RANGE_RE.search(meta)
    parts = [TAG_RE.sub("", p).strip().lower() for p in meta.split(SUMMARY_SEPARATOR)]
    title = STRONG_RE.search(title_div)
    body = CODE_TAG_RE.sub(lambda m: f"`{m.group(1)}`", rest)
    body = DIV_CLOSE_RE.sub("\n\n", body)
    body = LAYOUT_TAG_RE.sub("", body)
    return {
        "id": finding_id,
        "path": TAG_RE.sub("", path.group(1)).strip() if path else "(no path)",
        "lines": "-".join(g for g in lines.groups() if g) if lines else None,
        "severity": "outside-diff",
        "level": next((p for p in parts if p in LEVELS), ""),
        "title": TAG_RE.sub("", title.group(1)).strip() if title else "",
        "body": cap_text(strip_noise(body), BODY_CAP),
    }


def grouped_outside_findings(text):
    found = []
    for start, end in details_spans(text):
        block = text[start:end]
        summary = SUMMARY_RE.search(block)
        if not summary or not OUTSIDE_BADGE_RE.search(summary.group(0)):
            continue
        items = block[summary.end():]
        cursor = 0
        for m in FINDING_ID_RE.finditer(items):
            opened = [li.end() for li in LIST_ITEM_RE.finditer(items, cursor, m.start())]
            found.append(parse_grouped_finding(m.group(1), items[opened[-1] if opened else cursor:m.start()]))
            cursor = m.end()
    return found


def outside_findings(review_body):
    text = QUOTE_PREFIX_RE.sub("", review_body)
    spans = details_spans(text)
    found = []
    for m in FINDING_ID_RE.finditer(text):
        enclosing = [span for span in spans if span[0] < m.start() < span[1]]
        if not enclosing:
            continue
        start, end = max(enclosing)
        headings = SECTION_RE.findall(text, 0, start)
        if headings and "outside diff" in headings[-1].lower():
            found.append(parse_finding(m.group(1), text[start:end]))
    return found + grouped_outside_findings(text)


def collect_outside(data, skipped):
    handled = {
        finding_id
        for c in data.get("comments") or []
        for finding_id in HANDLED_OUTSIDE_RE.findall(c.get("body") or "")
    }
    seen = set()
    kept = []
    for body in bot_review_bodies(data):
        for finding in outside_findings(body):
            if finding["id"] in seen:
                continue
            seen.add(finding["id"])
            if finding["id"] in handled:
                skipped["outside-answered"] = skipped.get("outside-answered", 0) + 1
            else:
                kept.append(finding)
    return kept


def group_by_path(threads):
    grouped = {}
    for t in threads:
        grouped.setdefault(t["path"], []).append(t)
    for items in grouped.values():
        items.sort(key=lambda t: (t["line"] is None, t["line"] or 0))
    return {path: grouped[path] for path in sorted(grouped)}


def indented(text):
    return [f"  {ln}" if ln.strip() else "" for ln in text.splitlines()]


def render(model):
    out = []
    pr = model["pr"]

    def section(title, body=None):
        if out:
            out.append("")
        out.append(f"== {title} ==")
        if body:
            out.append(body)

    section("pr")
    out.append(f"repo: {model['repo']}")
    out.append(f"number: {pr['number']}")
    out.append(f"title: {pr['title']}")
    if pr["body"]:
        section("pr description", pr["body"])
    if pr["walkthrough"]:
        section("coderabbit walkthrough (context only, do not triage as tasks)", pr["walkthrough"])

    section("skipped")
    if model["skipped"]:
        for reason in sorted(model["skipped"]):
            out.append(f"{reason}: {model['skipped'][reason]}")
    else:
        out.append("none")

    total = sum(len(v) for v in model["threads"].values())
    section(f"open threads: {total}")
    if not total:
        out.append(f"No open CodeRabbit threads on PR #{pr['number']}.")

    n = 0
    for path, items in model["threads"].items():
        out.append("")
        out.append(f"--- {path} ---")
        for t in items:
            n += 1
            line = t["line"] if t["line"] is not None else "?"
            out.append("")
            outdated = " outdated=base-change" if t["outdated"] else ""
            out.append(
                f"[{n}] {path}:{line} severity={t['severity']}{outdated} "
                f"thread={t['thread']} reply-to={t['reply_to']}"
            )
            out.append("body:")
            out.extend(indented(t["body"]))
            if t["diff_hunk"]:
                out.append("diff:")
                out.extend(indented(t["diff_hunk"]))

    outside = model["outside"]
    section(f"outside-diff findings: {len(outside)} (no thread, answered by one PR comment)")
    for i, f in enumerate(outside, 1):
        lines = f["lines"] or "?"
        out.append("")
        out.append(
            f"[O{i}] {f['path']}:{lines} severity={f['severity']} "
            f"level={f['level'] or '?'} id={f['id']}"
        )
        out.append(f"title: {f['title']}")
        out.append("body:")
        out.extend(indented(f["body"]))

    if not total and not outside:
        out.append("")
        out.append(f"Nothing to triage on PR #{pr['number']}.")
    return "\n".join(out) + "\n"


class Parser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error, which is the no-remote code here."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"context.py: {message}\n")


def main():
    parser = Parser(prog="context.py", description=__doc__.splitlines()[0])
    parser.add_argument(
        "pr", nargs="?", type=int, help="PR number; defaults to the current branch's PR"
    )
    parser.add_argument("--json", action="store_true", help="emit the model as JSON")
    args = parser.parse_args()

    repo = resolve_repo()
    owner, _, name = repo.partition("/")
    pr = resolve_pr(args.pr)

    skipped = {}
    kept = []
    threads, head = fetch_threads(owner, name, pr)
    for thread in threads:
        comments = comments_of(thread)
        reason = skip_reason(thread, comments, head)
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
        else:
            kept.append(build(thread, comments))

    data = fetch_pr(pr)
    outside = collect_outside(data, skipped)
    model = {
        "repo": repo,
        "pr": {"number": pr, **walkthrough(data)},
        "skipped": skipped,
        "threads": group_by_path(kept),
        "outside": outside,
    }

    if args.json:
        print(json.dumps(model, indent=2))
    else:
        print(render(model), end="")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
