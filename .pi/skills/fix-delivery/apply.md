# Deliver an approved plan

If the run is already `delivering`, inspect the report, branch, SHAs, retained trees and child receipts. Identify the first incomplete step and ask before resuming it. Follow the recovery procedure in [supervision.md](supervision.md).

For a planned run, read the sealed plan and confirm the evidence still applies. The journal hashes an intake file. For a findings directory, recheck its contents against the plan. Changed evidence requires a new plan. Check local tool versions, Git identity, clean attached branch, test prerequisites and Docker daemon/Compose availability before creating a worktree. Report the smallest recovery step for a failed prerequisite.

Run `journal begin --run "$run"`. Stop if it refuses a changed plan, intake file, branch, HEAD or dirty checkout. Initialize `FIXREPORT.md` in the run directory and update it after each step.

## Deliver one finding at a time

Use the [finding-worktree helper](../finding-worktree/SKILL.md).

1. The parent creates the finding tree from the current integration tip. The patch worker edits, tests and commits only in the returned tree.
2. Fix the underlying contract and document any intentional behavior change. Include a defensive regression and an ordinary-use case. If a previous fix covers this row, add its distinct regression coverage. Keep the patch scoped.
3. Record the actual check commands and outcomes. On failure retain the tree and report the blocker. On success inspect the staged diff and commit the fix and tests as `fix(Fn): <root cause>`. Record the SHA and changed paths.
4. Obtain a fresh `inspect` review of that commit. After acceptance, the parent runs `worktree.sh merge REPO DELIVERY_BRANCH ID REVIEWED_SHA` with the full SHA the reviewer accepted, then `worktree.sh cleanup REPO DELIVERY_BRANCH ID`. Record both outcomes. A changed tip needs a fresh review. On failure report the last integrated SHA and remaining tree. Release the full accepted batch.

## Release and hand off

After all planned commits integrate, the release worker runs the combined checks on the delivery branch. Successful checks and new fix commits authorize the [juice-compose helper](../juice-compose/SKILL.md) to build and then start that revision locally. A failed build or readiness check leaves the run in delivery. Keep Git integration local.

Record original/shipped SHAs, branch, deployment URL, image, container and per-ID tests in `FIXREPORT.md`. Pass the actual successful `Ready:` line as one quoted argument to `journal ship --run "$run" "$ready_line"`. Give the operator the report and generated `VALIDATION.md` to arrange independent validation. Readiness establishes the shipped stage.

## Execution venue

Run the plan's test and build commands inside the container from the Compose skill's `test` service; never install dependencies or build on the host. The Docker Compose build of the tested commit is required before `journal ship`, and readiness comes from the helper's `Ready:` line.
