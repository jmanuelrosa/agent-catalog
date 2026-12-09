---
work-id: <work-id>
id: T-<nnn>.tasks
status: <draft | approved | done>
---

# Tasks for T-<nnn>

Approved by the user on <YYYY-MM-DD>, or not yet.

## T-<nnn>.1: <Title>

- **Repo:** <repo-name>
- **Seat:** <staff-engineer agent that owns it>
- **Covers:** <AC numbers>
- **Owns:** <files or directories; one owner per file>
- **Depends on:** <task ids, or none>
- **Independent:** <yes | no; only "yes" tasks may run in parallel>
- **Done when:** <a check the seat can run>
- **Locks:** <test-first tasks only: the test files no later task may edit; the build appends @<hash> to each once the task is done; none otherwise>
- **Status:** todo
- **Blocked:** <written by the build when the task is blocked: the question, what the documents say with their ids, the options, the recommended one and why>
- **Result:** <three lines written by the build: what changed, what was verified, what is left>
