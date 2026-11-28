# Juice Shop red-team → fix demo (with Pi)

![Find → Exploit → Fix → Prove. A red trace connects a targeted flaw, a recording of its reproduction, a code diff, and a checked retest report.](assets/juice-shop-remediation.jpg)

A small, self-contained demo that drives [Pi](https://pi.dev) through the full loop on
[OWASP Juice Shop](https://github.com/juice-shop/juice-shop): **find the flaw, demonstrate it with an exploit, fix it, and prove the fix with an independent retest.**

- **`/redteam`** attacks three scoped endpoints, proves each flaw with a re-runnable exploit, and hands off a redacted `FIX-INTAKE.md`.
- **`/fixes`** picks up that report, plans minimal patches, applies them in isolated Git worktrees, then builds and starts the patched app with Docker Compose.

Pi supervises the delivery from this review workspace. The application has its own Git checkout. Planning writes a proposal here. Explicit approval authorizes patching and rebuilding the application. Keep credentials, intake evidence and run journals local.

## Clone the review workspace

Use Git ≥2.31, Bash, Python 3.8+ and the Pi CLI. A baseline build or release also needs a running local Docker engine and modern Compose. Install Pi if needed and configure a model provider. [Pi installation and provider setup](https://pi.dev/)

```sh
git clone https://github.com/PRJXAI/pi-redteam-fix-demo.git
cd pi-redteam-fix-demo
pi --version
```

Check installed extensions with `pi list`. If `npm:pi-subagents` is missing, install it in this workspace.

```sh
pi install --local npm:pi-subagents
```

### Prepare the application checkout

If you already have Juice Shop source at the assessed revision and a completed report, go straight to planning. To get the source for a plan without starting Docker, run this from the review workspace and select the revision identified by your report.

```sh
git clone https://github.com/juice-shop/juice-shop.git ../juice-shop
```

If you want a running baseline, the bootstrap can clone the app into `../juice-shop` itself. Run it from the review workspace in a terminal with Docker available. This example binds to loopback. Start Pi from the same shell to keep the binding for delivery.

```sh
export JUICE_BIND=127.0.0.1
./scripts/start-demo.sh
```

Keep the actual `Ready:` line and commit SHA. The helper defaults to port 3000 and publishes on all interfaces when `JUICE_BIND` is unset. Use the demo with a local instance you own or are authorized to review.

### Give the task to Pi

From the review workspace, open Pi and trust this checkout so it can load the project resources.

```sh
pi
```

The step-by-step operating instructions for coding agents live in [llms.txt](llms.txt). In Pi, give it the task you want performed. With a completed intake and sibling application checkout, paste this request into Pi.

```text
Read ./llms.txt and follow its Pi instructions. Plan the fixes from ./FIX-INTAKE.md
against ../juice-shop. Show me the sealed plan for approval.
```

## Operator commands in Pi

| When | Command | Result |
|---|---|---|
| First interactive setup | `/reload`, then `/fixes setup` | Pick a delivery worker model or keep `inherit`. |
| Intake and source are ready | `/fixes "../juice-shop" "FIX-INTAKE.md"` | Pi writes `FIXPLAN.md` in the review workspace. |
| Check progress | `/fixes status` | See stage, artifact, worker status and next action. |
| You have reviewed and approved the sealed plan | `/fixes apply` | Pi patches and reviews one finding at a time, runs combined checks and ships the tested commit. |
| Independent results are available | `/fixes review "independent-results.md"` | Pi records verification or the findings that still need follow-up. |

Give the independent reviewer `FIXREPORT.md` and `VALIDATION.md` from the run directory. Results must identify the shipped SHA and cover each fix and its normal behavior. [Report handoff formats](docs/report-handoff.md)

When review is complete, stop this checkout’s service from the terminal.

```sh
.pi/skills/juice-compose/scripts/compose.sh stop ../juice-shop
```

## Evaluate skill changes

GitHub Actions runs lint and offline tests on pushes, pull requests and manual dispatch. Lint checks skill frontmatter, reference links and bundled YAML, then runs Ruff and ShellCheck. Download the `skill-evals` artifact from a workflow run for its JSON results and timings. [CI workflow](.github/workflows/skill-evals.yml)

Run the same offline tests from the review workspace. They require Python 3.8+, Git ≥2.31, Bash and Node 22.7+.

```sh
python3 tests/eval_skills.py
```

The suite checks case coverage for each skill, references, the setup picker, journal transitions and a two-finding delivery in temporary Git repositories. Docker and HTTP doubles exercise failed builds, baseline reuse, readiness and the release handoff. The cold-start check counts Docker discovery calls, and the reuse check counts builds and recreations.

To measure model decisions, pass a configured Pi provider/model ID. Each case gets a fresh read-only decision session with the skill catalog and a synthetic operator request. Pi can read the copied instructions. The grader checks skill selection, successful loading, the chosen action and a read budget for each case. Cases cover approval, interrupted work, incomplete validation, worktree integration, release, baseline reuse and an ordinary edit outside the skills' scope. One case asks Pi to produce the merge arguments, including the accepted SHA and a checkout path containing a space. This mode makes model requests.

```sh
python3 tests/eval_skills.py --model PROVIDER/MODEL --repeat 3 > /tmp/skills-model.json
```

For a quick check on a reasoning model, request a lower thinking level for that invocation and select the case you changed. The optional `--output-budget` fails the case if Pi reports more generated tokens than the allowance across all its turns.

```sh
python3 tests/eval_skills.py --model PROVIDER/MODEL --thinking minimal --case reviewed-merge-command --output-budget 1024
```

Reports include instruction bytes, pass/fail outcomes, per-sample wall time and median latency. Model runs also record read paths, answer format, generated tokens and total tokens as reported by Pi. The grader accepts one unambiguous JSON decision. Surrounding prose counts toward the generated-token budget, and competing decisions fail. A failure exits nonzero. For a performance comparison, record a passing baseline before editing, then repeat on the same host with the same model setting and sample count. Choose a slowdown allowance appropriate to that environment. For example, these commands compare the offline suites with a 25% allowance.

```sh
python3 tests/eval_skills.py --repeat 3 > /tmp/skills-before.json
# After changing a skill
python3 tests/eval_skills.py --repeat 3 --baseline /tmp/skills-before.json --max-slowdown 25
```

## License

[MIT](LICENSE) © prjxai
