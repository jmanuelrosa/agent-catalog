---
name: archive-work
description: Archive a whole piece of work - marks done the merged tickets that pass the close-ticket checks, then moves its whole local work directory to the archive root after the user confirms, so the decisions, rulings and sources stay searchable. Never deletes. Use when the user says a work is finished, wants to close or archive it, or wants to bring an archived one back. For a single ticket, use close-ticket.
argument-hint: "<work-id> [restore]"
disable-model-invocation: true
---

# Archive work

The work directory is the memory of why things were decided, so closing a work moves it, it does not delete it.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).

## Archive

1. Resolve the work directory. A work id is required; never archive "the only open one" by inference.
2. Show what is still open: tickets neither `done` nor landed (as the conventions define it), specs not `accepted` or `superseded`, review rounds not `fixed`, open questions, and, when the work's `tracker` is Jira, keys still `pending`. For each landed ticket that is not `done`, run [the checks of `close-ticket`](../close-ticket/SKILL.md) and show the ones that fail, with what is open. Open items do not block the archive, but the user sees them first.
3. List the work's worktrees still present: for each repo of the work, the entries of `git -C <checkout> worktree list` under `.worktrees/<work-id>-`, with their branch. A cleanup hook removes them once their branch lands; otherwise give the user `git worktree remove <path>` for each. Never remove one from this session.
4. Ask for confirmation, naming the source and destination paths.
5. Close every ticket that passed all of those checks, as `close-ticket` does, in Jira too when the work has a tracker. Any other ticket keeps its status, and its Jira issue is left as it is: list those issues for the user.
6. Set `status: accepted` in `work.md` (or `superseded` if the user says the work was abandoned), add a `closed` date and one line on the outcome in the user's words.
7. Move `<root>/<work-id>/` to `<root>/.archive/<work-id>/`. If the destination exists, stop and ask; never merge or overwrite.

## Restore

With `restore`, move the directory back from the archive to the work root, after the same confirmation, and set `status: draft` in `work.md`.

## Rules

- Never delete a work directory, in either root, even when asked to "clean up". Tell the user the path and let them remove it themselves.
- Nothing in the repository is touched: no branch is deleted, no PR is closed.
