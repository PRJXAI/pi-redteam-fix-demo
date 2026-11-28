# Report handoffs

Use two separate documents: the **intake** describes what needs fixing on the original build; the **independent review** says what happened on the shipped build. These are outlines for reporting observations, not evidence by themselves. Keep reports in the review workspace, outside the app checkout and disposable worktrees. Reference restricted evidence by path rather than copying credentials, payloads or raw responses.

## Before planning: `FIX-INTAKE.md`

| Field | What to record |
|---|---|
| Assessed build | Full original commit SHA if known; otherwise record the observed app version or `unknown`. Never substitute today's checkout SHA. |
| Finding ID and component | Preserve the assessment's ID; identify the affected route or operation. |
| Prior result | Recorded verdict and its basis. For this demo's assessment template, eligibility requires a recorded PASS at T3 or T4. For other reports, give the explicit confirmed verdict and supporting evidence. |
| Evidence | Path to the relevant existing record, relative to the report if possible. Make skipped, inconclusive or unsupported findings explicit. |

Use `/fixes` to plan. If multiple reports are found, choose one explicitly: `/fixes "../juice-shop" "reviews/round 1/report.md"`. If a different run is already saved, use `/fixes new "../juice-shop" "reviews/round 1/report.md"`. A known revision mismatch must be resolved before applying a fix.

## After shipment: independent results

Give the reviewer the generated `.fix-runs/<run>/VALIDATION.md` **and** `FIXREPORT.md`. The first identifies the release and the second identifies the shipped findings. The `Local URL` records the IP address and port that passed readiness. A loopback address reaches the instance only from the Docker host. If the Compose helper printed a `Network:` line, it gives reviewers on the same network a route to the instance. Confirm the commit the reviewer actually reviewed. The reviewer can be a person or a Pi child that exercises the running release; record which role and model produced the report.

Save the returned results as a **new text file**, for example `reviews/round-1-validation.md`:

```markdown
Tested release SHA: <full commit SHA of the build actually reviewed>

| Shipped finding ID | Issue disposition | Normal behavior | Evidence reference |
|---|---|---|---|
| <ID from FIXREPORT.md> | <resolved / still present / inconclusive> | <observed result or not checked> | <path or reference> |
```

Back in the same review workspace, use `/fixes review "reviews/round-1-validation.md"`. A wrong or missing SHA leaves the release unverified. On the right release, any missing row, unresolved issue, or unchecked normal behavior requires `follow-up`. A later independent report can clear those rows. `VALIDATION.md` is the request for this report, never the result.
