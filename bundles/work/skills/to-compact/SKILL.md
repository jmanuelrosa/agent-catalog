---
name: to-compact
description: Compact a long session into its work directory instead of the chat - saves only the in-flight state the work documents do not hold yet (the step in progress, files touched, paths ruled out, decisions not logged, the next command) as one compact file beside the ticket or the work, and with `resume` rebuilds a cleared session from that file and the documents it names. Use when the context is getting heavy, before clearing a session, or right after clearing to pick the work back up.
argument-hint: "[resume] <work-id> [T-<nnn>] [focus of the next session]"
disable-model-invocation: true
---

# Work compact

A built-in compact summarises the whole conversation and keeps that summary in context, and what it drops is its own call.
This skill relies on the work documents already holding the decisions, so it saves only what is still in flight, the user clears the session, and `resume` rebuilds the context from disk.

First read `../lets-work/references/conventions.md` and `../handoff/SKILL.md` (siblings of this skill's base directory).
Apply the handoff skill's content rules: reference artifacts by path or id instead of copying them, redact secrets and personal data, name the skills the next session should call, and tailor the file to the focus the user passed.
Its destination does not apply: the compact goes in the work directory, never the OS temporary directory, because a cleared session finds the work by its id and by nothing else.

## Where the compact lives

1. **Scope**: the ticket named in the arguments; else the ticket in this session's worktree name (`<work-id>-<ticket-id>`); else the work itself.
2. **Path**: `tickets/T-<nnn>-<slug>/compact.md` for a ticket, `compact.md` at the work's top level otherwise.
3. **Shape**: `../lets-work/references/templates/compact.md`.

One file per scope, overwritten on every save: it is a snapshot of state, not a history, and two sessions on two tickets never write the same file.

## Save

1. Resolve the root, the work and the scope, and print them.
2. Read the frontmatter and `Next` sections of the scope's documents (`ticket.md`, `subtasks.md` and the latest review round for a ticket; `work.md`, `rfc.md`, `specs/INDEX.md` and `tickets/INDEX.md` for a work), so the compact repeats nothing they already say.
3. Collect from this conversation only what is not on disk:
   - **Doing**: the skill and the step in progress, with the subtask id when there is one.
   - **Repos**: for each worktree touched, its path, its short commit and its uncommitted files.
   - **In flight**: changes not yet recorded as a subtask result, and the last failing command with the line of its output that matters.
   - **Ruled out**: each approach tried or rejected, and why, so the next session does not try it again.
   - **Unrecorded decisions**: what the user decided in chat that no log holds yet, in their own words, with the log it belongs to and the skill that owns that log.
   - **Open questions**: what was asked and not answered.
   - **Preferences**: how the user asked to work in this session, when it should outlast the clear.
4. Write the compact. `Read first` lists only the documents the next session needs, by path, in reading order. `Next` is the exact command to run after resuming. Cite ids (`T-001.3`, `ticket.log D-04`, `SRC-07`) rather than copying what they say; a compact longer than a two-minute read is copying.
5. Show the compact to the user and ask what is missing or wrong. Write each correction to the file before going on.
6. Only once the user has confirmed it, finish with the two steps that are theirs: `/clear`, then `/to-compact resume <work-id> [T-<nnn>]`.

## Resume

1. Resolve the root, the work and the scope as in Save. With no compact at that path, say so, point to `/work-status <work-id>`, and stop.
2. Read the compact, then each document under `Read first`, in order. Read nothing else until the next step needs it.
3. Look for drift, and report it without reconciling it:
   - a repo whose `git -C <worktree> rev-parse --short HEAD` or `git -C <worktree> status --short` differs from what the compact recorded;
   - a document under `Read first` modified after the compact's `created` time;
   - a compact already `resumed`: the session that loaded it may have moved on without saving again.
4. Print the root, the work and the scope, then Doing, Ruled out, Unrecorded decisions (each with the skill that will log it), Open questions and Next.
5. Set `status: resumed` and the `resumed` time in the compact.
6. Stop. The user starts `Next`.

## Rules

- Write only the compact file. A decision belongs in the log of the skill that owns the document, so the compact carries it until that skill runs, and `resume` names it again.
- Clearing the session is the user's step. Never tell them to clear before they have confirmed the compact.
- Never write the compact, or any part of it, to the agent's own memory. The work directory is the only place it lives.
- No current-work pointer and no hook: `resume` takes the work id like every other skill of this bundle.
