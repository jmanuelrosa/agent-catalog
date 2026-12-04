# Writing the comments

A finding in the report is written for a reviewer.
A comment is written for the author, who did not see the trace and reads it between other work.

## Rules

1. Write in the language of the PR's description.
2. Lead with what goes wrong and when, then why, then the direction of the fix. One to four sentences.
3. Say what the code does, never what the author did: `this returns before the lock is released`, not `you forgot to release the lock`.
4. One comment per root cause. Sibling occurrences are listed inside it, not posted as copies.
5. Ask when you do not know the intent, and mean it. A question that already contains its accusation is a finding written dishonestly.
6. Say how you know. Evidence here is read, not run: `traced from the handler to the query`, never `I tested`.
7. Keep the internal vocabulary internal. The four severity words, the `Check:` line and the sample attribution stay in the report; the check becomes `a test that sends an empty list would catch this`.
8. Use a suggestion block only when it completely fixes exactly the anchored lines and you read the code around them. Anything wider is described in words.
9. Praise is optional and never filler: at most one, and only for something specific that another reader would learn from.

## Labels

Each comment opens with one label, so the author can sort required from optional without guessing at tone.

| Internal | Label | Meaning to the author |
|---|---|---|
| `blocker` | `issue (blocking):` | Has to change before this merges |
| `important` | `issue:` | A real cost: fix it here or track it somewhere |
| `nit` | `nit:` | Take it or leave it |
| question | `question:` | The answer may be enough; no change assumed |
| `pre-existing` | `note:` in the body | Not caused by this PR, mentioned once |
| praise | `praise:` | Nothing to do |

## The review body

Short, and it carries what no inline comment can:

1. One sentence on what was reviewed and at which commit, in the author's terms.
2. The reason for the verdict, with the count of blocking items.
3. Findings with no line in the diff, each with its `path:line`.
4. Failing or pending checks, by name, or that the PR has none; a conflict with the base, and the files the base also changed.
5. Acceptance criteria that are not met or could not be verified, each quoted.
6. What was not checked, taken honestly from the coverage ledger. An unread caller is said, not hidden.
7. Pre-existing notes, one line each.

Leave out a section that has nothing in it.

## Examples

A blocking issue:

```text
issue (blocking): a retry after a timeout charges the card twice.
`charge()` runs before the idempotency key is stored (line 88), so when the gateway times out and the job retries, the lookup at line 71 misses and a second charge goes out.
Storing the key before the call, in the same transaction as the order row, closes it. A test that fails the first gateway call after the charge succeeded would catch this.
```

A question:

```text
question: is dropping the `tenant_id` filter here intended?
The description talks about pagination only, and the three other callers of `listInvoices` still pass it. If admin-only access is guaranteed upstream I could not find where.
```

A comment that should not be posted, and its replacement:

```text
Consider handling errors here, this could be a problem. Also maybe rename this variable?
```

It names no trigger and no effect, joins two unrelated points, and hides its weight.
Either it survives as this, or it is dropped:

```text
issue: a failed upload is reported to the user as success.
The `catch` at line 40 logs and falls through to `return { ok: true }`, so the UI shows the file as saved. Returning the error, or rethrowing, lets the existing toast at `UploadForm:112` show it.
```

A body:

```text
Reviewed the invoice pagination change at 3f9c2ab, reading the callers of `listInvoices` and the new cursor tests.

Requesting changes for one blocking issue (the dropped tenant filter). The other two comments are non-blocking.

Not checked: the mobile client's use of the old `page` parameter, which lives in another repository.
note: `formatCursor` already mishandles an empty result set on `main`; not caused by this PR.
```

## Do not post

- A restatement of what the code does.
- A style preference no linter or written rule of the repository enforces.
- A point another reviewer already made, without new evidence.
- `Consider` with no reason attached.
- A finding whose reachability you could not establish, written as a certainty. It is a question, or it is nothing.
