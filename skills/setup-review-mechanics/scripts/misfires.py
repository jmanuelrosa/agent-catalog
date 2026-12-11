#!/usr/bin/env python3
"""Cluster the tool calls that fail the same way across Claude Code and Pi sessions.

A failure that recurs across sessions is friction the setup can remove at its source: an
instruction the agent never saw, a stale reference in a skill, a hook whose message does
not name the right route. One session failing fifty times is a loop, not a setup problem,
so clusters are ranked by how many transcripts they appear in.

Read-only: it prints a report and changes nothing.
"""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dotkit import ui

DEFAULT_DAYS = 30
DEFAULT_TOP = 15
DEFAULT_MIN_SESSIONS = 2
SIGNATURE_LENGTH = 100
SAMPLE_LENGTH = 160
SECONDS_PER_DAY = 86400

HOOK = "hook"
CLASSIFIER = "classifier"
DECLINED = "declined"
SANDBOX = "sandbox"
TOOL_CONTRACT = "tool-contract"
EXIT = "exit"
OTHER = "other"

HOOK_NAME = re.compile(r"hooks?/([A-Za-z0-9_.-]+?)(?:\.sh|\.py)?[\]:\s]|\b([a-z0-9]+(?:-[a-z0-9]+)*-gate)\b")
CLASSIFIER_REASON = re.compile(r"Reason: \[([^\]]+)\]")
PERMISSION_DENIED = "permission to use"
TAG = re.compile(r"<[^>]+>")
TOOL_CONTRACT_MARKERS = (
    "<tool_use_error>",
    "inputvalidationerror",
    "file has not been read yet",
    "file has been modified since read",
    "file does not exist",
    "is disabled for model invocation",
    "referenceerror",
    "syntax error",
    "still running when the code stopped",
)
SANDBOX_MARKERS = ("operation not permitted", "<sandbox_violations>", "sandbox: ")
DECLINED_MARKERS = ("doesn't want to proceed", "user rejected", "tool use was rejected")
EXIT_LINE = re.compile(r"^(shellerror: )?(command failed with )?exit code \d+", re.IGNORECASE)
HOME = re.compile(re.escape(str(Path.home())))
ABSOLUTE_PATH = re.compile(r"(?<![\w])~?/[^\s'\"`:,)\]]+")
NUMBERISH = re.compile(r"\b[0-9a-f]{6,}\b|\d+")
SPACES = re.compile(r"\s+")


def claude_projects():
    root = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(root).expanduser() if root else Path.home() / ".claude") / "projects"


def pi_sessions():
    configured = os.environ.get("PI_CODING_AGENT_SESSION_DIR")
    if configured:
        return Path(configured).expanduser()
    agent = os.environ.get("PI_CODING_AGENT_DIR")
    agent_dir = Path(agent).expanduser() if agent else Path.home() / ".pi" / "agent"
    try:
        setting = json.loads((agent_dir / "settings.json").read_text()).get("sessionDir")
    except (OSError, ValueError, AttributeError):
        setting = None
    if isinstance(setting, str) and Path(setting).expanduser().is_absolute():
        return Path(setting).expanduser()
    return agent_dir / "sessions"


def session_key(root, path):
    """A subagent transcript belongs to the session that spawned it, so it is not counted twice."""
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return path.parent.name, path.stem
    project = parts[0] if len(parts) > 1 else path.parent.name
    session = parts[1] if len(parts) > 2 else path.stem
    return project, session


def recent_transcripts(root, since):
    if not root.is_dir():
        return []
    found = []
    for path in root.rglob("*.jsonl"):
        try:
            if path.stat().st_mtime >= since:
                found.append(path)
        except OSError:
            continue
    return sorted(found)


def json_lines(path):
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                yield entry


def content_blocks(message):
    content = message.get("content") if isinstance(message, dict) else None
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content
                         if isinstance(block, dict) and isinstance(block.get("text"), str))
    return ""


def call_head(name, arguments):
    """The tool and the first two words of its command, which is what a repeat shares."""
    command = arguments.get("command") or arguments.get("code") if isinstance(arguments, dict) else None
    if not isinstance(command, str):
        return name or "?"
    words = [word for word in command.split() if "=" not in word.split("/")[0]][:2]
    return " ".join([name or "?", *words])


def claude_failures(path):
    """`(tool, arguments, text)` for every tool result Claude Code marked as an error."""
    calls = {}
    for entry in json_lines(path):
        for block in content_blocks(entry.get("message")):
            if block.get("type") == "tool_use":
                calls[block.get("id")] = (block.get("name"), block.get("input") or {})
            elif block.get("type") == "tool_result" and block.get("is_error"):
                name, arguments = calls.get(block.get("tool_use_id"), (None, {}))
                yield name, arguments, result_text(block.get("content"))


def pi_failures(path):
    calls = {}
    for entry in json_lines(path):
        message = entry.get("message")
        if entry.get("type") != "message" or not isinstance(message, dict):
            continue
        if message.get("role") == "assistant":
            for block in content_blocks(message):
                if block.get("type") == "toolCall":
                    calls[block.get("id")] = (block.get("name"), block.get("arguments") or {})
        elif message.get("role") == "toolResult" and message.get("isError") is True:
            name, arguments = calls.get(message.get("toolCallId"), (message.get("toolName"), {}))
            yield name, arguments, result_text(message.get("content"))


def first_line(text):
    for line in TAG.sub(" ", text).splitlines():
        if line.strip():
            return line.strip()
    return ""


