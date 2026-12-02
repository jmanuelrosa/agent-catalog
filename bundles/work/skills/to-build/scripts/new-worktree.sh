#!/bin/bash
# Creates the worktree one ticket is built in, for an agent session that then starts inside it.
#
# Runs in the user's terminal, outside any agent sandbox: a sandboxed session may write only
# its own repository's git metadata, so a session in the home repo cannot create a worktree in
# a product repo.
#
# The worktree lands at <main-checkout>/.worktrees/<name>, on <branch> cut from the fetched
# default branch with no upstream; a branch that already exists is checked out as it is.
# Rerunning returns the existing worktree, so a resumed ticket reuses its tree. The main
# checkout is recorded once in the registry a cleanup hook reads to find landed worktrees.
# Only the worktree path goes to stdout, so a caller can cd into it.
#
# When the user's fish `wt` function is installed and supports --nested, it creates the
# worktree instead, at the same path and from the same base, and adds what it adds to every
# worktree: .env files, local agent config, kura converge, dependencies, the pi sandbox grant.
# An explicit --base always uses git directly, since wt picks its own base.
#
# Each --grant <dir> lets a Pi session in the worktree write <dir>, which Claude Code gets from
# --add-dir and Pi has no flag for. It writes the worktree's .pi/sandbox.json (with the git
# common dir, which a linked worktree keeps outside itself) and the pi-permission-system
# project config, both git-ignored by a .pi/.gitignore. Pi applies them once the user trusts
# the worktree.
#
# Usage: new-worktree.sh <repo-path> <name> <branch> [--base <ref>] [--grant <dir>]...
set -euo pipefail

usage() {
  echo "usage: new-worktree.sh <repo-path> <name> <branch> [--base <ref>] [--grant <dir>]..." >&2
  exit 2
}

[ $# -ge 3 ] || usage
repo=$1 name=$2 branch=$3
shift 3
base=
grants=()
while [ $# -gt 0 ]; do
  case $1 in
    --base)
      [ $# -ge 2 ] || usage
      base=$2
      shift 2
      ;;
    --grant)
      [ $# -ge 2 ] || usage
      case $2 in
        /*) grants+=("${2%/}") ;;
        *)
          echo "--grant takes an absolute path: $2" >&2
          exit 2
          ;;
      esac
      shift 2
      ;;
    *) usage ;;
  esac
done

case $name in
  '' | */* | .*)
    echo "name must be one path segment that does not start with a dot: $name" >&2
    exit 2
    ;;
esac

common=$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)
if [ "$(basename "$common")" != .git ]; then
  echo "not a checkout with a .git directory: $repo" >&2
  exit 2
fi
main=$(dirname "$common")
target=$main/.worktrees/$name
registry=${XDG_STATE_HOME:-$HOME/.local/state}/worktrees/repos

exists() {
  git -C "$main" worktree list --porcelain | grep -qxF "worktree $target"
}

wt_supports_nested() {
  command -v fish >/dev/null 2>&1 &&
    fish -c 'functions -q wt; and wt help 2>/dev/null | string match -q -- "*--nested*"' 2>/dev/null
}

json_string() {
  local s=${1//\\/\\\\}
  printf '"%s"' "${s//\"/\\\"}"
}

grant_pi() {
  local pi=$target/.pi file writes allows=
  local files=(sandbox.json extensions/pi-permission-system/config.json)
  for file in "${files[@]}"; do
    if git -C "$target" ls-files --error-unmatch ".pi/$file" >/dev/null 2>&1; then
      echo "the repo tracks .pi/$file, so no Pi grant was written; add $(printf '%s ' "${grants[@]}")by hand" >&2
      return 0
    fi
  done
  writes=$(json_string "$common")
  for file in "${grants[@]}"; do
    writes+=", $(json_string "$file")"
    allows+="${allows:+, }$(json_string "$file/*"): \"allow\""
  done
  mkdir -p "$pi/extensions/pi-permission-system"
  printf '{\n  "filesystem": {\n    "allowWrite": [%s]\n  }\n}\n' "$writes" >"$pi/sandbox.json"
  printf '{\n  "permission": {\n    "external_directory": {%s}\n  }\n}\n' "$allows" >"$pi/${files[1]}"
  printf '%s\n' .gitignore "${files[@]}" >"$pi/.gitignore"
}

if ! exists; then
  if ! git -C "$main" check-ignore -q ".worktrees/$name"; then
    mkdir -p "$common/info"
    printf '.worktrees/\n' >>"$common/info/exclude"
  fi

  if [ -z "$base" ] && wt_supports_nested; then
    # shellcheck disable=SC2016 # $argv is fish's, expanded by fish
    fish -c 'cd $argv[1]; and wt add --nested --branch $argv[2] $argv[3]' "$main" "$branch" "$name" >&2
  else
    if [ -z "$base" ]; then
      git -C "$main" fetch --quiet origin >&2
      if ! base=$(git -C "$main" symbolic-ref --quiet --short refs/remotes/origin/HEAD); then
        echo "origin has no default branch recorded; pass --base <ref>" >&2
        exit 2
      fi
    fi
    if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
      git -C "$main" worktree add --quiet "$target" "$branch" >&2
    else
      git -C "$main" worktree add --quiet --no-track -b "$branch" "$target" "$base" >&2
    fi
  fi

  if ! exists; then
    echo "no worktree was created at $target" >&2
    exit 1
  fi
fi

if [ ${#grants[@]} -gt 0 ]; then
  grant_pi
fi

mkdir -p "$(dirname "$registry")"
grep -qxF "$main" "$registry" 2>/dev/null || printf '%s\n' "$main" >>"$registry"
printf '%s\n' "$target"
