"""misfires.py clusters recurring tool failures from both transcript formats."""

import importlib.util
import json
import os
import time
from itertools import count
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "misfires.py"
IDS = count()


def load():
    spec = importlib.util.spec_from_file_location("setup_review_misfires", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def misfires():
    return load()


def claude_failure(name, arguments, text):
    call_id = f"toolu_{next(IDS)}"
    return [
        {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": call_id, "name": name, "input": arguments}]}},
        {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id, "is_error": True, "content": text}]}},
    ]


def pi_failure(name, arguments, text):
    call_id = f"call_{next(IDS)}"
    return [
        {"type": "message", "message": {"role": "assistant", "content": [
            {"type": "toolCall", "id": call_id, "name": name, "arguments": arguments}]}},
        {"type": "message", "message": {"role": "toolResult", "toolCallId": call_id, "toolName": name,
                                        "isError": True, "content": [{"type": "text", "text": text}]}},
    ]


def write_transcript(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
    return path


GATE = "PreToolUse:Bash hook error: [~/.claude/hooks/git-skill-gate.sh]: Direct `git commit` is blocked."


def run(misfires, tmp_path, *extra):
    claude, pi = tmp_path / "claude", tmp_path / "pi"
    claude.mkdir(exist_ok=True)
    pi.mkdir(exist_ok=True)
    return misfires.main(["--json", "--claude-projects", str(claude), "--pi-sessions", str(pi), *extra])


def report(misfires, tmp_path, capsys, *extra):
    assert run(misfires, tmp_path, *extra) == 0
    return json.loads(capsys.readouterr().out)


def test_a_hook_denial_in_two_sessions_is_one_cluster(misfires, tmp_path, capsys):
    for session in ("a", "b"):
        write_transcript(tmp_path / "claude" / "proj" / f"{session}.jsonl",
                         claude_failure("Bash", {"command": "git commit -m x"}, GATE))
    clusters = report(misfires, tmp_path, capsys)["clusters"]
    assert [(c["kind"], c["sessions"], c["count"]) for c in clusters] == [("hook", 2, 2)]
    assert clusters[0]["signature"].startswith("git-skill-gate: Direct")


def test_a_failure_in_one_session_only_is_a_loop_not_a_cluster(misfires, tmp_path, capsys):
    write_transcript(tmp_path / "claude" / "proj" / "a.jsonl",
                     claude_failure("Bash", {"command": "git commit"}, GATE) * 5)
    assert report(misfires, tmp_path, capsys)["clusters"] == []


def test_a_subagent_transcript_counts_as_its_parent_session(misfires, tmp_path, capsys):
    entries = claude_failure("Bash", {"command": "git commit"}, GATE)
    write_transcript(tmp_path / "claude" / "proj" / "s1.jsonl", entries)
    write_transcript(tmp_path / "claude" / "proj" / "s1" / "subagents" / "agent-1.jsonl", entries)
    assert report(misfires, tmp_path, capsys)["clusters"] == []


def test_paths_and_numbers_do_not_split_a_cluster(misfires, tmp_path, capsys):
    home = str(Path.home())
    for session, path in (("a", f"{home}/one/x.py"), ("b", "/tmp/two/y.py")):
        text = f"File does not exist. Note: your current working directory is {path}"
        write_transcript(tmp_path / "claude" / "proj" / f"{session}.jsonl",
                         claude_failure("Read", {"file_path": path}, text))
    clusters = report(misfires, tmp_path, capsys)["clusters"]
    assert len(clusters) == 1 and clusters[0]["kind"] == "tool-contract"


def test_plain_exits_are_left_out_unless_asked(misfires, tmp_path, capsys):
    for session in ("a", "b"):
        write_transcript(tmp_path / "claude" / "proj" / f"{session}.jsonl",
                         claude_failure("Bash", {"command": "npm test -- --watch"}, "Exit code 1\nFAIL"))
    assert report(misfires, tmp_path, capsys)["clusters"] == []
    clusters = report(misfires, tmp_path, capsys, "--include-exit")["clusters"]
    assert [(c["kind"], c["signature"]) for c in clusters] == [("exit", "Bash npm test")]


def test_classifier_denials_are_keyed_by_category_and_call(misfires, tmp_path, capsys):
    text = "Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Undermining Oversight]. Go on."
    for session in ("a", "b"):
        write_transcript(tmp_path / "claude" / "proj" / f"{session}.jsonl",
                         claude_failure("Bash", {"command": "git push --no-verify"}, text))
    clusters = report(misfires, tmp_path, capsys)["clusters"]
    assert [(c["kind"], c["signature"]) for c in clusters] == [("classifier", "Undermining Oversight: Bash git push")]


def test_pi_gate_messages_and_harnesses_are_counted(misfires, tmp_path, capsys):
    text = "cli-egress-gate: command contains a gated CLI invoked through a wrapper"
    for session in ("a", "b"):
        write_transcript(tmp_path / "pi" / "--proj--" / f"{session}.jsonl",
                         pi_failure("bash", {"command": "bash -c 'gh api x'"}, text))
    write_transcript(tmp_path / "claude" / "proj" / "c.jsonl",
                     claude_failure("Bash", {"command": "bash -c 'gh api x'"}, text))
    clusters = report(misfires, tmp_path, capsys)["clusters"]
    assert len(clusters) == 1
    assert clusters[0]["kind"] == "hook" and clusters[0]["harnesses"] == {"pi": 2, "claude": 1}


def test_transcripts_older_than_the_window_are_skipped(misfires, tmp_path, capsys):
    old = time.time() - 40 * 86400
    for session in ("a", "b"):
        path = write_transcript(tmp_path / "claude" / "proj" / f"{session}.jsonl",
                                claude_failure("Bash", {"command": "git commit"}, GATE))
        os.utime(path, (old, old))
    result = report(misfires, tmp_path, capsys)
    assert result["clusters"] == [] and result["scanned"] == {}
