---
name: finding-worktree
description: Use for a requested Git worktree operation on one approved finding. Create its tree, move a lane commit onto the tip, merge a reviewed SHA or clean up after merge. Planning belongs to fix-delivery.
---

Use Bash and Git ≥2.31. Supply the root of the clean source checkout and the delivery branch already checked out there. Reserve this checkout for the delivery. Keep reports and runtime artifacts in the review workspace.

```sh
script="$PWD/.pi/skills/finding-worktree/scripts/worktree.sh"
wt=$("$script" create "$repo" "$delivery_branch" "$id")
```

For a create request, return the absolute path and hand it to the patch worker. The worker stages scoped files, checks the diff, tests and commits once. Parallel findings each get their own tree, created from the same tip; they never share one. For integration, the helper takes five arguments in order: `merge REPO DELIVERY_BRANCH ID REVIEWED_SHA`. Use the full SHA from the accepted independent review. If the current tip differs, retain the tree and have the reviewer inspect that tip. When a lane patched an older tip, `rebase REPO DELIVERY_BRANCH ID [ONTO]` moves its single reviewed commit onto the current tip and prints the new SHA; run it before that merge. A lane whose base is not an ancestor of the tip stops with the tree retained.

```sh
"$script" rebase "$repo" "$delivery_branch" "$id" &&
  "$script" merge "$repo" "$delivery_branch" "$id" "$reviewed_sha" &&
  "$script" cleanup "$repo" "$delivery_branch" "$id"
```

Only clean up after merge succeeds. Create the next finding tree after cleanup so it starts at the integrated tip; parallel lanes are the exception, created together before integration. Each ID (for example `F1`) gets a new local `fix/<delivery-branch>/<id>` branch and sibling `<checkout>.fix-<id>` tree. A collision stops creation. Merge requires one commit directly on the delivery tip. Cleanup checks identity, cleanliness and ancestry. Ignored build products in the disposable tree can be removed.

On failure, retain the tree and report the branch, paths and SHAs. Check that its child has finished. Inspect with `git -C "$repo" worktree list` and `git -C "$wt" status --short --branch`. A changed commit requires fresh review. Cleanup is idempotent and never force-deletes: when a container leaves build products the current user cannot unlink, Git removes the registration but not the directory, so cleanup retires the branch and reports `Retained tree <path>` with a non-zero exit. Delete that directory and run cleanup again; the retry reports the step complete. Keep recovery local and preserve existing work. Never force-delete, reset, stash, switch branches or push.
