---
name: finding-worktree
description: Isolate a reviewed finding in its own local Git branch and worktree, integrate its tested commit, and retire the merged worktree. Use during finding-by-finding delivery.
---

Resolve `scripts/worktree.sh` relative to this skill. Requires Bash and Git ≥2.31. Use the root of a clean checkout and the explicitly selected, currently checked-out delivery branch (not detached HEAD). Never switch branches, push, stash or discard someone else's changes. Keep this checkout exclusively reserved for the delivery until it finishes.

```sh
# From the review workspace; set repo and delivery_branch to the saved values.
script="$PWD/.pi/skills/finding-worktree/scripts/worktree.sh"
wt=$("$script" create "$repo" "$delivery_branch" F1)
# Work only in "$wt". Stage explicit files, inspect the staged diff, test,
# and make one reviewed commit on its fix branch. No changes to integrate? Stop.
"$script" merge "$repo" "$delivery_branch" F1
"$script" cleanup "$repo" "$delivery_branch" F1
```

During supervised delivery the parent runs `create`, gives the returned absolute path to one background patch worker, then waits for its terminal result and a fresh code review before running `merge` and `cleanup`. Keep runtime artifacts in the review workspace, never in this tree.

Process IDs serially so each new branch starts on the last integrated commit. `create` reserves `fix/<delivery-branch>/F1` and a sibling directory `<checkout>.fix-F1`; it does not reuse collisions. `merge` fast-forwards only a single commit directly on the delivery tip. `cleanup` checks worktree identity, cleanliness and ancestry before removing the worktree and deleting the local fix branch. Ignored build products in the disposable worktree may be removed; keep evidence and anything valuable elsewhere.

On test, merge or cleanup failure, stop and report paths, branch and SHAs. Safe inspection from the review workspace: `git -C "$repo" worktree list` shows registered trees; `git -C "$wt" status --short --branch` shows the retained tree's state if it still exists. Check the attached child has finished before changing either checkout. Don't force-delete, reset or automatically resolve conflicts. If merge succeeded but cleanup was interrupted, inspect `git worktree list` and branch state; retry cleanup only if the registered tree remains intact. No remote operations.
