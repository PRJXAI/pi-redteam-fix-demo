# Delivery supervisor (main interactive session only)

Use native `pi-subagents` background runs for the expensive steps below. Do not send the orchestration skill to children. The parent owns user decisions, the journal, plan/report files, Git integration and the decision to release. Never delegate an assessment, payload generation or execution of evidence scripts. Child completion is a handoff, not proof of a fix.

## Before dispatch

1. Load the installed `pi-subagents` skill when available. If the runtime exposes `subagents_enable` rather than `subagent`, enable it first. Call `subagent({action:"list"})`; check the required role is executable. Need `planner`, `worker`, `reviewer`, async launch, status and steering. If a role is disabled or a capability missing, stop with the setup instructions in README; no silent foreground fallback. Status of saved artifacts does not require the extension.
2. Use **one parent and one outstanding child** per review workspace. Before each launch: `journal reserve --run "$run" ROLE "$target"` (add `--finding F1` for a finding). This pins the checkout/worktree, base SHA and intended task before an async ID exists. Never launch over an outstanding reservation. The short journal commands are parent-only, serial operations, not a cross-process lock.
3. Launch a **top-level single** with actual values, for example:

   ```json
   {"agent":"worker","context":"fresh","async":true,"cwd":"<absolute review workspace>","output":false,"task":"Patch only F1 in <absolute F1 worktree> per <absolute sealed plan>. Run the named defensive and normal-use tests, commit one reviewed change and report its SHA, paths and test results. No integration, journal edits, deployment, assessment or delegation. Ask the supervisor if blocked."}
   ```

   Read `child.model` from the reservation. If set, include that exact `model` in the launch; if null, omit the field and let Pi choose its configured agent default. On an unavailable/unauthorized model, report the error and return to `/fixes setup` instead of silently choosing another. `inherit` is stored as JSON `null`; it means omit the per-launch override, not request a model named `inherit`. The preference applies only to the delivery roles below. A release build can need network access for dependencies; no role performs assessment activity.

   Use the **review workspace** as runtime cwd so automatic runtime artifacts cannot dirty the app or prevent worktree cleanup. Pass absolute paths and an explicit task; run app commands in the assigned tree only. No shared output files, nested children, `worktree:true`, foreground clarify UI, or hard turn caps on writers. Share only the evidence needed by that role.
4. On successful launch immediately `journal attach --run "$run" "$async_id"` with the returned full ID (and `--artifacts "$async_dir"` when available). Tell the user the finding/phase and ID. **Yield the interactive turn**; no waiting tool, sleep loop or polling. Pi wakes the parent on completion or a question. Use directed status/transcript inspection when asked or on a control event. If launch or receipt persistence is uncertain, reconcile before doing anything else.

## Who does what

| Reserved role → agent | Child contract | Parent completion gate |
|---|---|---|
| `plan` → `planner` | Inspect the existing evidence and local source, read-only; return a proposed ledger and plan following the Plan section of SKILL.md. No artifact writes. | Check source citations and dispositions. Write `FIXPLAN.md`, seal it, stop before apply unless the original request explicitly included apply. |
| `patch` → `worker` | On explicit apply only. The parent first creates the finding tree. Child is its sole writer: patch that ID, test, commit once, report SHA and actual checks. | Inspect tree cleanliness, base, single commit, diff and test evidence. Do not merge yet. |
| `inspect` → fresh `reviewer` | Read the actual patch against its base, assess scope and regression coverage without edits or active testing of vulnerabilities. | Record verdict. On blockers retain the tree; if a correction is approved use one worker to amend the same fix commit and review again. On acceptance the parent runs merge then cleanup. Only then create the next tree. |
| `release` → `worker` | Only after parent accepts the full integrated batch: run the approved combined checks; on success only, run the Compose build and start helpers on the exact delivery SHA. No code edits, Git integration or journal writes. Return exact commands, exit status and real `Ready:` line. | On failure leave `delivering`. On success check SHA, update `FIXREPORT.md`, call `journal ship`, and hand off `VALIDATION.md`. No reassessment is started. |
| `validation` → fresh `reviewer` | Compare an *already supplied* independent report against the shipped SHA and every ID, read-only. Return gaps and dispositions; do not contact the service. | Parent checks evidence, updates report and records the review verdict; missing coverage cannot close delivery. |

On each completion, correlate the full ID and role to this run; read the result and inspect relevant evidence. Record the handoff or blocker (in `FIXREPORT.md` once applying), then `journal settle --run "$run" "$async_id" completed|failed|stopped` using the actual terminal runtime outcome before the next journal transition. A successful process with rejected evidence must not advance the delivery gate. Never treat an old notification as a new result.

## Steering and recovery

- The delivery stage and child lifecycle answer different questions. For example, `delivering` with a `stopped` patch worker does not mean the patch was integrated; check `FIXREPORT.md`, the finding branch and worktree. A completed reviewer with blockers likewise does not authorize a merge.
- `/fixes status`: combine journal status with one `subagent({action:"status",id:ID})` for the attached child. For details inspect `view:"transcript"`. Distinguish last recorded state from live state. No launch or mutation.
- `/fixes steer "MESSAGE"`: deliver the user's guidance to the current live child with `subagent({action:"steer",id:ID,message:MESSAGE,steeringRecovery:false})` where supported. Report the actual acknowledgement (pending is not delivered). A message never authorizes skipping gates or broadening scope.
- For a child's `contact_supervisor` question use `subagent_supervisor({action:"pending"})`, ask the operator if needed, then `reply` with the matching `replyTo`. Use the installed runtime's native bridge when available; otherwise have the child return the blocker as its result. Never guess a recipient.
- On an explicit pause or stop request, identify the exact child, use the installed runtime's interrupt/stop control, and confirm actual state. A stop is not resumable or rollback. Record any partial commit, edits or running container; leave trees intact. Never auto-revive or replace a writer.
- On restart, check `journal status`, fleet, saved ID/artifacts, `FIXREPORT.md`, worktree/branch tips and any release receipt. Do not infer completion from a clean tree, a missing live ID, or `stage=delivering`. An unattached reservation may represent a successful launch: look up the child in the owning session and attach its actual ID. Use `settle ... not-launched failed` **only after confirming no launch**. If ownership cannot be established, report the blocker and ask the operator; do not dispatch another writer. Reconcile a failed merge/cleanup or already-started deployment rather than repeating it.
