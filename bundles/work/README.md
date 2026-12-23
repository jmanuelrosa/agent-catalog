# work

A file-backed workflow from RFC to merged pull request.
The skills keep their state in a local work directory so that any session resumes from disk instead of from chat history.

## Why

Long work outlives a session.
Compacting or restarting a conversation loses the reasons behind decisions first.
Here every step is saved as it happens: the sources that were read, each question and your answer, the specs, the tickets, what a review found and how you ruled on it.

## The skills

| Skill | Run it when | Reads | Writes |
|---|---|---|---|
| `/lets-work` | starting a work or importing an artifact it does not have yet | what you already have (Notion, Jira, issues, files) | `work.md`, imported documents |
| `/update-work` | a new or revised source might change work under way | the source delta, current decisions and downstream artifacts | `sources.md`, approved local amendments and follow-up tickets |
| `/work-status` | you come back, or want to know what is next | frontmatter of every document | nothing |
| `/ask-work` | someone asks you about the work, in Slack, Notion or anywhere else | the question, then the decisions, documents and sources that bear on it | nothing: prints a reply to paste and notes for you |
| `/to-compact` | the session is getting heavy: save, `/clear`, then `resume` | the conversation, the scope's frontmatter | `compact.md` beside the ticket or the work |
| `/to-research` | first, to find out what is true before deciding (a spike) | the sources you point at | `sources.md`, `research.md` |
| `/to-rfc` | the problem needs shaping, or reviewers commented on the RFC | `research.md`, `sources.md` | `rfc.md`, `rfc.log.md`, `rfc-reviews/R<n>/` |
| `/to-specs` | the direction is known and needs detail | RFC, sources | `specs/INDEX.md`, one spec and one log each |
| `/to-tickets` | specs are accepted, or you have one bug or small change | specs, the code | `tickets/INDEX.md`, `tickets/T-001-<slug>/ticket.md`, and the waves with a start command per ready ticket |
| `/to-subtasks` | a ticket is about to be built | the ticket, the code | `subtasks.md` |
| `/to-build` | the subtask list is approved | `subtasks.md` | `subtasks.md`, evidence in `ticket.md` |
| `/to-review` | your draft PR is up and CI is green | the PR diff, the ticket | `reviews/R<n>/round.md` |
| `/to-triage` | a round is open, or reviewers commented on your PR | the round, the PR comments, the work's specs, RFC and earlier rounds | the round, new tickets for deferred items |
| `/close-ticket` | a ticket's PR has merged | the ticket, its subtasks and rounds, the PR state | the ticket set to `done` and the tickets it unblocked marked `🟣 ready`, or nothing and what is still open |
| `/archive-work` | the work is finished | the work directory, the PR states | merged tickets that pass the `/close-ticket` checks set to `done`, then the archive |

