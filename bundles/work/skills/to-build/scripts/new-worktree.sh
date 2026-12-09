#!/bin/bash
# Creates the worktree one ticket is built in.
#
# A sandboxed session cannot run it: the fetch needs credentials the sandbox hides, and the
# checkout writes lockfiles the sandbox refuses. So it runs either in the user's terminal, or
# as `work-worktree`, a copy the user's machine installs where no sandbox can write and which
# every harness runs outside its sandbox when called by that bare name.
#
# Under that name an agent drives it unsandboxed, so it narrows to plain git: it never hands
# off to wt (which installs dependencies and so runs package scripts), refuses --grant (which
# widens a later Pi session's sandbox), refuses a checkout whose own git config names a program
# git would run, and runs git with hooks and fsmonitor off.
#
# The worktree lands at <main-checkout>/.worktrees/<name>, on <branch> cut from the fetched
# default branch with no upstream; a branch that already exists is checked out as it is.
# Rerunning returns the existing worktree, so a resumed ticket reuses its tree. The main
# checkout is recorded once in the registry a cleanup hook reads to find landed worktrees.
# Only the worktree path goes to stdout, so a caller can cd into it.
#
# An SSH key does not reliably reach a command an agent runs, so when gh is logged in to
# origin's host the fetch goes over HTTPS with gh's credential helper instead, for that one
# command and with nothing written to any config, the way deliver pushes.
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
unsandboxed=false
[ "$(basename "$0")" = work-worktree ] && unsandboxed=true
while [ $# -gt 0 ]; do
  case $1 in
    --base)
      [ $# -ge 2 ] || usage
      base=$2
      shift 2
      ;;
    --grant)
      [ $# -ge 2 ] || usage
      if $unsandboxed; then
        echo "--grant is refused under work-worktree; pass it from your own terminal" >&2
        exit 2
      fi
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

git_() {
  git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c protocol.ext.allow=never \
    -c submodule.recurse=false -c fetch.recurseSubmodules=false "$@"
}

common=$(git_ -C "$repo" rev-parse --path-format=absolute --git-common-dir)
if [ "$(basename "$common")" != .git ]; then
  echo "not a checkout with a .git directory: $repo" >&2
  exit 2
fi
main=$(dirname "$common")

if $unsandboxed; then
  runs_program='^(core\.(sshcommand|gitproxy|askpass)|credential\..*|filter\..*|remote\..*\.(uploadpack|receivepack))$'
  if keys=$(git_ -C "$main" config --local --includes --name-only --list | grep -iE "$runs_program"); then
    echo "refusing to run git outside the sandbox: $main's own config sets ${keys//$'\n'/ }; run new-worktree.sh from your own terminal" >&2
    exit 2
  fi
fi
target=$main/.worktrees/$name
registry=${XDG_STATE_HOME:-$HOME/.local/state}/worktrees/repos

https_fetch=()
fetch_over_https_with_gh() {
  local url host
  url=$(git_ -C "$main" remote get-url origin) || return 0
  case $url in
    *://*) host=${url#*://} host=${host#*@} host=${host%%[:/]*} ;;
    *:*) host=${url%%:*} host=${host#*@} ;;
    *) return 0 ;;
  esac
  command -v gh >/dev/null 2>&1 && gh auth token --hostname "$host" >/dev/null 2>&1 || return 0
  https_fetch=(
    -c "url.https://$host/.insteadOf=git@$host:"
    -c "url.https://$host/.insteadOf=ssh://git@$host/"
    -c credential.helper=
    -c "credential.helper=!gh auth git-credential"
  )
}

exists() {
  grep -qxF "worktree $target" <<<"$(git_ -C "$main" worktree list --porcelain)"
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
    if git_ -C "$target" ls-files --error-unmatch ".pi/$file" >/dev/null 2>&1; then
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
  if ! git_ -C "$main" check-ignore -q ".worktrees/$name"; then
    mkdir -p "$common/info"
    printf '.worktrees/\n' >>"$common/info/exclude"
  fi

  if [ -z "$base" ] && ! $unsandboxed && wt_supports_nested; then
    # shellcheck disable=SC2016 # $argv is fish's, expanded by fish
    fish -c 'cd $argv[1]; and wt add --nested --branch $argv[2] $argv[3]' "$main" "$branch" "$name" >&2
  else
    if [ -z "$base" ]; then
      fetch_over_https_with_gh
      if ! git_ ${https_fetch[@]+"${https_fetch[@]}"} -C "$main" fetch --quiet origin >&2; then
        echo "could not fetch origin, so no branch or worktree was created" >&2
        exit 1
      fi
      if ! base=$(git_ -C "$main" symbolic-ref --quiet --short refs/remotes/origin/HEAD); then
        echo "origin has no default branch recorded; pass --base <ref>" >&2
        exit 2
      fi
    fi
    if git_ -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
      git_ -C "$main" worktree add --quiet "$target" "$branch" >&2
    else
      git_ -C "$main" worktree add --quiet --no-track -b "$branch" "$target" "$base" >&2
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
