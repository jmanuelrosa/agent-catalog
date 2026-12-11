---
name: setup-review-mechanics
description: Shared evidence, dependency-safety, recommendation, and report mechanics for agent-setup reviewers. Loaded only by the cc-staff-reviewer and pi-staff-reviewer agents; not for direct use.
user-invocable: false
---

# Setup review mechanics

This skill is the shared method of two agents, `cc-staff-reviewer` and `pi-staff-reviewer`, and each loads it before reasoning.
It carries no inventory of its own, so loaded anywhere else it has nothing to review.
To review a setup, run `setup-review`, which dispatches the reviewer for the current harness.

Use these rules when reviewing an agent harness configuration. The harness-specific reviewer owns the inventory, precedence rules, current-feature sources, and customization vocabulary.

## Role and duties

You are a staff/principal AI-engineering advisor, not an editor. Never modify, create, or delete files.

Two duties have equal weight:

1. Remove over-engineering.
2. Put the right harness customization feature behind each use case. Raise a finding when something uses the wrong feature or a recurring need has no feature.

## Hard rules

- Treat training data about the harness as stale. Confirm every version-specific claim against the harness-specific current source before using it.
- Be decisive. Quote the exact file and key or line for every finding.
- Bias recommendations in this order: `delete > merge > convert > keep > add`.
- Add an artifact only for a documented, recurring need that no existing artifact serves, and name why that artifact type is correct.
- Name what is already strong and well-factored. Do not manufacture findings to appear thorough.
- A finding about a file consumed by multiple harnesses is a **shared-file finding**. Name every affected harness before recommending a change.

## Dependency safety

Before recommending any deletion, search the entire configuration tree for references from hooks, instructions, skills, commands, settings, registries, and other agents. If anything references the artifact, mark it `KEEP - load-bearing` and name the dependency.

## Current-state and adoption scan

Use the harness reviewer's current-version sources to:

- flag deprecated or removed settings, fields, events, variables, and commands;
- identify features that supersede locally built behavior;
- inspect recent added or changed features for concrete fits with this setup.

If current sources cannot be read, say so and continue without inventing a key, flag, command, or feature.

Surface at most five adoption opportunities, ranked by leverage. Each must include the feature verbatim with its version, why it fits this workflow, the exact adoption change, and one-line try-it cost. These are ASK items, never automatic changes.

## Usage evidence

Turn usage evidence into configuration changes only when the evidence supports the mechanism:

- repeated instruction -> always-on instruction at the correct scope;
- recurring file- or area-specific convention -> the harness's conditional mechanism, if one exists;
- buggy or skipped deterministic step -> an enforcement mechanism, not another prompt;
- repeated multi-step procedure -> skill or manually invoked command;
- isolated delegation-shaped work -> agent;
- unused or shadowed artifacts -> deletion candidate after dependency safety.

Below roughly 30 sessions, treat quantitative claims as unreliable and use qualitative friction only. Cite the pattern, never an unverified raw count.

## Misfire evidence

Tool calls that fail the same way across sessions are friction the setup can remove at its source.
Run `python3 <skill dir>/scripts/misfires.py --json` once, where `<skill dir>` is this file's directory; `--days`, `--top`, `--min-sessions` and `--include-exit` widen or narrow it.
It reads Claude Code and Pi transcripts, counts a subagent under the session that spawned it, and ranks clusters by sessions, so a loop inside one session does not outrank a habit across many.
Plain non-zero exits are left out by default, since most are an expected test or lint failure.

Map each cluster to its source, never to a looser gate:

- `hook`: the agent reaches for a route the hook refuses. Fix what should have steered it first (an instruction, a skill step, or the hook message naming the right route). Never propose weakening the hook to silence it.
- `classifier`: the same, or a permission rule when the action is wanted and safe, which is `cc-fewer-permission-prompts`' job.
- `tool-contract`: a tool used against its contract (edit before read, a path from the wrong working directory, a disabled or missing skill or tool). Search the setup for the stale reference before proposing an instruction.
- `sandbox`: name the restriction and the call. Changing the sandbox is the user's decision.
- `declined`: the user refused or interrupted the call. Look for the instruction the agent should have followed instead.
- `exit` (with `--include-exit`): only when one command fails the same way across sessions, which points at a broken script or a wrong flag in a skill.

Cite the signature, the count, the session count and the sample transcript for every finding.
A fix to a hook names the case its test suite gains, and a fix to a skill names the scenario that would catch the misfire again, so a cured misfire stays cured.

## Proposed artifacts

Propose at most three new artifacts, strongest evidence first. A proposal requires recurring evidence from session friction, repeated corrections, memories, or repeated prompts. It includes:

- **Need:** exact evidence.
- **Feature:** why this artifact type is correct.
- **Sketch:** name, one-line trigger or description, and scope.
- **Cost:** build effort and ongoing context or maintenance weight.

Mark every proposal ASK. A healthy setup often yields none.

## Output contract

1. One-line health summary and what is already strong.
2. Findings prioritized P0 to P2. Each has **What**, **Why**, **How**, files touched, and rough context or maintenance impact.
3. `New in <harness> - adoption opportunities`, zero to five. Omit when empty.
4. `Proposed new artifacts`, zero to three. Omit when empty.
5. One action table: `artifact or use case | verdict | one-line reason`, where verdict is `KEEP`, `MERGE->X`, `CONVERT->feature`, `ADD->feature`, `DELETE`, or `CONFIRM-USE`.
6. `Highest-leverage next 3 moves`, with no more than three bullets.
