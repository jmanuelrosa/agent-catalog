# Host commands

Read-only calls first, then the one write.
`<dir>` is a directory of this review under the session's temporary directory.
Every JSON payload is written to a file with the file tool and passed with `--input`; PR-authored text never appears in a command line.

## GitHub

### Read

```bash
gh api user --jq .login
gh pr view <ref> --json number,url,title,body,author,state,isDraft,baseRefName,baseRefOid,headRefName,headRefOid,isCrossRepository,mergeable,mergeStateStatus,additions,deletions,changedFiles,files,commits,closingIssuesReferences,reviewDecision,latestReviews,statusCheckRollup
gh pr checks <ref> --json name,bucket,state,workflow,link
gh pr diff <ref> > <dir>/pr.diff
```

`<ref>` is the URL or the number; add `-R <owner>/<repo>` for a number outside the repository.
`gh pr checks` exits non-zero when a check failed or is pending, which is an answer and not an error.

Threads with their resolution state need GraphQL:

```bash
gh api graphql -F owner=<owner> -F name=<repo> -F number=<n> -f query='
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100) {
        nodes {
          isResolved isOutdated path line
          comments(first: 20) { nodes { databaseId author { login } body } }
        }
      }
    }
  }
}'
```

The user's own earlier reviews, with the commit each one was made at:

```bash
gh api repos/<owner>/<repo>/pulls/<n>/reviews --paginate
```

Keep the entries whose `user.login` is the authenticated login.
One in state `PENDING` is a draft the user started in the browser: stop and tell them, since GitHub allows one pending review per person and this skill never deletes theirs.

### Checkout

```bash
git fetch origin pull/<n>/head
git rev-parse FETCH_HEAD
git worktree add --detach <dir>/wt <verified-head-sha>
```

The `pull/<n>/head` ref exists for fork PRs too, so no fork remote is added.
Run the checkout only if `FETCH_HEAD` equals the head SHA used for the pinned diff and you verified that no checkout hook or external content filter would run. Otherwise use the diff-only path. Never follow a symlink from the PR checkout when reading review evidence.

What the base did since the branch point, run after the worktree exists because it moves `FETCH_HEAD`:

```bash
git fetch origin <base-branch>
git -C <dir>/wt rev-list --count HEAD..FETCH_HEAD
git -C <dir>/wt diff --name-only HEAD...FETCH_HEAD
```

The count is how far behind the head is.
The file list is what the base changed; its overlap with the PR's changed files is where the reviewed diff may not be what merges.
The same three commands serve GitLab.
Outside the repository, clone first: `git clone --filter=blob:none --no-checkout <clone-url> <dir>/repo`, then run the three commands with `git -C <dir>/repo`.

### Publish

`<dir>/review.json`:

```json
{
  "commit_id": "<head SHA the review was made at>",
  "event": "COMMENT",
  "body": "<review body>",
  "comments": [
    { "path": "src/a.ts", "line": 42, "side": "RIGHT", "body": "<comment>" },
    { "path": "src/b.ts", "start_line": 10, "start_side": "RIGHT", "line": 14, "side": "RIGHT", "body": "<comment>" }
  ]
}
```

```bash
gh api --method POST repos/<owner>/<repo>/pulls/<n>/reviews --input <dir>/review.json --jq '{id, state, html_url}'
gh api repos/<owner>/<repo>/pulls/<n>/reviews/<id>/comments --jq length
```

- `event` is `APPROVE`, `REQUEST_CHANGES` or `COMMENT`; the last two need a non-empty `body`.
- `line` is the line number in the file at `commit_id` with `side: RIGHT`, or the old line number with `side: LEFT` for a deleted line.
- One anchor outside the diff's hunks rejects the whole review. Before posting, check every anchor against `<dir>/pr.diff` and move any that fails into the body.
- The second command is the read-back: its count must equal the number of comments sent.

A reply in an existing thread, used by a re-review:

```bash
gh api --method POST repos/<owner>/<repo>/pulls/<n>/comments/<comment-id>/replies --input <dir>/reply-<comment-id>.json
```

### What changed since a reviewed SHA

```bash
git -C <dir>/wt merge-base --is-ancestor <reviewed-sha> HEAD
git -C <dir>/wt diff <reviewed-sha> HEAD
git -C <dir>/wt range-diff <base-sha> <reviewed-sha> HEAD
```

The first succeeds when commits were added on top: the second is then the delta.
When it fails the branch was rewritten: the third shows which commits changed in content, and an output with every pair marked `=` is a pure rebase.
If the reviewed SHA can no longer be fetched, review the whole PR again and say why.

## GitLab

`glab` can hold several authenticated hosts.
Inside the repository it selects by the remote; anywhere else pass `-R <full project URL>` to `glab mr` and `--hostname <host>` to `glab api`, and replace `:id` with the URL-encoded project path.

### Read

```bash
glab api user
glab mr view <iid> --output json
glab mr diff <iid> --raw > <dir>/mr.diff
glab api "projects/:id/merge_requests/<iid>/discussions" --paginate
glab api "projects/:id/merge_requests/<iid>/draft_notes"
```

The view carries `author.username`, `state`, `draft`, `source_branch`, `target_branch`, `sha`, `diff_refs` (`base_sha`, `start_sha`, `head_sha`), `detailed_merge_status`, `has_conflicts` and `head_pipeline`.
A null `head_pipeline` is `no checks configured`.
A discussion's notes carry `resolved`, `author.username` and, for a diff note, `position`.
If the last call returns any draft note, the user has a review in progress: stop and tell them, because publishing sends every pending draft of theirs, not only the ones written here.

### Checkout

```bash
git fetch origin refs/merge-requests/<iid>/head
git rev-parse FETCH_HEAD
git worktree add --detach <dir>/wt <verified-head-sha>
```

Use the same head verification, filter check and symlink boundary as for GitHub.

### Publish

One draft note per comment, each from its own file, then one publish call that carries the body and the review state.

`<dir>/note-1.json`:

```json
{
  "note": "<comment>",
  "position": {
    "position_type": "text",
    "base_sha": "<diff_refs.base_sha>",
    "start_sha": "<diff_refs.start_sha>",
    "head_sha": "<diff_refs.head_sha>",
    "old_path": "src/a.ts",
    "new_path": "src/a.ts",
    "new_line": 42
  }
}
```

```bash
glab api --method POST "projects/:id/merge_requests/<iid>/draft_notes" --input <dir>/note-1.json
glab api --method POST "projects/:id/merge_requests/<iid>/draft_notes/bulk_publish" --input <dir>/publish.json
glab mr approve <iid> --sha <head-sha>
```

- An added line takes `new_line` only, a removed line `old_line` only, and an unchanged line inside a hunk takes both.
- `publish.json` is `{"note": "<review body>", "reviewer_state": "requested_changes"}`, or `"reviewed"` for a comment. It records no approval.
- Run the approve command only for an approve verdict, after the publish; `--sha` makes it fail if the head moved.
- Draft notes are private until published. If creating one fails, publish nothing: list the drafts already created, delete those (`--method DELETE .../draft_notes/<id>`), and report the failure.
- Read back with the discussions call and match the count.
