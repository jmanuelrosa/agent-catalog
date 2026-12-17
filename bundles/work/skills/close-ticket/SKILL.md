---
name: close-ticket
description: Close one ticket of a work - checks that its subtasks are done, every acceptance criterion is ticked with evidence, at least one review round exists and all rounds are fixed, and its PRs are merged, then sets the ticket to done; when anything is still open it changes nothing, says what is missing and why, and names the next step. Use when the user wants to close, finish or mark a ticket as done, or asks whether a ticket can be closed. For the whole work, use archive-work.
argument-hint: "<work-id> T-<nnn>"
disable-model-invocation: true
---

# Close ticket

`done` is a claim that nothing is left, so it is read from the ticket's own record and the state of its PRs, never taken from the conversation.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).

## Preflight

1. A work id and a ticket are required. Without a ticket, list the work's landed tickets that are not `done` and ask which one.
2. A ticket already `done` is reported as such, and nothing else runs.

## The checks

Run all of them, even after one fails, so the user sees everything that is open at once.
A check that cannot be read (no network, a missing file) has failed, with that as its reason.

| Check | Passes when | Otherwise, next |
|---|---|---|
| **Status** | the ticket is `in-review` | `/to-tickets` for `imported`, `/to-subtasks` for `todo` with no approved list, `/to-build` for the rest |
| **Subtasks** | every row of the table in `subtasks.md` is `done`; a ticket with no `subtasks.md` passes, and the report says so | `/to-build` |
| **Criteria** | the ticket has at least one criterion, and each is ticked with evidence under it | `/to-build`, which checks them again; `/to-tickets` when a criterion's method cannot be carried out |
| **Evidence** | for each repo whose worktree still exists, `../to-build/scripts/tree-fingerprint.sh <worktree>`, run by absolute path, matches the ticket's `checked` field; a worktree already removed passes, and the report says it was not compared | `/to-build`, which checks the criteria against the current code |
| **Review** | `reviews/` holds at least one round, `self` or `external` | `/to-review` |
| **Rulings** | every round is `fixed`, every `defer` names a ticket that exists, and every `ask` has its answer in its `Outcome` or in a later round's item that cites it | `/to-triage`; `/to-triage ... comments` when the answer came in on the PR |
| **Landed** | the ticket has landed, as the conventions define it, read now rather than from the ticket | what the PR waits for: its failing checks, its missing approval, its conflicts, or the user's merge |

## Close

Only when every check passes:

1. Set the ticket to `done` in its frontmatter and its row of `tickets/INDEX.md` (`Status`, and `Next` to `none`).
2. Replace its `Next` section with `Closed on <YYYY-MM-DD>.`
3. Work out again which `todo` tickets of the work are ready, and correct the `Status` and `Next` cells of each row of `tickets/INDEX.md` that changed, one line at a time. Their `ticket.md` files are not touched.
4. When the work's `tracker` is Jira, catch up and move the issue, and any sub-task behind it, to the done status, as [`tracker.md`](../lets-work/references/tracker.md) gives it. A failure there does not reopen the ticket; report it.

Running the skill is the user's request to close, so it asks for no second confirmation.

## Keep it open

When any check fails, write nothing, in Jira either: the ticket keeps its status.
Print one line per failed check with the exact thing that is open and its id (`T-004.3` is `blocked`, `AC-2` has no evidence, `R2` is `triaged`, the PR URL waits for an approval), then the one step to take first, as a command the conventions' rule 9 shapes.
The first step is the one for the earliest failed check in the table, since the later ones usually depend on it.

## Rules

- Never tick a criterion, rule on an item, change a subtask or merge a PR to make a check pass. Each belongs to the skill named beside it, or to the user.
- No override: when the user wants the ticket closed with something open, name the skill that settles it (a criterion dropped with `/to-tickets`, an item deferred with `/to-triage`).
- Without a tracker in `work.md`, the external ticket is not touched. When `external-key` is set, remind the user that closing it there is their step.
- Entries under `## Regressions` in the ticket never hold it back; repeat them in the report.

## Finish

For a closed ticket, print the checks in one line each, then what comes next:

- **Unblocked now:** each ticket that turned `🟣 ready` with this close, or that none did.
- **Ready to run in parallel:** every ready ticket, those included, highest priority first, each with its start command from the conventions. Name any two whose `touches` overlap, say how many tickets are already in flight, and suggest how many to start within the conventions' limit.
- `/archive-work <work-id>` instead, when every ticket of the work is `done`.
