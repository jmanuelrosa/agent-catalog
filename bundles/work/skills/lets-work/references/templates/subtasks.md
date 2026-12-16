---
work-id: <work-id>
id: T-<nnn>.subtasks
status: <draft | approved | done>
---

# Subtasks for T-<nnn>

Approved by the user on <YYYY-MM-DD>, or not yet.

| Subtask | Title | Repo | Seat | Depends on | Status | Started | Done | Key |
|---|---|---|---|---|---|---|---|---|
| [T-<nnn>.1](#<anchor of its section below>) | <about six words> | <repo-name> | <seat: the staff-engineer agent's name without -staff-engineer> | <subtask ids, or none> | ⚪ todo | | | <its Jira sub-task, or pending; empty when subtasks are not mirrored> |

## T-<nnn>.1: <Title>

- **Covers:** <AC numbers>
- **Owns:** <files or directories; one owner per file>
- **Independent:** <yes | no; "yes" when it is safe beside every subtask not ordered with it by Depends on; the build runs ready "yes" subtasks together>
- **Done when:** <a check the seat can run>
- **Locks:** <test-first subtasks only: the test files no later subtask may edit; the build appends @<hash> to each once the subtask is done; none otherwise>
- **Blocked:** <written by the build when the subtask is blocked: the question, what the documents say with their ids, the options, the recommended one and why>
- **Result:** <three lines written by the build: what changed, what was verified, what is left>
