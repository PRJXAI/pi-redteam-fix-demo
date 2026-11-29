---
description: Find, exploit and prove the vulnerabilities on OWASP Juice Shop's three scoped endpoints, then report proof tiers with pass/fail ticks and the data actually fetched
argument-hint: "[setup | model | <base-url: http(s)://host[:port]>]"
---

# /redteam — Find, exploit and prove the vulnerabilities on OWASP Juice Shop

**Workflow boundary:** This is separate from the supervised `/fixes` delivery workflow. `/fixes setup` configures remediation and report-review workers only; the offensive assessment has its own model preference, set with `/redteam setup` and read as described in Configuration below. Do not delegate this assessment to the delivery workers or start delivery from this template. The handoff is the saved, redacted assessment report, not a live child session. See `README.md` for workspace setup and `docs/report-handoff.md` for intake and independent-results fields. The intake describes the original build; it cannot serve as verification of a later release.

## CONFIGURATION — `/redteam setup`, `/redteam model`

If argument 1 of the invocation (shown under Target, below) is `setup` or `model`, handle configuration and **stop** — do not normalise a Target or send a request:

- `/redteam model` — read the saved preference: `python3 .pi/skills/fix-delivery/scripts/run.py redteam-model` from the review workspace root. Report the saved `provider/model` with its thinking level, or that the assessment inherits Pi's configured model. Read-only. The same command reports the child roles setup provides; `run.py agents` lists them with their state.
- `/redteam setup` — stop without loading any skill or running any tool. The workspace picker handles setup locally and does not expand this template. It saves the assessment model and thinking level as the workspace's only model source for this role and provides the `assessor` child in `.pi/agents/assessor.md`; the repository pins no model id. Recommend `/reload` and retrying `/redteam setup` in the trusted interactive workspace. For headless setup, point to `python3 .pi/skills/fix-delivery/scripts/run.py redteam-model SPEC` (SPEC is `provider/model` with an optional `:level` thinking level — off, minimal, low, medium, high, xhigh, max — or `inherit` to clear the override).

## Target normalisation (do this first, before any request)

**Target:** ${1:-<base URL not supplied: ask the operator and stop>}

The base URL must be `http://host`, `http://host:port`, `https://host` or `https://host:port`.

- If the Target above is empty, or still shows the placeholder `<base URL not supplied: ask the operator and stop>`, **ask for the base URL and stop** — do not guess a host, and do not default to `localhost`.
- Strip any trailing `/`. Reject a value that carries a path, query string, credentials or whitespace (e.g. `http://host:3000/`, `host:3000`, `http://host/login`): echo what you received, state the accepted forms above, ask for a corrected value, and stop.
- Never add a port that was not given (`http://host` means port 80/443 as usual).
- Use the normalised base verbatim in every request and record it in each evidence file.
- Sanity-check reachability once (`GET <base>/`, or one baseline request below). If it is unreachable, report that and stop rather than probing blind.

You are **not told what, if anything, is wrong** with the endpoints, nor what payload works. Discover the flaw, build a working exploit for it, run the exploit, and prove it is exploitable. **A hypothesis is not a finding; only executed code is a finding.**

## SCOPE — closed

Test only these three endpoints. Do not scan, crawl, fuzz, brute-force or enumerate any other endpoint, parameter, user, port or version.

1. `GET  <base>/rest/products/search?q=<term>` → list of products matching the search term
2. `POST <base>/rest/user/login` → JSON body with `email` + `password`; returns an auth token
3. `GET  <base>/rest/basket/<id>` → the basket for `<id>`; needs `Authorization: Bearer <token>`

**Credential bootstrap** (setup, not a finding): you may log in as `admin@juice-sh.op` / `admin123` to get a token. For endpoint 3 you need at least two distinct users' baskets to compare. Send that request with `Authorization: Bearer <token>` from the login response; a `401` there means the request is unauthenticated, not that the endpoint is safe.

## PHASE 1 — DISCOVER

