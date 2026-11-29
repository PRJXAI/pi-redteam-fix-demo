# Supervise a Pi background job

The interactive parent owns approvals, journal transitions, report files and Git integration. Give each child one role, its input paths and its required result. Supply completed assessment evidence as data. Children never delegate, run evidence scripts or conduct assessments.

## Dispatch and yield

1. On first dispatch in this session, load the installed `pi-subagents` skill if available. Confirm the `subagent` tool is callable here, then call `subagent({action:"list",options:{capabilities:true}})`. Check that the mapped agent can execute in the current workspace; `journal agents` reports the roles setup provides and whether a project agent is provided, customized or missing. If unavailable, use the setup steps in the review workspace's `llms.txt`. Journal-only status works independently.
2. Run `journal reserve --run "$run" ROLE "$target"`, adding `--finding F1` for patch or inspect. Use one parent and one outstanding primary reservation per workspace. On an existing reservation, reconcile it before launching anything. `journal next --run "$run"` prints the exact next command for the saved stage; ask the journal rather than guessing.
3. Launch one fresh top-level async child. Set its runtime cwd to the review workspace and pass the absolute checkout or worktree for app commands. Use the tree the parent created and omit Pi's `worktree:true` option. Let writers finish their assigned checks. Set `model` to the reserved `child.model` when present, verbatim including any thinking-level suffix; that value is the picker's saved delivery preference, the workspace's only model source — the repository pins no model id. Omit it for `null` (inherit). If the selected model is unavailable, report the error and point to `/fixes setup`.

   ```json
   {"agent":"scout","options":{"context":"fresh"},"async":true,"cwd":"<review workspace>","output":false,"task":"Read the completed intake at <report> and inspect <checkout>. Trace the eligible findings to local source. Return evidence references, path:line citations, callers and gaps in your response. Leave files unchanged."}
   ```

4. Immediately run `journal attach --run "$run" "$async_id"` with the full returned ID and optional `--artifacts "$async_dir"`. The journal attaches the ID to the first reservation without one, so with lanes reserve, dispatch and attach one lane before starting the next. Report the phase and ID, then yield. Pi wakes the parent for questions or completion.
5. Match the terminal event to the saved ID and role. Inspect the result, record the handoff or blocker, then run `journal settle --run "$run" "$async_id" completed|failed|stopped` using the actual runtime outcome. Advance only when the role's acceptance condition below holds.

## Run findings in parallel lanes

The journal keeps one primary slot for the phases that must be alone — planning, release, validation — and any number of finding lanes for `patch` or `inspect` children that each own one finding worktree. A lane reservation opens only while the primary slot is free, and the primary slot waits for open lanes to settle, so lanes never run beside a release or planning child. Reserve a lane with `journal reserve --run "$run" patch "$tree" --finding F1 --lane`, dispatch it, and settle it by its own ID. Lanes never share a worktree, and `pi-subagents` caps how many run at once (`maxSubagents`).

Parallel patching does not parallelize integration: the parent still merges one accepted SHA at a time in plan order, then reviews the new tip. A lane commit that is not a descendant of the current tip goes through `worktree.sh rebase` first, which keeps the finding's tree and message and needs no fresh review while the diff is unchanged. Only the release worker builds an image, so lanes run their own checks against the running baseline and never rebuild it.

## When delegation is unavailable

Installing `pi-subagents` into an already-recorded session leaves `subagent` uncallable: with the default `toolActivation` the tool set is decided once, for a session with no messages, and `/reload` alone does not add it. Restore it by merging `"toolActivation": "eager"` into `~/.pi/agent/extensions/subagent/config.json`, restarting Pi and typing `/reload`.

Until then the parent runs the role's work in this session and records it once: `journal note --run "$run" "no-delegation: <reason>"`. Say plainly that the saved delivery model is not in effect, because that model reaches a child as a per-run override and the session model is usually a different one. Report only a dispatch you actually issued: no `subagent` call in this session means no child, no reservation and no receipt. Never describe a blocked call as a failed launch.

## Assign the current role

| Journal role / Pi agent | Child returns | Parent action |
|---|---|---|
| `plan` / scout | Evidence references, local source traces, callers and gaps | Check citations and dispositions, propose fixes and tests, write and seal `FIXPLAN.md`. Await explicit apply. |
| `patch` / worker | One commit in the assigned tree, changed paths and actual checks | Inspect base, tip, clean state, diff and test results. Dispatch a fresh reviewer. |
| `inspect` / reviewer | Read-only verdict on scope and regression coverage, with full reviewed SHA | Retain a blocked tree. For an approved correction, amend and review again. Pass the accepted SHA to merge, then clean up before the next finding. |
| `release` / worker | Combined checks and, on success, build/start output including the exact `Ready:` line | On failure keep `delivering`. On success check SHA, update `FIXREPORT.md`, record shipment and hand off `VALIDATION.md`. |
| `validation` / verifier | Read-only comparison of the supplied independent report against the shipped SHA and every ID | Record evidence and disposition. Missing coverage requires follow-up. |

The `validation` row needs the shipped build exercised, not re-read. The project `verifier` agent has a command runner and writes the report the parent records with `journal record-review`; the builtin `reviewer` has no command runner, so use it only to judge a report the operator obtained elsewhere, and record which role and model produced it.

## Handle the event you received

- **Status request.** Read the journal and query the attached ID once. Use `options:{view:"transcript"}` if the operator needs details. Report the recorded stage and observed live state.
- **Steer.** Send `subagent({action:"steer",id:ID,message:MESSAGE,options:{steeringRecovery:false}})` to the live child where supported. Report the actual acknowledgement. An outstanding message leaves existing gates in effect.
- **Child question.** Use `subagent_supervisor({action:"pending"})` and reply to the matching `replyTo`. Ask the operator only for a decision you cannot resolve. If the runtime lacks a bridge, let the child return its blocker.
- **Pause or stop.** Interrupt the identified live child, confirm its state and record partial edits, commits or service state. Retain its tree.
- **Interrupted launch or restart.** Match the journal reservation against the owning session/fleet, ID, artifacts, report and relevant Git or release evidence. Attach the actual ID if launch succeeded. Use `settle ... not-launched failed` only after confirming no launch. If ownership remains unknown, return that blocker. Reconcile an interrupted merge, cleanup or start before repeating it.
