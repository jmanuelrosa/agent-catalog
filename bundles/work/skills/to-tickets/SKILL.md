---
name: to-tickets
description: Cut specs into local tickets - maps the code each ticket touches and cuts them so as many as possible can be built at the same time, proposes the ticket list with its waves for approval, then writes and reviews one ticket at a time, each with frontmatter, context, description and acceptance criteria that name how they are verified. Also writes a single ticket for a bug or a small change with no spec. Use when the user wants to create, write, review or revise tickets for a work.
argument-hint: "<work-id> [T-<nnn> | S-<nn>]"
disable-model-invocation: true
---

# To tickets

Tickets are local files.
In a work whose `tracker` is Jira, each one is also created there once the user has approved it; otherwise whether they reach a board is the user's own, separate step.

First read `../lets-work/references/conventions.md` (sibling of this skill's base directory).
Every question here follows the conventions' [how to ask](../lets-work/references/conventions.md#how-to-ask).

## Resume

Read `work.md`, `specs/INDEX.md` and the accepted specs in scope, and `tickets/INDEX.md`, or the frontmatter of the existing tickets when it is missing.
A work with no specs is normal: interview the user for the tickets they describe instead, logging answers to `ticket.log.md`.
With a tracker, [catch up](../lets-work/references/tracker.md) what is `pending`, and offer to mirror any ticket not yet `done` whose `external-key` is empty, as [Mirror to Jira](#mirror-to-jira) gives it.

## Imported tickets

A ticket with `status: imported` was brought in by `/lets-work` from Jira or an issue; it gets a challenge pass, not a rewrite.

1. Read its verbatim original in `sources.md` beside the mapped `ticket.md`, and check the mapping lost nothing.
2. Apply the verification bar below to every criterion, and check the ticket against the specs and the RFC above it when they exist: gaps, contradictions, terms not in `glossary.md`. Fill `touches` and `provides` from a code scan, as for a new list.
3. Put what you find to the user in rounds, each with a recommended answer, and log every answer in `ticket.log.md` before the next round.
4. Apply the changes the user accepts, and set the status to `todo` in the ticket, and its row in `tickets/INDEX.md` to `🟣 ready` or `🔴 blocked` as the conventions give it, with its `Next` cell. Without a tracker the external ticket is not touched; with one, offer the accepted changes as an edit, as `tracker.md` gives it.

## The list first

1. **Map the surface.** Send a read-only search agent into each repo the specs touch to locate the modules, files and contracts each candidate ticket would change, and save what matters as `SRC` entries in the work's `sources.md` (paths, commit hash, what was learned). A work with no code yet skips this and says so.
2. **Propose the tickets:** title, type, the spec ids each one implements, priority, `blocked-by`, `touches` and `provides`. Cut so that each ticket ships alone, as one PR per repo, and leaves the system working, and so that as many tickets as possible can be built at the same time:
   - `blocked-by` names only a real dependency: the ticket consumes a contract another one provides, both change the same file, or a migration has to land first.
   - A consumed contract that an accepted spec already pins does not block: the ticket builds against the spec.
   - A contract no spec pins, consumed by two or more tickets, is cut as its own thin ticket, so its consumers can start together once it lands.
   - Two tickets whose `touches` overlap, with no `blocked-by` between them, are merged, ordered, or kept with an overlap warning; the user decides.
3. **Show the shape** beside the list: the waves as the conventions define them, the critical path (the longest `blocked-by` chain), the widest wave, and any overlap left.
4. Check coverage both ways and show it: every behaviour statement of the specs in scope lands in a ticket, and every ticket traces to a spec or to an explicit user request.
   Every `product-gap` entry of `rfc.log.md` lands in a ticket too, as an open acceptance-criteria question carrying the RFC's recommendation, for the product side to answer.
5. Ask whether to approve the list as shown, with any reshaping you see as the other options, and let the user reshape it. Create nothing until they approve it. With a tracker, say beside the list that each ticket will also be created in Jira, in which project and under which epic, once they have seen it.
6. On approval, write `tickets/INDEX.md` from `../lets-work/references/templates/tickets-index.md` with one row per approved ticket (its id linked to the `ticket.md` it will have, a title of about six words, its type, priority, `blocked-by` and linked spec ids, `🟣 ready` or `🔴 blocked` as the conventions give it, its `Next` cell, empty times), added below the existing rows when the index exists.
   Then write the `Next` cell of each spec those tickets were cut from in `specs/INDEX.md`: the new ticket ids, linked as the conventions give them, added to any already there, one line at a time.

## One ticket at a time

For each approved ticket, create `tickets/T-<nnn>-<slug>/ticket.md` from `../lets-work/references/templates/ticket.md`.

- **Context** is at most three lines. **Description** says what must be true when done, and cites specs instead of copying them.
- **Steps to reproduce** exists only for `type: bug`.
- **Acceptance criteria** are checkboxes numbered `AC-1`, `AC-2`, each ending with `Verified by:` and a method that can actually be carried out: a command, a named test, or a behaviour observable at a stated place.
- **Out of scope** names the neighbouring work this ticket leaves alone.
- **`touches` and `provides`** come from the approved list. A correction made while writing the ticket is shown to the user, since it can change the waves.

Show each ticket to the user and ask whether to accept it or change it before moving to the next.
Log their corrections and any decision made on the way in `ticket.log.md`, and update the ticket's row in `tickets/INDEX.md` when one of its fields changed.

## Mirror to Jira

Only when the work's `tracker` is Jira; follow [`tracker.md`](../lets-work/references/tracker.md).

1. When showing a ticket, show the Jira summary and description with it, so the user approves the exact text the team will read.
2. On their approval, set `external-key: pending`, create the issue, write its key, and link its blockers. A ticket the verification bar keeps out of `todo` is not created yet.
3. A later change to the title, description or criteria of a mirrored ticket is offered as an edit of its issue.

## The verification bar

Reject a criterion, and say why, when:

- it has no method, or the method is "review the code" or "works as expected";
- it restates the description instead of naming a check;
- it cannot fail.

Propose a rewrite that passes the bar and ask, with the rewrite as option 1; the user decides.
A ticket with a rejected criterion stays out of `todo` until it is fixed.

## Finish

With a tracker, list each ticket's Jira key, and what is still `pending` and why.
Show `tickets/INDEX.md` and the waves, then list every ticket that is ready, as the conventions define it, highest priority first.
When two or more are ready, give each one its start command for Claude Code and for Pi from the conventions' [parallel tickets](../lets-work/references/conventions.md), and suggest starting at most three at once.
When only one is ready, point to `/to-subtasks <work-id> T-<nnn>` in this session.
