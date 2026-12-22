# Setting up the home repo

Follows the [home repo pattern](https://www.aihero.dev/the-home-repo-pattern): one folder or repository where every session starts, holding the agent instructions, a pointer to each product repo, and the docs shared across them.
Anything true of one product repo alone (its build and test commands, its own `AGENTS.md`, its docs) stays in that repo.

Run this when `lets-work` has just created the root in a folder the user confirmed is their home repo, or when the root exists but the home repo's instruction file has no repo pointers yet.
When only its `## Tracker` section is missing, settle and add that section alone.
It authors the home repo's files and nothing else: it never edits, commits in, or deletes anything inside a product repo.

## 1. Inventory, read-only

- **Repos.** Every git repository directly inside the home folder, and those beside it in its parent folder; the user picks which belong. For each: its directory name, what it is in one line (from its README or manifest description, asked when neither says), its path (relative when inside the home folder, absolute otherwise), its `origin` remote, and whether it has its own `AGENTS.md` or `CLAUDE.md`.
- **Instruction files.** Which file each harness the user runs loads at session start: `AGENTS.md` for Pi and Codex, `CLAUDE.md` for Claude Code. Ask which harnesses they use.
- **Tracker.** Whether tickets are mirrored to Jira, settled as [`tracker.md`](tracker.md) describes.
- **Shared material.** Docs repeated across the product repos, or that describe more than one of them: coding standards, a glossary, decisions that span systems. Note each with where it lives.
- Never read `.env` files or anything else that holds secrets.

## 2. One plan, one approval

Show the plan before writing anything: a table of the repos with the pointer line each gets, the `## Tracker` section, the files to create or extend, and the shared docs proposed for copying.
Ask the open questions in one round, as the conventions' [how to ask](conventions.md#how-to-ask) gives it, then ask whether to approve the plan with those answers in it.
Change nothing until the user approves; apply only what they approved.

## 3. Apply

1. **`AGENTS.md`.** Create it when missing, with one line saying this is the home repo, a `## Repos` section and a `## Tracker` section in the shape `tracker.md` gives. When it exists, add only the sections it lacks, and never rewrite what is there. One pointer per repo:

   ```markdown
   - <name> (<what it is>): <path>. Clone from <remote> if missing. Read its AGENTS.md before changing it.
   ```

   The last sentence only for a repo with its own instruction file.
   Past about 20 repos, group the pointers into one file per area under `repos/` (`repos/billing.md`), and let the section point at those files instead.
2. **The other instruction files.** For each harness that loads a file other than `AGENTS.md`, make that file import it: a new `CLAUDE.md` holds the single line `@AGENTS.md`, and an existing one gets that line added unless it already imports `AGENTS.md`.
3. **Shared docs.** Copy each approved one into `docs/`, whole, and say which product repos still hold the original; moving it out of them is the user's call, made in those repos. Create no empty placeholder.
4. **Git.** When the home folder is not a git repository, recommend `git init` so the work documents keep their history, and run it only on a yes. When it is one, add each product repo cloned inside it to its `.gitignore` as `/<name>/`, so it is never committed as an embedded repository.

Never commit, push, or create a remote.
Report each file created or extended, and the pointer lines written.

## Keeping the pointers current

A work that names a repo with no pointer gets one drafted in the same format, added to `AGENTS.md` (or its area file) once the user agrees.
A pointer whose path is missing is cloned from its remote to that path, after asking.
