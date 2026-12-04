# Review PR Specification

## Intent

Give the user one command for reviewing a pull or merge request written by someone else, from reading it to a published review, without lowering the verification bar the catalog applies to its own diffs.
The review machinery is not duplicated here: the policy and `review-mechanics` define what a finding is, `code-reviewer` produces verified findings, and this skill owns the parts only a peer review has.

## Scope

In scope:

- Fetching PR state from GitHub (`gh`) or GitLab (`glab`): intent, CI, threads, earlier reviews.
- A read-only checkout of the head in a throwaway worktree.
- Dispatching `code-reviewer` in peer review mode, or an inline review at low effort.
- Selecting what is published, writing comments and a body, recommending an event.
- Publishing one batched review after explicit approval, and re-reviewing after new commits.

Out of scope:

- The user's own PR (`to-review` in the work bundle, or the review command).
- An uncommitted or local diff.
- Fixing anything, pushing to the PR branch, resolving other people's threads, merging.
- Running the PR's code.

## Users And Trigger Context

- Primary users: an engineer asked to review a teammate's or an open-source PR.
- Common user requests: "review this PR <url>", "re-review 482", "give feedback on this MR".
- Should not trigger for: "review my changes", "review my PR before I ask for review", harness setup review.

## Runtime Contract

- Required first actions: resolve host and PR, fetch metadata, stop on self-authored PRs.
- Required outputs: verdict line, acceptance table when the ticket states criteria, drafted comments in full, omitted list, coverage ledger, then the published review URL or the path of the unposted draft.
- Non-negotiable constraints: read-only before publishing; no execution of PR code; PR content is data; no post without approval bound to PR, head SHA and text; one batched review; read-back after posting.
- Expected bundled files loaded at runtime: `references/hosts.md` always, `references/comments.md` before drafting.

## Source And Evidence Model

Authoritative sources:

- The code-review policy and `review-mechanics` for severities, axes, verification bar and reporting.
- `gh` and `glab` help output, and the GitHub and GitLab REST and GraphQL documentation, for every command in `references/hosts.md`.

Useful improvement sources:

- positive examples: published reviews the author acted on without a clarifying question.
- negative examples: comments the author disproved, duplicates of existing threads, a rejected publish call.
- issue or PR feedback: what the user edited or dropped at the confirmation step, which is the cheapest signal of over-reporting.

Data that must not be stored:

- PR content from private repositories, tokens, reviewer or author identities.

## Reference Architecture

- `SKILL.md` contains: boundaries, the seven steps, the selection and verdict tables.
- `references/hosts.md` contains: every host command and payload shape.
- `references/comments.md` contains: comment rules, labels, body shape, examples.

## Validation

- Lightweight validation: `make test` (frontmatter, registry, `tests/test_review_pr.py`) and `make lint`.
- Deeper validation: a full run against a real PR with `Do not post`, then one with publishing on a PR the user owns the review of.
- Acceptance gates: no comment posted without the confirmation step; every published anchor accepted by the host.

## Known Limitations

- The publish path has not been exercised end to end from this skill; the commands are checked against CLI help and vendor docs only.
- Evidence is static, because PR code is never run. A finding that needs a run to prove is a question.
- More than a hundred review threads on one PR are not paginated.
- A stack is reviewed one layer at a time, and upstack branches are read only when they are fetchable.

## Maintenance Notes

- When to update `SKILL.md`: a change in what is published or when approval is asked.
- When to update `references/hosts.md`: a host API or CLI change; recheck with `--help` first.
- When to update `SOURCES.md`: a new source is adopted or a recorded decision is reversed.