def normalise(line):
    line = HOME.sub("~", line)
    line = ABSOLUTE_PATH.sub("<path>", line)
    line = NUMBERISH.sub("N", line)
    return SPACES.sub(" ", line)[:SIGNATURE_LENGTH]


def classify(name, arguments, text):
    """`(kind, signature)`; generic messages are keyed by the call, specific ones by the message."""
    lowered = text.lower()
    hook = HOOK_NAME.search(first_line(text))
    if hook:
        message = text.split(hook.group(0), 1)[-1].lstrip(" .:]")
        return HOOK, f"{hook.group(1) or hook.group(2)}: {normalise(first_line(message))}"
    if "classifier" in lowered:
        reason = CLASSIFIER_REASON.search(text)
        return CLASSIFIER, f"{reason.group(1) if reason else 'no verdict'}: {normalise(call_head(name, arguments))}"
    if PERMISSION_DENIED in lowered or any(marker in lowered for marker in DECLINED_MARKERS):
        return DECLINED, normalise(call_head(name, arguments))
    if any(marker in lowered for marker in TOOL_CONTRACT_MARKERS):
        return TOOL_CONTRACT, f"{name or '?'}: {normalise(first_line(text))}"
    if any(marker in lowered for marker in SANDBOX_MARKERS):
        return SANDBOX, normalise(call_head(name, arguments))
    if first_line(text) == "Interrupted":
        return DECLINED, normalise(call_head(name, arguments))
    # A shell result with no recognised message is the command's own output, so the call
    # is the only stable key; Pi reports a non-zero exit with no "Exit code" line at all.
    if EXIT_LINE.match(first_line(text)) or (name or "").lower() == "bash":
        return EXIT, normalise(call_head(name, arguments))
    return OTHER, f"{name or '?'}: {normalise(first_line(text))}"


def cluster(sources, include_exit):
    clusters = defaultdict(lambda: {"count": 0, "transcripts": set(), "projects": set(),
                                    "harnesses": Counter(), "sample": None})
    scanned, failures = Counter(), 0
    readers = {"claude": claude_failures, "pi": pi_failures}
    for harness, (root, paths) in sources.items():
        for path in paths:
            scanned[harness] += 1
            for name, arguments, text in readers[harness](path):
                failures += 1
                kind, signature = classify(name, arguments, text)
                if kind == EXIT and not include_exit:
                    continue
                entry = clusters[(kind, signature)]
                entry["count"] += 1
                project, session = session_key(root, path)
                entry["transcripts"].add((harness, project, session))
                entry["projects"].add(project)
                entry["harnesses"][harness] += 1
                if entry["sample"] is None:
                    entry["sample"] = {"transcript": str(path),
                                       "text": SPACES.sub(" ", text.strip())[:SAMPLE_LENGTH]}
    return clusters, scanned, failures


def rank(clusters, min_sessions, top):
    ranked = sorted(clusters.items(),
                    key=lambda item: (len(item[1]["transcripts"]), item[1]["count"]), reverse=True)
    out = []
    for (kind, signature), entry in ranked:
        if len(entry["transcripts"]) < min_sessions:
            continue
        out.append({"rank": len(out) + 1, "kind": kind, "signature": signature,
                    "count": entry["count"], "sessions": len(entry["transcripts"]),
                    "projects": sorted(entry["projects"]), "harnesses": dict(entry["harnesses"]),
                    "sample": entry["sample"]})
        if len(out) == top:
            break
    return out


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help=f"read transcripts modified in the last N days (default {DEFAULT_DAYS})")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP,
                        help=f"how many clusters to rank (default {DEFAULT_TOP})")
    parser.add_argument("--min-sessions", type=int, default=DEFAULT_MIN_SESSIONS,
                        help=f"drop clusters seen in fewer transcripts (default {DEFAULT_MIN_SESSIONS})")
    parser.add_argument("--include-exit", action="store_true",
                        help="also cluster plain non-zero exits, which are mostly expected test and lint failures")
    parser.add_argument("--claude-projects", type=Path, default=None,
                        help="Claude Code transcript root (default $CLAUDE_CONFIG_DIR/projects)")
    parser.add_argument("--pi-sessions", type=Path, default=None,
                        help="Pi session root (default the configured Pi session directory)")
    return parser.parse_args(argv)


def report(result):
    ui.title("🔁 Recurring misfires")
    for cluster_ in result["clusters"]:
        ui.item(f"{cluster_['rank']:>2}. [{cluster_['kind']}] {cluster_['signature']}  "
                f"×{cluster_['count']} in {cluster_['sessions']} sessions")
    if not result["clusters"]:
        ui.ok("No failure recurs across sessions")
    scanned = result["scanned"]
    ui.done(f"{len(result['clusters'])} clusters from {result['failures']} failed calls in "
            f"{scanned.get('claude', 0)} Claude and {scanned.get('pi', 0)} Pi transcripts "
            f"over {result['days']} days")


def main(argv=None):
    args = parse_args(argv)
    since = time.time() - args.days * SECONDS_PER_DAY
    roots = {"claude": args.claude_projects or claude_projects(),
             "pi": args.pi_sessions or pi_sessions()}
    sources = {harness: (root, recent_transcripts(root, since)) for harness, root in roots.items()}
    clusters, scanned, failures = cluster(sources, args.include_exit)
    result = {
        "days": args.days,
        "scanned": dict(scanned),
        "failures": failures,
        "thresholds": {"min_sessions": args.min_sessions, "top": args.top,
                       "include_exit": args.include_exit},
        "clusters": rank(clusters, args.min_sessions, args.top),
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        report(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
