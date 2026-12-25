---
name: to-build
description: Build one ticket from its approved subtask list - builds each subtask, one at a time, itself or through its staff-engineer seat when the subtask needs one, records each result in the subtask list, holds test-first subtasks' tests locked, answers blockers from the work's own documents and parks the rest with a recommendation so the run keeps going, then has an independent checker verify every acceptance criterion and writes the evidence into the ticket. Leaves all changes uncommitted. Use when the user wants to implement, build, continue or resume a ticket whose subtasks are approved.
argument-hint: "<work-id> T-<nnn> [T-<nnn>.<n>]"
disable-model-invocation: true
---

# To build

Runs the plan that `/to-subtasks` wrote and the user approved.
It orchestrates and decides per subtask who writes the code: a seat when the subtask needs one, otherwise this session.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).
Every question here follows the conventions' [how to ask](../lets-work/references/conventions.md#how-to-ask).

## Preflight

1. Read `ticket.md` and `subtasks.md`. If `subtasks.md` is missing or not `approved`, stop and point to `/to-subtasks`. If the ticket is still `todo` and a ticket in its `blocked-by` has not [landed](../lets-work/references/conventions.md#parallel-tickets), stop before changing anything and name the ones it waits for. An order recorded only in `subtasks.md` or a log counts too: name it, and say that `blocked-by` is missing it and `/to-subtasks` records it.
2. **Where this session runs.** Find the ticket's repo whose worktree, named as the conventions describe, is this session's `git rev-parse --show-toplevel`. Found: this session builds that repo's subtasks only. Not found, as in the home repo: [open the worktrees](#open-the-worktrees) and build every repo's subtasks from this session.
3. Set the ticket to `in-progress`, in its frontmatter and its row in `tickets/INDEX.md` (`Status`, and `Next` to `/to-build`), writing the row's `Started` when it is empty. With a tracker, catch up as [Mirror to Jira](#mirror-to-jira) gives it, before any branch is named, since the branch carries the key.
4. Resume from the table at the top of `subtasks.md`: subtasks already `done` are skipped, a subtask left `in-progress` is re-examined against its `Done when` before anything is redone, and a subtask left `blocked` runs when `ticket.log.md` now answers it, or waits for the [round of questions](#resolve-a-blocker) otherwise.

## Open the worktrees

For each repo of the ticket that has subtasks:

1. Derive the branch name from the ticket, in the shape the conventions give, and record it in the ticket's `branch` field. Ask only when the ticket's type or slug does not settle it, with the name you recommend, or when the work has a tracker and the ticket still has no Jira key: a branch named without it is not linked to the issue, so the user chooses between waiting and going on without.
2. Create it with `work-worktree <checkout> <name> <branch>` when `command -v work-worktree` finds it, else this skill's `scripts/new-worktree.sh` by absolute path with the same arguments. `work-worktree` is that script installed where no sandbox can write, and every harness runs it outside its sandbox only when it is called bare: absolute paths as arguments, no `cd`, no environment assignment, pipe, redirection or substitution. Keep the path it prints as that repo's worktree. Rerunning it returns the existing worktree, so a resumed ticket reuses its tree.
3. Read the repo's own `AGENTS.md` or `CLAUDE.md` from the worktree. This session did not start there, so those instructions are not loaded, and neither are the repo's hooks or settings.

When the command fails, create nothing another way: no `git branch`, `git switch -c` or `git worktree add` by hand, since a branch cut from a stale local checkout is worse than none. Report its error, then [hand off](#hand-off) that repo and build the others.

## Hand off

1. Give the user the command that creates the worktree, one line per repo: this skill's `scripts/new-worktree.sh <checkout> <name> <branch>` by absolute path with nothing around it, so it runs the same in fish, a POSIX shell and the harness's `!` prefix.
2. Build the other repos meanwhile. When the user says it has run, run step 2 of [open the worktrees](#open-the-worktrees) again: it returns the worktree they made without fetching, and this session builds that repo too.
3. Only when the user asks for a repo to be built in parallel by its own session, give instead one command that creates the worktree, changes into it and starts the same agent there as the conventions describe, on this skill with `<work-id> <ticket-id>`, and leave that repo's subtasks to that session. It is for the user's terminal, never the `!` prefix, which must not start a nested session. Its `"$(...)"` and leading assignment parse in fish and in a POSIX shell alike. For Claude Code:

   ```sh
   cd "$(<skill-dir>/scripts/new-worktree.sh <checkout> <name> <branch>)" && WORK_ROOT=<root> claude --add-dir <home-repo> '/to-build <work-id> <ticket-id>'
   ```

   For Pi, which then asks to trust the worktree:

   ```sh
   cd "$(<skill-dir>/scripts/new-worktree.sh <checkout> <name> <branch> --grant <root>)" && WORK_ROOT=<root> pi --skill <home-repo>/.agents/skills '/skill:to-build <work-id> <ticket-id>'
   ```

## Run the subtasks

For each subtask of this session's repos, one repo at a time, in order (or only the one named in ARGUMENTS):

1. Mark it `in-progress` in the table of `subtasks.md` and write its `Started` time, as the conventions give it.
2. Decide who builds it. Dispatch its seat when the subtask needs that seat's domain skills or a context of its own, or when it runs beside other `Independent: yes` subtasks. A small subtask in one area, where a brief would only hand the seat what you already hold, you build yourself in the worktree under the rules a seat follows: only the files it owns, locked tests untouched, changes uncommitted. A mandated hand-off there costs a second context that repeats your lookups without adding judgment. A seat gets a brief that stands alone: the goal in one sentence, the acceptance criteria it covers quoted in full, the files it owns, the `Done when` check, the absolute paths of the ticket and of the specs it cites, the results of the subtasks it depends on, the absolute path of the repo's worktree as the only place it edits files and runs commands (`cd <worktree> && ...`), the files earlier test subtasks locked, which it reads and runs but never edits, and the repo's instruction file to read first. Tell it to leave its changes uncommitted. A test subtask's brief adds that it writes tests only and must see each one fail for the missing behaviour, not for a setup or import error.
3. When it returns, run or confirm the `Done when` check yourself. A failing check goes back once, with its output, to whoever built the subtask. Write the three-line `Result` (what changed, what was verified, what is left) in its section and set its status in the table, with the `Done` time when it is done, **before** starting the next subtask.
   - A finished test subtask gets each of its `Locks` recorded as `path@<hash>`, the hash from `git -C <worktree> hash-object <path>`.
   - Every later subtask is re-hashed against those locks before it is marked `done`. A changed lock goes back to its seat to restore the test and change the code instead. A seat that holds the test itself is wrong raises a blocker; only the test subtask's seat amends it, and the lock is recorded again.
4. A seat that returns a question or a needed decision, a check that fails the same way twice, or a subtask that needs a file it does not own is a blocker. [Resolve it](#resolve-a-blocker); the run does not stop for it.

**Parallel batches.** Before starting a subtask, collect every subtask of this session's repos that is ready (its dependencies `done`, itself neither `done` nor `blocked`) and marked `Independent: yes`. When there are two or more, mark them all `in-progress` and dispatch them together, one seat each in a single message so they run at once, each brief naming only its own repo's worktree. When they have all returned, take step 3 for each in turn, running the `Done when` checks one at a time, since checks sharing a worktree can contend. A subtask marked `no` runs alone, never beside a batch, and a subtask this session builds itself never runs beside seats.
A subtask named in ARGUMENTS runs alone.

## Mirror to Jira

Only when the work's `tracker` is Jira; follow [`tracker.md`](../lets-work/references/tracker.md).
This session makes every call itself; a seat never does.

- At preflight: create what is `pending` and move the issue to its in-progress status.
- With `subtasks: yes`: move a sub-task when its row goes `in-progress` or `done`, right after the row is written, and create one for a subtask added during the build. Parallel subtasks are moved one after the other.
- The ticket going `in-review` moves nothing yet; `/to-review` moves the issue once the PR exists.

A failed call never stops a subtask.

## Resolve a blocker

1. **Settle from the record first**, as the conventions give it, before anyone is asked.
2. **Settled.** Log it in `ticket.log.md` with the answer quoted and its id, re-dispatch the seat with it, and continue.
3. **Not settled**, including every decision the conventions keep for the user and a subtask that needs a file it does not own. Set the subtask `blocked` in the table and fill its `Blocked` field: the question, what the documents say with their ids, the options, and the one you recommend with its reason drawn from the ticket's criteria, the specs and the sources. Every blocker carries a recommendation; one that rests on inference says so.
4. **Keep going.** Run every subtask that does not depend on a blocked one.
5. **Ask once.** When nothing runnable is left, put every blocked subtask to the user in one round, one question each with its recommendation as option 1, and send a push notification first when the harness offers one. Log each answer in `ticket.log.md` before running its subtask, then continue the run.

## Check the criteria

When this session's repos are `done` and another repo's subtasks are not, say which, and stop: the session that finishes the last repo checks the criteria.

When every subtask of the ticket is `done`:

1. Re-hash every lock; a changed one is handled as in [Run the subtasks](#run-the-subtasks) before anything is checked.
2. Dispatch the `acceptance-checker` agent with the absolute path of `ticket.md` and of each repo's worktree, plus the absolute path of `<root>/.verify/<repo>.md` for each repo that has one. It did not write the code, so it reads the criteria cold.
3. For each criterion, write the evidence it returned under the criterion in `ticket.md`, and tick the box only for a `met` verdict. Write `scripts/tree-fingerprint.sh <worktree>`, run by absolute path, into the ticket's `checked` field for each repo: it names the exact tree the evidence holds for, and survives the commit.
4. A `not-met` criterion becomes a new subtask for the owning seat, appended to `subtasks.md` as a new row and section and run like the others. An `unverifiable` one whose `run` commands this session can carry out in the worktree (installing dependencies, starting a service the repo's compose file defines) is run here, and the checker dispatched again for that criterion. Otherwise it is reported to the user with what was missing and its `run` commands, as the conventions' rule 9 shapes them.
5. A `not-met` regression check is written under a `## Regressions` heading in `ticket.md` with its evidence and reported to the user. It never becomes a subtask and never holds the ticket back: the break may predate this ticket, and fixing it would widen the ticket without the user's agreement.
6. When every box is ticked, set the ticket to `in-review`, in its frontmatter and its row in `tickets/INDEX.md` (`Status`, and `Next` to `/to-review`), writing the row's `In review`, then [record the regression checks](#record-the-regression-checks). Otherwise it stays `in-progress`.

## Record the regression checks

A criterion that passed today is a check the next ticket in the same repo should not break.
For each `met` criterion whose method runs unattended (a command, a test run by name, a scripted browser step), append it to `<root>/.verify/<repo>.md`, where `<repo>` is the repo the method ran in, creating the file and `.verify/` when missing.
Skip a criterion verified by reading code, which does not rerun reliably, and one whose method the file already holds.
Each entry is a heading `## <work-id>/<ticket-id>: <criterion>`, then `method:` with the method as the checker ran it and `added:` with today's date.
The file belongs to the user: a check whose behaviour changed on purpose is edited or deleted there, never by this skill.

## Rules

- No commit, no push, no PR. The working tree is left for the user to ship with their own command.
- Never tick a criterion on a seat's word; only on the checker's evidence.
- Edit only inside a ticket's worktree. Never switch a branch in, or edit, a repo's main checkout.
- Never widen a subtask beyond the files it owns. A seat that needs another file reports it, and the subtask list is amended with the user's agreement.

## Finish

Send a push notification when the harness offers one, then state the subtasks run, the criteria met and not met, the files changed per repo, any subtask still `blocked` with its question and recommendation, what Jira did not take, and what the user does next as commands, per the conventions' rule 9: each repo's worktree path with what is left to run there, `/deliver` to commit and open the draft PR, then `/to-review <work-id> T-<nnn>` once its checks pass.
