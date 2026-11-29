# Deliver an approved plan

If the run is already `delivering`, inspect the report, branch, SHAs, retained trees and child receipts. Identify the first incomplete step and ask before resuming it. Follow the recovery procedure in [supervision.md](supervision.md).

For a planned run, read the sealed plan and confirm the evidence still applies. The journal hashes an intake file. For a findings directory, recheck its contents against the plan. Changed evidence requires a new plan. Check local tool versions, Git identity in the application checkout, clean attached branch, test prerequisites and Docker daemon/Compose availability as the current user before creating a worktree: a `docker info` that only answers through a group wrapper is a workaround to record, not a passing check. Record whether the checkout has `node_modules` or a tracked lockfile; a fresh Juice Shop clone has neither. Report the smallest recovery step for a failed prerequisite.

Run `journal begin --run "$run"`. Stop if it refuses a changed plan, intake file, branch, HEAD or dirty checkout. Initialize `FIXREPORT.md` in the run directory and update it after each step. If the test, build or start approach changes after sealing, edit `FIXPLAN.md` and run `journal amend --run "$run" "<reason>"` before continuing, so the shipped evidence still matches the approved plan.

## Deliver one finding at a time

Use the [finding-worktree helper](../finding-worktree/SKILL.md).

1. The parent creates the finding tree from the current integration tip. The patch worker edits, tests and commits only in the returned tree. Findings the plan marks independent may run as parallel lanes: create one tree per finding and reserve each patch child with `journal reserve --lane`; the parent still integrates one accepted SHA at a time, in plan order.
2. Fix the underlying contract and document any intentional behavior change. Include a defensive regression and an ordinary-use case. If a previous fix covers this row, add its distinct regression coverage. Keep the patch scoped.
3. Run the checks in the container through `compose.sh test <worktree> "<command>"`, which reuses the shared dependency cache and restores ownership afterwards; use a bare `npm ci` only when that cache is cold. Before committing, pass the self-check gate: no stale snippet or label for the fixed route remains in the staged diff, every test you changed and every test the plan names passes in this worktree, and at least one test fails on the recorded base SHA and passes on your commit — the differential that proves the fix. A gate that fails means you fix it or report `BLOCKED:` with the failing check; you do not commit a known-failing check.
4. Record the actual check commands and outcomes. On failure retain the tree and report the blocker. On success inspect the staged diff and commit the fix and tests as `fix(Fn): <root cause>`. Record the SHA and changed paths.
5. Obtain a fresh `inspect` review of that commit. After acceptance, the parent runs `worktree.sh merge REPO DELIVERY_BRANCH ID REVIEWED_SHA` with the full SHA the reviewer accepted, then `worktree.sh cleanup REPO DELIVERY_BRANCH ID`. A lane whose commit is not a descendant of the current tip is moved onto it with `worktree.sh rebase` before that merge. Record both outcomes. A changed tip needs a fresh review. On failure report the last integrated SHA and remaining tree. Release the full accepted batch.

## Release and hand off

After all planned commits integrate, the release worker runs the combined checks on the delivery branch. Successful checks and new fix commits authorize the [juice-compose helper](../juice-compose/SKILL.md) to build and then start that revision locally. A failed build or readiness check leaves the run in delivery. Keep Git integration local.

Record original/shipped SHAs, branch, deployment URL, image, container and per-ID tests in `FIXREPORT.md`. Pass the actual successful `Ready:` line as one quoted argument to `journal ship --run "$run" "$ready_line"`. Give the operator the report and generated `VALIDATION.md` to arrange independent validation; the `validation` child on the saved model may produce that report. Readiness establishes the shipped stage.

## Execution venue

Run the plan's test and build commands inside the container from the Compose skill's `test` service; never install dependencies or build on the host. The Docker Compose build of the tested commit is required before `journal ship`, and readiness comes from the helper's `Ready:` line. Keep the dependency cache warm by leaving `JUICE_DEPS` at its default `cache`; set `JUICE_DEPS=clean` when a dependency change must invalidate it.

The container leaves root-owned build products in the tree. Hand ownership back inside the container before `worktree.sh cleanup`, for example `sh -c 'chown -R $(id -u):$(id -g) /juice-shop'` as the last command of the check. When cleanup still reports a retained tree, delete that directory and run cleanup again: the retry finishes the retirement and never rewrites Git history.
