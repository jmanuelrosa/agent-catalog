---
name: to-build
description: Build one ticket from its approved task list - dispatches each task to its staff-engineer seat, one at a time, records each result in the task list, then has an independent checker verify every acceptance criterion and writes the evidence into the ticket. Leaves all changes uncommitted. Use when the user wants to implement, build, continue or resume a ticket whose tasks are approved.
argument-hint: "<work-id> T-<nnn> [T-<nnn>.<n>]"
disable-model-invocation: true
---

# To build

Runs the plan that `/to-subtasks` wrote and the user approved.
It orchestrates; the seats write the code.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).

## Preflight

1. Read `ticket.md` and `tasks.md`. If `tasks.md` is missing or not `approved`, stop and point to `/to-subtasks`.
2. **Where this session runs.** Find the ticket's repo whose worktree, named as the conventions describe, is this session's `git rev-parse --show-toplevel`. Found: this session builds that repo's tasks only. Not found, as in the home repo: [open the worktrees](#open-the-worktrees) and build every repo's tasks from this session.
3. Set the ticket to `in-progress`.
4. Resume from the file: tasks already `done` are skipped, a task left `in-progress` is re-examined against its `Done when` before anything is redone.

## Open the worktrees

For each repo of the ticket that has tasks:

1. Settle the branch name with the user, in the shape the conventions give, and record it in the ticket's `branch` field.
2. Create it with `work-worktree <checkout> <name> <branch>` when `command -v work-worktree` finds it, else this skill's `scripts/new-worktree.sh` by absolute path with the same arguments. `work-worktree` is that script installed where no sandbox can write, and every harness runs it outside its sandbox only when it is called bare: absolute paths as arguments, no `cd`, no environment assignment, pipe, redirection or substitution. Keep the path it prints as that repo's worktree. Rerunning it returns the existing worktree, so a resumed ticket reuses its tree.
3. Read the repo's own `AGENTS.md` or `CLAUDE.md` from the worktree. This session did not start there, so those instructions are not loaded, and neither are the repo's hooks or settings.

When the command fails, create nothing another way: no `git branch`, `git switch -c` or `git worktree add` by hand, since a branch cut from a stale local checkout is worse than none. Report its error, then [hand off](#hand-off) that repo and build the others.

## Hand off

1. Give the user one command, in their shell's syntax, that runs this skill's `scripts/new-worktree.sh <checkout> <name> <branch>` by absolute path, changes into the path it prints, and starts the same agent there as the conventions describe, on this skill with `<work-id> <ticket-id>`. From a POSIX shell, for Claude Code:

   ```sh
   cd "$(<skill-dir>/scripts/new-worktree.sh <checkout> <name> <branch>)" && WORK_ROOT=<root> claude --add-dir <home-repo> '/to-build <work-id> <ticket-id>'
   ```

   For Pi, which then asks to trust the worktree:

   ```sh
   cd "$(<skill-dir>/scripts/new-worktree.sh <checkout> <name> <branch> --grant <root>)" && WORK_ROOT=<root> pi --skill <home-repo>/.agents/skills '/skill:to-build <work-id> <ticket-id>'
   ```

2. Leave that repo's tasks to the session the command starts.

## Run the tasks

For each task of this session's repos, one repo at a time, in order (or only the one named in ARGUMENTS):

1. Mark it `in-progress` in `tasks.md`.
2. Dispatch its seat with a brief that stands alone: the goal in one sentence, the acceptance criteria it covers quoted in full, the files it owns, the `Done when` check, the absolute paths of the ticket and of the specs it cites, the results of the tasks it depends on, the absolute path of the repo's worktree as the only place it edits files and runs commands (`cd <worktree> && ...`), and the repo's instruction file to read first. Tell it to leave its changes uncommitted.
3. When it returns, run or confirm the `Done when` check yourself. Write the three-line `Result` (what changed, what was verified, what is left) and set the status **before** starting the next task.
4. A seat that returns a question or a needed decision stops the run. Put the question to the user, log the answer in `ticket.log.md`, then continue.

Tasks run one at a time.
Only tasks marked `Independent: yes` may be dispatched together, and only when their dependencies are done.

## Check the criteria

When this session's repos are `done` and another repo's tasks are not, say which, and stop: the session that finishes the last repo checks the criteria.

When every task of the ticket is `done`:

1. Dispatch the `acceptance-checker` agent with the absolute path of `ticket.md` and of each repo's worktree. It did not write the code, so it reads the criteria cold.
2. For each criterion, write the evidence it returned under the criterion in `ticket.md`, and tick the box only for a `met` verdict.
3. A `not-met` criterion becomes a new task for the owning seat, appended to `tasks.md` and run like the others. An `unverifiable` one whose `run` commands this session can carry out in the worktree (installing dependencies, starting a service the repo's compose file defines) is run here, and the checker dispatched again for that criterion. Otherwise it is reported to the user with what was missing and its `run` commands, as the conventions' rule 9 shapes them.
4. When every box is ticked, set the ticket to `in-review`. Otherwise it stays `in-progress`.

## Rules

- No commit, no push, no PR. The working tree is left for the user to ship with their own command.
- Never tick a criterion on a seat's word; only on the checker's evidence.
- Edit only inside a ticket's worktree. Never switch a branch in, or edit, a repo's main checkout.
- Never widen a task beyond the files it owns. A seat that needs another file reports it, and the task list is amended with the user's agreement.

## Finish

State the tasks run, the criteria met and not met, the files changed per repo, and what the user does next as commands, per the conventions' rule 9: each repo's worktree path with what is left to run there, the draft PR to ship, then `/to-review <work-id> T-<nnn>` once its checks pass.
