#!/usr/bin/env bash
# Hashes file content and paths, never commits, so evidence checked on an uncommitted tree still matches once it is committed.
set -euo pipefail

worktree=${1:?usage: tree-fingerprint.sh <worktree>}

paths=$(
  git -C "$worktree" ls-files -z --cached --others --exclude-standard |
    sort -zu |
    while IFS= read -r -d '' path; do
      if [ -f "$worktree/$path" ]; then printf '%s\n' "$path"; fi
    done
)

if [ -z "$paths" ]; then
  git -C "$worktree" hash-object --stdin </dev/null
  exit
fi

hashes=$(printf '%s\n' "$paths" | git -C "$worktree" hash-object --stdin-paths)
paste <(printf '%s\n' "$paths") <(printf '%s\n' "$hashes") | git -C "$worktree" hash-object --stdin