Every skill takes a work id, or the path of a document that carries one.
None of them commits, pushes, posts or publishes; shipping stays yours.
The one exception is opt-in: a work that uses Jira has its [tickets and subtasks mirrored there](#jira).

## The flow

```mermaid
flowchart TD
    start(["/lets-work"]) --> W[work.md]
    W --> research["/to-research"] --> SRC[sources.md + research.md]
    SRC --> rfc["/to-rfc"] --> RFC[rfc.md + rfc.log.md]
    RFC -. reviewer comments .-> revise["/to-rfc revise"] --> RR["rfc-reviews/R1/round.md"] --> RFC
    RFC --> specs["/to-specs"] --> SPEC["specs/S-01.md + S-01.log.md"]
    SPEC --> tickets["/to-tickets"] --> TICKET[tickets/T-001/ticket.md]
    W -. imported spec .-> specs
    W -. imported ticket .-> tickets
    W -. imported RFC .-> rfc
    TICKET --> subtasks["/to-subtasks"] --> SUBTASKS[subtasks.md]
    SUBTASKS --> approve{{You approve the subtasks}}
    approve --> build["/to-build"] --> EVID[evidence in ticket.md]
    EVID --> ship1{{You ship a draft PR}}
    ship1 --> ci{CI green?}
    ci -- yes --> review["/to-review"] --> ROUND["reviews/R1/round.md"]
    ROUND --> triage["/to-triage"] --> RULED[rulings + fixes in the round]
    RULED --> ship2{{You ship the fixes}}
    ship2 --> more{New review or comments?}
    more -- "yes, next round" --> triage
    more -- "your own re-review" --> ci
    more -- "no, merged" --> close["/close-ticket"]
    close -. something still open .-> TICKET
    close -- "last ticket done" --> archive["/archive-work"]
```

## Starting points

`/lets-work` is the first step for a new work.
It asks once what already exists, imports each item verbatim into `sources.md`, maps it into the work's documents with `status: imported`, and names the next step.
The owning skill then challenges what was imported instead of writing it again.

| Situation | What you give `/lets-work` | Then |
|---|---|---|
| Personal project, a quick change | a description | `/to-tickets`, `/to-subtasks`, `/to-build` |
| Personal project, a feature with no RFC | a description | `/to-research` if needed, `/to-specs`, `/to-tickets` |
| Job, a new feature from zero | a description, the Slack threads and PRD links | `/to-research`, `/to-rfc`, `/to-specs`, `/to-tickets` |
| Job, the RFC is already in Notion | the Notion URL | `/to-rfc` challenges it, then `/to-specs` |
| Job, the specs were written before | their paths or URLs | `/to-specs` challenges them, then `/to-tickets` |
| Job, the tickets already exist in Jira | the Jira keys | `/to-tickets` challenges them, then `/to-subtasks` |
| Open source, an issue you will fix | the issue URL | `/to-tickets` challenges it, then `/to-subtasks` |
| A bug | the bug report or its ticket key | `/to-tickets`, `/to-subtasks` |
| An open work missing an existing spec or ticket | `/lets-work <work-id>` and the artifact links | the owning skill challenges the import |

`/to-review` and `/to-triage` are for your own tickets: someone else's PR, an open-source one included, is reviewed with `/review-pr` instead.
In a repo with no CI, `/to-review` proceeds and records it; in a repo where you push branches without PRs, it reviews the branch against the default branch.

## When a source changes mid-work

Run `/update-work <work-id> <source>` in Claude Code, or `/skill:update-work <work-id> <source>` in Pi.
Pass the new Slack thread, the link or path of the revised RFC, or a `SRC` id already captured in the work.
Pass the original link again to check for a newer version; the old capture stays in `sources.md`.
The skill shows what can continue, what should pause or change now, and what can become a follow-up ticket under the same work ID.
It writes only approved local amendments or follow-ups, without rewriting landed tickets.

## When someone asks about the work

Run `/ask-work <work-id> <question or link>` in Claude Code, or `/skill:ask-work <work-id> <question or link>` in Pi.
It answers from the work's own record and prints two parts: a plain-language reply ready to paste, and notes for you with the source of each claim and what to check before sending.
The reply gives the reasoning and sourced numbers, without implementation details or internal ids.
What is only proposed is worded that way, and what the record does not say is reported as missing, never estimated.
It works on archived works too, saves nothing and never posts.

## Where the files live

```text
.work/<work-id>/
  work.md
  sources.md
  research.md
  glossary.md
  adr/
  rfc.md
  rfc.log.md
  rfc-reviews/
    R1/round.md
  specs/
    INDEX.md
    S-01-<slug>.md
    S-01-<slug>.log.md
  tickets/
    INDEX.md
    T-001-<slug>/
      ticket.md
      ticket.log.md
      subtasks.md
      sources.md
      reviews/
        R1/round.md
        R2/round.md
```

The root is `.work/` in your home repo, a git repository or a plain folder, or the `WORK_ROOT` environment variable.
It is the nearest `.work/` above the repository a session runs in, so the home repo's worktrees and any product repo kept inside the home repo find it on their own.
Product repos named in a ticket's `repos` field resolve to checkouts through the pointers in the home repo's `AGENTS.md` or `CLAUDE.md`.
Closed work moves to `.work/.archive/`; nothing is ever deleted.
`.work/.verify/<repo>.md` collects, per product repo, the acceptance criteria that passed with a rerunnable method, and `/to-build` reruns them as regression checks on the next ticket in that repo. A failing one is reported, never turned into a subtask. Edit or delete a check when the behaviour it guards changes on purpose.

Code is built elsewhere: each ticket gets a worktree per repo at `<product-repo>/.worktrees/<work-id>-<ticket-id>/`.
Run from the home repo, `/to-build` creates it and builds there, reading the product repo's own instructions (its hooks do not run).
It creates the worktree through `work-worktree`, a copy of its script your machine installs outside every sandbox, since a sandboxed fetch has no SSH keys and a sandboxed checkout cannot write lockfiles.
Where `work-worktree` is missing or fails, it hands you one command instead that creates the worktree from your terminal and starts a new session inside it.
The worktree stays until its branch lands.

## Jira

Where Jira is the team's board, a new ticket is also a new issue, a subtask is a sub-task of it, and their statuses follow as the work moves.
The setting is per project, so nothing reaches Jira anywhere else.

- **The default** is a `## Tracker` section in the home repo's `AGENTS.md`, which `/lets-work` asks about once: the Jira project, the epic, whether subtasks are mirrored too, and the project's own names for issue types and statuses.
- **Each work** carries its own copy in `work.md`, which can differ, and that is what the skills read. To turn it on for a work that is already open, run `/lets-work <work-id>`.

| You run | Jira gets |
|---|---|
| `/to-tickets` | an issue per ticket, once you have approved its text, with its blockers linked |
| `/to-subtasks` | a sub-task per subtask, when you approve the list |
| `/to-build` | the issue in progress, each sub-task moved as it starts and finishes |
| `/to-review` | the issue in review, now that its PR exists |
| `/to-triage` | an issue per deferred finding |
| `/close-ticket`, `/archive-work` | the issue done |

The local files stay the source of truth, and nothing is copied back from Jira without asking.
A Jira failure never stops the work: the key stays `pending` and the next run retries it.
Nothing is ever deleted, commented on or moved backwards there.
Set `subtasks: no` when small build steps would crowd the board.
The rules are in [`tracker.md`](skills/lets-work/references/tracker.md).

## A worked example

```text
/lets-work consent-v2 <slack thread> <PRD link>
/to-research consent-v2 <slack thread> <notion page>
/to-rfc consent-v2
```

Reviewers comment on the published RFC:

```text
/to-rfc consent-v2 revise
```

A day later, in a fresh session:

```text
/work-status consent-v2
/to-specs consent-v2
/to-tickets consent-v2
```

One ticket, from plan to merge:

```text
/to-subtasks consent-v2 T-001      approve the subtask list
/to-build consent-v2 T-001         in the home repo: worktree created, subtasks run, criteria checked, nothing committed
/to-compact consent-v2 T-001     the session got long: saves what is in flight, you confirm it
/clear
/to-compact resume consent-v2 T-001
/ship                              your own command: draft PR
/to-review consent-v2 T-001        once CI is green: round R1
/to-triage consent-v2 T-001        confirm what the docs settle, rule on the rest, fixes applied at the end
/ship                              your own command: push the fixes
/to-triage consent-v2 T-001 comments   a teammate reviewed: round R2
/close-ticket consent-v2 T-001     once merged: done, or what is still open and the next step
/archive-work consent-v2
```

## Setup

The bundle follows the [home repo pattern](https://www.aihero.dev/the-home-repo-pattern): every session starts in one private repository that holds your agent instructions and a pointer to each product repo, and the work lives there.

1. Add the bundle to the home repo with kura.
2. Run `/lets-work` there. The first run asks whether this folder is your home repo, then creates `.work/` and sets the rest up from one plan you approve: an `AGENTS.md` with a pointer to each product repo (`<name> (<what it is>): <path>. Clone from <remote> if missing.`) and a `## Tracker` section saying whether Jira is the board, a `CLAUDE.md` that imports it when you use Claude Code, the shared docs you choose to copy into `docs/`, and the `.gitignore` lines a git home repo needs. It never touches the product repos, and commits nothing.

No permission entries are needed, because the root sits inside the project the agent already writes to.
A worktree session reaches it through `WORK_ROOT`, plus `--add-dir <home repo>` in Claude Code, or in Pi `--skill <home repo>/.agents/skills` and the worktree's own sandbox and permission grant that `new-worktree.sh --grant <root>` writes.
`new-worktree.sh` records each product repo in `${XDG_STATE_HOME:-~/.local/state}/worktrees/repos`, so a session-start hook can remove the worktrees whose branch has landed; without one, remove them with `git worktree remove`.
Work documents are committed with the home repo, so they keep their history and follow you across machines.
`sources.md` keeps excerpts of Slack threads, tickets and documents, so keep the home repo private.
Only `/lets-work` creates the root, and only after you confirm the path, so a product repo opened by mistake stays clean.

## What it relies on

- The staff-engineer seats installed in the project, which `/to-subtasks` assigns and `/to-build` dispatches.
- The `code-reviewer` agent, which `/to-review` runs with the nit cap lifted and a blind sample.
- `acceptance-checker`, this bundle's only agent: read-only, it verifies each acceptance criterion by the method the ticket names.
- `jira`, whose writing rules and `adf.py` build the issue descriptions, and `acli`, only for a work that uses Jira.
- `research`, `grilling`, `domain-modeling` and `jira`, declared in `bundle.json`; `unslop` is global and applied directly.

## Deprecated by this bundle

The registries carry the record: a `deprecated` object (`since`, `replaced_by`, `reason`) on each row it replaces, in `skill-registry.json`, `agent-registry.json` and `bundle-registry.json`.
Upstream skills are covered too, since their rows are local even though their files are overwritten on every sync.
Local artifacts also keep a `[deprecated]` description prefix, because the description is the only part an agent sees when it picks a skill.

Kept on purpose, because something in use loads them: `jira` (`ac`, `research`, `pr`, and this bundle), `diagram` (`ship`, `pr`), `planning-and-task-breakdown` and `incremental-implementation` (`architect`), `agent-audit` (the setup reviewers), `how`, `teach` and `unslop` (`teammate`), and `handoff` (the global instructions offer it before a session gets expensive).
