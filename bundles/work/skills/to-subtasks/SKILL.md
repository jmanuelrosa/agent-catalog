---
name: to-subtasks
description: Split one ticket into small subtasks - reads the ticket and the code it touches, writes a subtask list where each subtask has one repo, one owning staff-engineer seat, the files it owns and a check for done, then stops for the user's approval. Writes no code. Use when the user wants to break down, plan or split a ticket before building it.
argument-hint: "<work-id> T-<nnn>"
disable-model-invocation: true
---

# To subtasks

A ticket usually hides several changes, sometimes in several repos.
This skill makes them explicit and gives each one an owner; `/to-build` runs them.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).
Every question here follows the conventions' [how to ask](../lets-work/references/conventions.md#how-to-ask).

## Resume

Read `ticket.md`, the specs it cites, and `subtasks.md` if it exists.
An `approved` subtask list is not rewritten; changes to it are proposed and logged in `ticket.log.md`.
An order it states that is missing from `blocked-by` is not a change to it: [record it](#record-an-order) without redoing the plan.

## Steps

1. **Read the code first.** Send a read-only search agent into each repo of the ticket to locate the files, patterns and tests the change touches. Save what matters as `SRC-T<nnn>-<nn>` entries in the ticket's own `sources.md` (paths, commit hash, what was learned) before planning.
2. **Check the neighbours.** Read the `touches` of every other ticket that has not landed, as the conventions define it, including those that wait for another ticket. A file this ticket's subtasks would own that one of them also touches is a question for the user before anything is written: order the two tickets, narrow one of them, or accept the merge conflict. An order the user chooses is a dependency, so [record it](#record-an-order) as soon as it is answered. An order already recorded in a log or a neighbour's `subtasks.md` that names this ticket, and is missing from `blocked-by`, is recorded the same way without asking again. Correct this ticket's `touches` when the code showed it wrong.
3. **Inventory the seats.** List the staff-engineer agents actually installed (project and user agent directories). Only an installed seat can own a subtask.
4. **Cut the subtasks.** Each subtask is one repo, one seat, and small enough to verify alone. Route by what the subtask changes: tests to qa, migrations and schema to database, pipelines and containers to platform, infrastructure as code to cloud, alerts and SLOs to sre, design tokens and shared components to design, build tooling to dx, and the application slice to frontend or backend, which also cover a slice whose specialist is not installed.
5. **Tests first.** For every criterion verified by a test, the first subtask covering it writes that test, as its own subtask owned by the qa seat when one is installed, otherwise by the seat that implements the criterion. Its `Done when` is the test running and failing for the missing behaviour, and its `Locks` lists the test files. The subtasks that implement the criterion `Depends on` it and never own those files.
6. **One owner per file.** If two subtasks need the same file, merge them or order them with `Depends on`.
7. **Mark what can run in parallel.** Two subtasks can run at the same time when neither reaches the other through `Depends on`, directly or through others. Mark a subtask `Independent: yes` when it is safe beside every such subtask, and `no` otherwise:
   - it owns none of their files, and its `Done when` writes none of them;
   - it does not create or change, in code, a contract one of them reads (a type, schema, route, exported API or generated client); reading or testing a contract that `subtasks.md`, a spec or a landed ticket already states is fine;
   - its `Done when` does not compete with theirs for one stateful resource of the worktree: a test database its suite resets, a fixed port, a lockfile, generated output, a migration run.

   Decide it per subtask from what it owns and runs, never as a blanket `no`. Test-first subtasks of one repo that add cases to different files and run isolated suites are the usual `yes`.
8. **Tie every subtask to the ticket.** Each subtask names the acceptance criteria it covers, and every criterion is covered by at least one subtask. A subtask that covers none is either missing a criterion or out of scope; say which.
9. **Write `subtasks.md`** from `../lets-work/references/templates/subtasks.md` with `status: draft`, subtasks numbered `T-<nnn>.1` onward in execution order, each with a `Done when` the seat can run. Each subtask gets one row in the table at the top (its id linked to its section as the conventions give it, a title of about six words, its repo, seat and dependencies, `⚪ todo`, empty times) and one section below it with the full title.
10. **Stop.** Show the list, the criteria coverage and the order, with the subtasks that will run together grouped into batches. When the work's `tracker` is Jira with `subtasks: yes`, say how many sub-tasks approving will create, and under which issue. Then ask whether to approve the list as shown, with any change you see as the other options; a change is applied to the draft and the list asked about again. On approval set `status: approved` with the date, and the ticket's `Next` cell in `tickets/INDEX.md` by an edit of that line alone: `/to-build` when the ticket is ready, or still `waits` and the ids when a ticket in its `blocked-by` has not landed. Write no code and dispatch no seat.
11. **Mirror to Jira**, only when step 10 announced it, as [`tracker.md`](../lets-work/references/tracker.md) gives it: set every `Key` to `pending`, then create one sub-task per row in order, writing each key as it returns. A ticket with no Jira key of its own has nothing to hang them on: when it is `pending`, create it first; when it is empty, leave every `Key` empty and point to `/to-tickets <work-id> T-<nnn>`.

## Record an order

An order between two tickets lives in the `blocked-by` of the one that waits; a log entry or an `Order` line in `subtasks.md` only explains it.

1. Log the decision in this ticket's `ticket.log.md`.
2. Add the id of the ticket that lands first to the `blocked-by` of the ticket that waits, whether that is this ticket or the neighbour. Keep the ids already there, and stop and ask when the addition would make a cycle.
3. In the same step, update the waiting ticket's row of `tickets/INDEX.md`: `Blocked by`, and the `Status` and `Next` cells worked out again as the conventions give them.

A neighbour that is already in flight is not edited: tell the user it started out of order, and what that puts at risk.

## Rules

- If the ticket is too vague to split (a criterion with no method, a behaviour the spec leaves open), stop and send the user back to `/to-tickets` or `/to-specs`; do not plan around a gap.
- A design choice the ticket does not settle is a question for the user, logged in `ticket.log.md`, not a decision hidden in a subtask.
- A change to an approved list reaches its sub-tasks too: a new row is created, a dropped one is asked about.
- If the split shows the ticket is really two tickets, say so before writing subtasks.

## Finish

State the number of subtasks, the seats involved, the repos touched and any Jira sub-tasks created or still `pending`, and point to `/to-build <work-id> T-<nnn>`, or name the tickets it waits for when it is not ready. List any other ticket whose `blocked-by` changed.
