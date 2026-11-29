#!/usr/bin/env bash
# One finding at a time, fast-forwarding the selected local delivery branch.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 4 || ( $# == 5 && ( $1 == merge || $1 == rebase ) ) ]] || fail 'Usage: worktree.sh create|merge|rebase|cleanup REPO DELIVERY_BRANCH F<number> [REVIEWED_SHA for merge | ONTO for rebase]'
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
  rebase)
    # A lane that patched an older tip moves its one reviewed commit onto the current
    # integration tip so merge can still fast-forward. A lane whose base is not an
    # ancestor of the tip stops here: retain the tree and review the divergence.
    owned_tree
    onto=${5:-$(g rev-parse HEAD)}
    g rev-parse --verify --quiet "$onto" >/dev/null || fail 'Unknown commit to rebase onto'
    [[ $(w rev-list --count "^refs/heads/$target" "refs/heads/$branch") == 1 ]] ||
      fail 'Expected exactly one lane commit ahead of the delivery branch'
    if [[ $(w rev-parse "$branch^") != "$onto" ]]; then
      g merge-base --is-ancestor "$branch^" "$onto" || fail 'Lane base is not an ancestor of the delivery tip; tree retained for review'
      w rebase --onto "$onto" "$branch^" "$branch" >&2
    fi
    w rev-parse HEAD
    ;;
  cleanup)
    # Cleanup is idempotent and never force-deletes. A container can leave build products
    # the current user cannot unlink: Git then removes the registration but not the
    # directory. The merged branch is retired either way, and cleanup keeps reporting the
    # retained tree until the operator deletes that directory.
    registered() { g worktree list --porcelain | grep -qF "worktree $wt"; }
    if [[ -f $wt/.git && ! -L $wt ]] && registered; then
      owned_tree
      g merge-base --is-ancestor "refs/heads/$branch" HEAD || fail 'Branch not merged; retaining worktree'
      if g worktree remove "$wt"; then
        g branch -d -- "$branch"
      else
        g worktree prune
        g branch -d -- "$branch"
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