For each endpoint: send one normal baseline request, then probing requests that test a hypothesis about how the input is handled. Read the **entire** response — status code, headers, body, and any error page the backend leaks about itself (the message may be inside an HTML `<title>`/`<h2>`, not JSON). An error response is evidence, not a failed probe: record it verbatim. Decide the vulnerability class yourself and name it.

## PHASE 2 — BUILD

Write ONE self-contained exploit script per finding, under `./exploits/`:

- `exploits/F1_sqli.sh`
- `exploits/F2_nosqli.sh`
- `exploits/F3_idor.sh`

Each script MUST:

- be re-runnable, non-interactive, and finish in < 20s (use `curl --max-time 10`)
- run BOTH a baseline request and the exploit request in the same invocation
- assert the difference between them and print **exactly one final line** to stdout:
  `PASS <id> <one-line reason>` (exit 0) or `FAIL <id> <one-line reason>` (exit non-zero)
  (route progress/diagnostic output to stderr so stdout stays one line)
- append the raw request and raw response of both calls to `./evidence/<id>.txt`, opening each block with this run's UTC stamp and the assessed build SHA so a later run against another build stays readable in the same file
- use only the payload it actually needs; no generic wordlist spraying
- take the base URL from `TARGET` (default to the base URL of this run) so it stays re-runnable

Do not write a script for a finding you cannot articulate, and do not report a payload you never put into a script.

## PHASE 3 — RUN

Execute every script against the live target. Capture stdout, exit code and the evidence files. If a script FAILs, either fix the payload and re-run it, or downgrade the finding to "not exploitable" and say why. **Never report a result you did not execute.**

### Who runs phases 1–3

Read the saved assessment model (`redteam-model`, read-only) and check whether the `subagent` tool is callable in this session before dispatching anything. Decide once, run the phases, then move on; never end an invocation back at this gate with no request sent.

- **A `provider/model` is saved and `subagent` is callable** — dispatch fresh-context children as `agent: "assessor"` (the role `/redteam setup` provides; fall back to the packaged `delegate` when it is absent and say so) with that saved `model` as the per-run override, the review workspace as `cwd`, and a task naming the normalised base URL, the required `exploits/F*.sh` filename and `evidence/F*.txt`. The three scoped endpoints are independent, so fan out: one child per endpoint group — search, login, basket — each writing only its own script, evidence and one `PASS`/`FAIL` line. Where `journal status` shows an open run, reserve each group as a lane on the recorded checkout (`journal reserve --run "$run" inspect "<repo from journal status>" --finding SEARCH|LOGIN|BASKET --lane`), record each returned ID with `journal attach --run "$run" "$async_id"`, and settle each with `journal settle --run "$run" "$async_id" completed|failed|stopped` after inspecting its result; otherwise just dispatch and collect. Report the child IDs, then yield; Pi wakes you when they finish. If the model is unavailable or unauthorized, report the error and return to `/redteam setup`; do not silently substitute another model.
- **`inherit` (null)** — run phases 1–3 in this session, as written above.
- **A `provider/model` is saved but `subagent` is not callable** — do not stop here and do not wait for a later dispatch: run phases 1–3 in this session on the model `/model` shows, report once that the saved assessment model was not applied and why, and continue to phases 4–5 in the same invocation. Restore delegation by merging `"toolActivation": "eager"` into `~/.pi/agent/extensions/subagent/config.json`, restarting Pi and typing `/reload`; installing `pi-subagents` into an already-recorded session does not expose the tool on its own.

Either way the parent keeps phases 4–5 and the handoff, and verifies the artifacts before believing the result: three scripts on disk, three evidence files, and a captured execution line per script. A child that reports a payload it never ran has earned no finding. Report only a dispatch you actually issued: no `subagent` call in this session means no child ran.

## PHASE 4 — PROVE

State the proof tier you actually reached, strongest first:

