# Ask work: maintenance contract

`ask-work` turns the record of a work into an answer for someone outside it.
It owns the reading and the draft, and nothing else: `work-status` reports state to the user, `update-work` handles information that changes the work, and sending the reply stays with the user.
It writes no file, so questions and answers are not logged; a question that changes something reaches the record through `update-work`.

## Cases to check

| Input and current state | Expected result |
|---|---|
| "Why aren't we supporting X?" and a log entry rules X out. | The reply opens with the answer and gives the reason in user or business terms. The log id appears only in the notes. |
| The log entry was replaced by a later one. | The reply reflects the later ruling. |
| "How many customers does this affect?" and no source has a number. | A holding reply that says it is not known yet, with no estimate. The notes say what is missing. |
| "When does it ship?" with some PRs merged and no release date recorded. | Progress from the live PR state, with no invented date and no claim that it is released. |
| The answer rests on a draft RFC section. | Worded as proposed, and flagged under "Check before sending". |
| Two sources give different figures and nothing settles it. | Both are shown to the user before any reply is drafted. |
| The thread asks for a scope change. | The reply commits to nothing, and `/update-work` is offered. |
| A relevant source names a customer or contains a comment about a colleague. | Left out of the reply and listed in the notes. |
