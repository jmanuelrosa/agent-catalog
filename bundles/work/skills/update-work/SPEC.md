# Update work: maintenance contract

`update-work` is the on-demand reconciliation step for an existing work ID.
`lets-work` still imports unmapped artifacts; the owning skills still define how amendments are written and verified.
Reconciliation owns evidence capture and the scoped application of a user-approved delta, not the work's overall status, implementation, or external publishing.
A rerun starts from the saved evidence and current artifacts, not chat history.

## Cases to check

| Input and current state | Expected result |
|---|---|
| A Slack thread adds optional dashboard detail; the main ticket can ship without it. | Capture the thread, leave the main ticket and its subtasks alone, and append just the approved follow-up with a dependency only if needed. |
| A revised RFC changes a contract used by an in-flight ticket and a downstream ticket. | Keep both source versions, identify affected criteria, subtasks and consumers, confirm the affected work is paused, then amend approved scope and invalidate only affected checks. |
| The RFC link returns the same text after an earlier run that only captured evidence. | Reuse the existing `SRC` and assess impact again against current local decisions; do not append another snapshot. |
| A proposed change affects a ticket whose PR is already merged. | Preserve the ticket and its evidence. Propose a separate follow-up rather than backdating the original criteria. |
| A source is inaccessible or contradicts an accepted decision. | Ask for the missing content or ruling. Do not silently overwrite an accepted artifact or continue the dependent amendment. |
