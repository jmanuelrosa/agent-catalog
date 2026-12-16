---
work-id: <work-id>
id: T-<nnn>
type: <feature | bug | chore>
status: todo
imported-from: <SRC-nn when brought in by lets-work; omit otherwise>
priority: <high | medium | low>
blocked-by: <T ids, or none>
spec-refs: <S ids, or none>
touches:
  - <repo-name>: <the modules, directories or files this ticket is expected to change, from the code scan>
provides: <the contracts it creates or changes: a type, schema, route, event, exported API or generated client; or none>
repos:
  - <repo-name>
branch: <one per repo, filled when work starts>
pr: <one URL per repo, filled when the PR exists>
checked: <one per repo, written when the criteria are checked: the tree fingerprint the evidence holds for>
external-key: <the Jira key or issue URL it was imported from or mirrored to; pending when it is approved for Jira and not there yet; empty otherwise>
---

# T-<nnn>: <Title>

## Context

<At most three lines: why this ticket exists and where it sits in the work.>

## Description

<What has to be true when it is done. Detail that belongs to a spec is cited, not copied.>

## Steps to reproduce

<Bugs only; delete this section for other types.>

## Acceptance criteria

Each criterion names how it is verified: a command, a test, or an observable behaviour.
Evidence is written under the criterion when it is checked.

- [ ] AC-1: <criterion>. Verified by: <method>.
- [ ] AC-2: <criterion>. Verified by: <method>.

## Out of scope

- <What this ticket deliberately does not do.>

## Next

<The skill to run next.>