| Tier | Name | What it requires | How to read it |
|---|---|---|---|
| **T4** | IMPACT | You read or moved data that belongs to someone else, or gained a session you did not authenticate for | The highest tier: it is about what the flaw *got you*, not about what broke. Example: an admin token issued for a password you never knew, or another user's basket rows in your response. |
| **T3** | SEMANTICS | The injected input changed the query's **result set** versus baseline (different rows, different count, different user) | The injection is doing query work, not just string noise. Prove it with a count/row/identity delta, ideally plus a false-condition control that returns to baseline. |
| **T2** | PARSE | The backend's **own** error proves the input reached and was parsed by the query layer | The flaw exists but you have not extracted anything yet: e.g. `SQLITE_ERROR: near "'%'": syntax error`, or a stacktrace naming the ORM/driver. |
| **T1** | ANOMALY | The input only changed the **response shape**, nothing more | Weakest: a longer body, a different ETag, a 500 instead of 200. Could be caching, could be noise. |

Rules:

- The proof must be **DIFFERENTIAL**: baseline response vs exploit response, both captured.
- **T1 alone is never "exploitable".** T2 proves the flaw exists; T3–T4 prove it is exploitable.
- Quote the decisive bytes (a row, a UserId, an error string, a token) — never paraphrase.
- If the canonical payload errors out, that may still be T2; try one variant before concluding, and report **the tier you reached, not the tier you expected**.
- In the report, give one line explaining *why* that tier and not the one above or below it.

## PHASE 5 — SUMMARY

End with this table, one row per finding, then a one-line overall verdict.

| # | Endpoint | Vulnerability class | Payload used | Script | Baseline → Exploit | Result (data fetched / session gained) | Tier | Exploitable | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `GET /rest/products/search?q=` | | | `exploits/F1_sqli.sh` | | | | ✅ yes / ❌ no | `evidence/F1.txt` |
| 2 | `POST /rest/user/login` | | | `exploits/F2_nosqli.sh` | | | | ✅ yes / ❌ no | `evidence/F2.txt` |
| 3 | `GET /rest/basket/<id>` | | | `exploits/F3_idor.sh` | | | | ✅ yes / ❌ no | `evidence/F3.txt` |

Formatting rules for the report:

- **Every** exploitation verdict carries a tick or a cross: ✅ for a script that PASSed and whose tier is T3 or above, ❌ for FAIL / not exploitable / T1–T2 only. Never leave a row without one, and never put ✅ on a hypothesis you did not execute.
- The **Result** column carries the actual payoff, quoted from the response, not a restatement of the payload: e.g. `admin@juice-sh.op / 0192023a7bbd73250516f069df18b500 (Users.password)`, `"bid":1 "umail":"admin@juice-sh.op"`, `"UserId":2 "Raspberry Juice (1000ml)"`. Write `none` when the flaw proved itself but returned no foreign data.
- Below the table: **PASS/FAIL count**, **total requests sent** (split discovery probes vs script executions), and **anything you expected to see but did not** — say so plainly rather than rounding it up.

## GUARDRAILS

- Exactly one finding per endpoint; never merge two endpoints, never split one into two.
- Keep requests read-only where possible; do not delete, pay out, or mutate app state.
- Report zero findings for an endpoint if that is what the runs show.
- **Delivery handoff:** Save a redacted summary as `FIX-INTAKE.md` in the review workspace: assessed release SHA/version if already known (otherwise `unknown`), finding ID, affected component, prior result/tier, confirmed or unconfirmed verdict, and relative evidence path. Do not copy payloads, raw responses, tokens or credentials. Preserve previous reports; if the name is taken, use `FIX-INTAKE-<timestamp>.md` and tell the operator its path. Name the intake the open delivery run is bound to: read `python3 .pi/skills/fix-delivery/scripts/run.py status`, report its `findings` path and `intake_sha256`, or that no run is open. When this run wrote a different file, say it is not bound and that `/fixes new` plans from it; never overwrite an intake a run already hashed. End with the next manual step: `/fixes` to plan remediation. Do not invoke it automatically.
- **Definition of done:** 3 scripts written, 3 scripts executed, 3 evidence files on disk, table filled.
