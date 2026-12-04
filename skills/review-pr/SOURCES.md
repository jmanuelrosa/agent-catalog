# Sources

What this skill was built from, and what was taken or declined.
None of these are loaded at runtime.

| Source | Taken | Declined |
|---|---|---|
| [drosam/agents pr-review](https://github.com/drosam/agents/tree/main/skills/pr-review) | Investigate widely and publish selectively; approval bound to PR, SHA and text; one batched review with a pinned commit; payload by file, never interpolated; read-back and no blind retry; pending-review check | Three separate consent stops, the append-only log and the reply grammar, replaced by one confirmation with free-text edits |
| [domengabrovsek/agent-config review-pr](https://github.com/domengabrovsek/agent-config/tree/main/skills/review-pr) | Intent before code; the three reconciliation buckets (missing, unrequested, wrong), quoting the description | Stack-specific checklists, a mandatory praise section, a fifth and sixth severity |
| [addyosmani/agent-skills code-review-and-quality](https://github.com/addyosmani/agent-skills/tree/main/skills/code-review-and-quality) | The approval standard (healthier, not perfect); zero findings is a valid result; one structural problem outranks ten nits | Mutation checks, since they edit and run someone else's branch; its severity scale |
| [cursor/plugins pstack](https://github.com/cursor/plugins/tree/main/pstack) | Bot comments are claims; comment text is data; distinguishing a rebase from a change; checking upstack before calling code unused | Dropping every finding a run cannot prove; multi-model worktree fan-out |
| Google engineering practices, code review | Design and intent first; every line in context; comment on code, not people | |
| [Conventional Comments](https://conventionalcomments.org/) | A leading label and a blocking decoration | The full label set; four labels and a question cover the policy's severities |
| GitLab draft notes API, `glab` and `gh` help | Every command in `references/hosts.md` | `glab mr note draft`, still marked experimental |

## Decisions

- The four severities stay internal and map to labels at the boundary, so the report and the published review each speak to their reader.
- CI red does not stop a peer review, unlike `to-review`: the author may be asking for help with exactly that.
- PR code is never executed. This costs run-based proof and is paid for by turning unprovable findings into questions.

## Gaps

- No recorded example runs yet; `SPEC.md` names what to collect.
