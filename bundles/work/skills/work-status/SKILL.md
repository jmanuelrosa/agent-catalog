---
name: work-status
description: Show where a piece of work stands - derives an overview from the frontmatter of its local documents (RFC, specs, tickets, subtasks, review rounds) and names the next step for each open thread. Read-only. Use when the user asks where they are, what is open, what is next, or wants to resume work in a fresh session.
argument-hint: "[<work-id>]"
disable-model-invocation: true
---

# Work status

A derived view.
It writes nothing, so it is safe to run at any time and from any session.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).

## Steps

1. Resolve the root. With a work id, show that work. Without one, list every open work under the root (every directory whose name does not start with a dot) with its title, status and what it imported, and stop there.
2. Read frontmatter and `Next` sections only; do not load document bodies or logs. Read at the source with a search for the frontmatter keys rather than opening every file.
3. Print, in this order and nothing else:
   - **Work:** id, title, status, path, and the tracker with its project when it has one.
   - **RFC:** status, count of open questions.
   - **Specs:** one line each: id, title, status, and its next step from the conventions' `Next` table.
   - **Tickets:** one line each: id, title, status, wave, blocked-by, branch, PR (from the `pr` field; for a repo whose `pr` is empty and whose branch is set, the open PR of that branch, read now with `gh pr list --head <branch>` or `glab mr list --source-branch <branch>` and shown as `unrecorded`, because `/to-review` is what records it), its `external-key` when it has one, the `Started` and `In review` times from `tickets/INDEX.md`, and the latest review round with its status. Open the status with its colour from the conventions, worked out now rather than read from the index, and give its next step the same way from the conventions' `Next` table, `/close-ticket` for one that has landed. Show it as `in-review (merged)` for a ticket that has landed through its PRs but is not `done` yet: it waits for `/close-ticket`. Add `evidence stale` when `../to-build/scripts/tree-fingerprint.sh <worktree>`, run by absolute path, no longer matches the ticket's `checked` field: the code changed after its criteria were checked.
   - **Open threads:** every document whose status is not final, with its `Next` line.
   - **Suggested next step:** the single most useful skill to run now, and on what. When two or more tickets are ready, as the conventions define it, list every one of them instead, with how many tickets are already in flight and the start commands the conventions give.

## Rules

- Report what the files say. If a status looks stale (a ticket `in-progress` whose subtasks are all `done`), say so as an observation; do not fix it. The same goes for a row of `tickets/INDEX.md` that disagrees with its ticket's frontmatter, which wins; `🟣 ready` and `🔴 blocked` both stand for `todo`, and one that is out of date is reported the same way, as is a `Next` cell that differs from the step worked out now.
- Jira is not read or written. A key still `pending` is reported as an observation, with the skill that retries it: `/to-tickets` for a ticket, `/to-build` for a subtask.
- A missing level is normal, not an error: a work that started at a ticket has no RFC.
