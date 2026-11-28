#!/usr/bin/env bash
# One finding at a time, fast-forwarding the selected local delivery branch.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 4 || ( $# == 5 && $1 == merge ) ]] || fail 'Usage: worktree.sh create|merge|cleanup REPO DELIVERY_BRANCH F<number> [REVIEWED_SHA for merge]'
op=$1
repo=$(cd -- "$2" && pwd -P)
target=$3
id=$4
[[ $id =~ ^F[1-9][0-9]*$ ]] || fail 'Expected a finding ID like F1'
[[ $(git -C "$repo" rev-parse --show-toplevel) == "$repo" ]] || fail 'Specify the checkout root'
[[ $(git -C "$repo" symbolic-ref --short HEAD) == "$target" ]] || fail 'Wrong delivery branch'
branch="fix/$target/$id"
wt="${repo}.fix-$id"
g() { git -C "$repo" "$@"; }
w() { git -C "$wt" "$@"; }
clean() {
  local changes
  changes=$(git -C "$1" status --porcelain --untracked-files=all) || return 1
  [[ -z $changes ]] || fail "Uncommitted changes in $1"
}
owned_tree() {
  [[ -f $wt/.git && ! -L $wt ]] || fail "Missing linked worktree: $wt"
  [[ $(w rev-parse --show-toplevel) == "$wt" && $(w symbolic-ref --short HEAD) == "$branch" ]] || fail 'Unexpected worktree or branch'
  [[ $(w rev-parse --path-format=absolute --git-common-dir) == "$(g rev-parse --path-format=absolute --git-common-dir)" ]] || fail 'Unrelated checkout'
  clean "$wt"
}
clean "$repo"
case $op in
  create)
    [[ ! -e $wt && ! -L $wt ]] || fail "Path already exists: $wt"
    g worktree add -b "$branch" "$wt" HEAD >&2
    printf '%s\n' "$wt"
    ;;
  merge)
    owned_tree
    # A reviewed, single-parent fix commit on the current delivery tip. If the
    # delivery branch moved, stop rather than silently merging divergent code.
    tip=$(w rev-parse HEAD)
    [[ ${5-$tip} == "$tip" ]] || fail 'Worktree changed since review; retain the tree and review its current commit'
    [[ $(w show -s --format=%P "$tip") == "$(g rev-parse HEAD)" ]] || fail 'Expected one fix commit directly on the delivery tip; worktree retained'
    g merge --ff-only "$tip"
    ;;
  cleanup)
    # Cleanup is idempotent and never force-deletes. A container can leave root-owned
    # build products: git then removes the worktree registration but not the directory,
    # so report the retained tree and finish after the operator deletes it.
    if [[ -f $wt/.git && ! -L $wt ]]; then
      owned_tree
      g merge-base --is-ancestor "refs/heads/$branch" HEAD || fail 'Branch not merged; retaining worktree'
      if g worktree remove "$wt"; then
        g branch -d -- "$branch"
      else
        g worktree prune
        fail "Worktree registration removed; delete $wt then re-run cleanup for $id"
      fi
    elif [[ -e $wt ]]; then
      g worktree prune
      if g rev-parse --verify --quiet "refs/heads/$branch" >/dev/null; then
        g merge-base --is-ancestor "refs/heads/$branch" HEAD || fail 'Branch not merged; retaining worktree'
        g branch -d -- "$branch"
      fi
      fail "Retained tree $wt: delete it to finish cleanup for $id"
    elif g rev-parse --verify --quiet "refs/heads/$branch" >/dev/null; then
      g merge-base --is-ancestor "refs/heads/$branch" HEAD || fail 'Branch not merged; retaining worktree'
      g branch -d -- "$branch"
    else
      printf 'Cleanup already complete for %s\n' "$id"
    fi
    ;;
  *) fail "Unknown action: $op" ;;
esac
