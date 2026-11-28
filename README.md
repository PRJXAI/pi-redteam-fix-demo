# Juice Shop red-team → fix demo (with Pi)

A small, self-contained demo that drives [Pi](https://pi.dev) through the full loop on
[OWASP Juice Shop](https://github.com/juice-shop/juice-shop): **find the flaw, demonstrate it with an exploit, fix it, and prove the fix with an independent retest.**

![Find → Exploit → Fix → Prove. A red trace connects a targeted flaw, a recording of its reproduction, a code diff, and a checked retest report.](assets/juice-shop-remediation.webp)

- **`/redteam`** attacks three scoped endpoints, proves each flaw with a re-runnable exploit, and hands off a redacted `FIX-INTAKE.md`.
- **`/fixes`** picks up that report, plans minimal patches, applies them in isolated Git worktrees, then builds and starts the patched app with Docker Compose.

Both commands run their heavy lifting in background sub-agents that you supervise from the main Pi session. You stay in control: nothing touches code or containers until you explicitly say `apply`.

**You need:** Docker running, Git, Bash, Python 3.8+, and the `pi` CLI with the `pi-subagents` extension.

## Scope & responsible use

This is a **security-training demo**, run entirely on your own machine against
[OWASP Juice Shop](https://github.com/juice-shop/juice-shop) — an *intentionally* vulnerable
application built for exactly this purpose.

- **Only point `/redteam` at an instance you own or are explicitly authorized to test.** Never run it against a system you don't control. Unauthorized scanning or exploitation of systems you don't own may be illegal.
- The exploits here target well-known, documented Juice Shop weaknesses for learning. They are not a toolkit for attacking real systems.
- `/fixes` changes code and rebuilds containers **only after you explicitly approve** (`/fixes apply`). Nothing is patched or deployed without your go-ahead.
- Keep assessment output, credentials and journals local — the `.gitignore` already excludes `.fix-runs/`, `.pi-subagents/` and `.pi/fix-delivery.json`. Don't commit reports, tokens or exploit evidence.

Use it to learn and to demonstrate an agentic remediation loop — responsibly.

---

## Do it yourself (step by step)

### 1. Terminal — start the local app

```sh
# Run from this directory, with Docker running.
./scripts/start-demo.sh
```

Clones Juice Shop into `../juice-shop` (if missing), builds it, and starts it.
**Keep the `Ready:` URL and commit SHA it prints** — you'll point the red-team at that URL.

### 2. Terminal — open Pi here

```sh
pi
```

### 3. Pi — pick the sub-agent models (one time)

```text
/reload
/fixes setup
/redteam setup
```

Each opens a picker: ↑/↓ + Enter to choose a model, or `inherit` to use the worker's default; Esc cancels.
`/fixes setup` sets the model for the patch & review workers; `/redteam setup` sets it for the attack worker. Choices are saved to this workspace only — your main Pi model is untouched.

> **Tip — pick an open-weight model for the attack worker.** `/redteam` asks its sub-agent to write and run exploits. Even against this intentionally vulnerable, self-owned target, a heavily safety-tuned hosted model may refuse or stall mid-run. An open-weight model (run locally or via a permissive provider) avoids those interruptions and keeps the red-team loop flowing. The `/fixes` workers do ordinary code edits, so any capable model is fine there.

> No picker? Make sure Pi is open in this trusted directory and run `/reload`. If `pi-subagents` is missing: `pi install --local npm:pi-subagents`, then `/reload`.

### 4. Pi — red-team the app

```text
/redteam http://127.0.0.1:3000
```

Use the URL from step 1. This finds, exploits and proves the flaws, then writes a redacted `FIX-INTAKE.md`.
*(Already have a report? Skip this and point `/fixes` at it instead.)*

### 5. Pi — plan the fixes

```text
/fixes "../juice-shop" "FIX-INTAKE.md"
```

### 6. Pi — review the plan, then apply

```text
/fixes status
```

When status says `planned`, read `FIXPLAN.md`. Happy with it? Patch, test and rebuild:

```text
/fixes apply
```

### 7. Pi — verify the shipped build

```text
/fixes status
```

When status says `shipped`, hand the build to an independent reviewer, then record their results:

```text
/fixes review "independent-results.md"
```

See [`docs/report-handoff.md`](docs/report-handoff.md) for the report formats.

### 8. Terminal — stop the app when done

```sh
.pi/skills/juice-compose/scripts/compose.sh stop ../juice-shop
```

---

## Let the agent do it

Paste this into Pi to prepare the environment, run setup, and then walk through red-team and fixes:

```text
Prepare and run the Juice Shop remediation demo in this workspace.

1. Set up: run /reload, then /fixes setup and /redteam setup so the sub-agent
   models are configured. If pi-subagents is missing, install it with
   `pi install --local npm:pi-subagents` and /reload.
2. Prepare the baseline: run ./scripts/start-demo.sh and report the Ready URL and SHA.
3. Red-team it: run /redteam against that URL, then show me the findings table
   and confirm FIX-INTAKE.md was written.
4. Plan the fixes: run /fixes "../juice-shop" "FIX-INTAKE.md", then /fixes status.
   Stop and show me FIXPLAN.md before changing any code — wait for my go-ahead
   before /fixes apply.

Supervise the sub-agents from the main session and report each stage as it completes.
```

The agent stops for your approval before applying any patch. After it ships, run `/fixes review` with your independent reviewer's results.

---

## License

[MIT](LICENSE) © prjxai
