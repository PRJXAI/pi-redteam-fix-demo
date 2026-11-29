# Juice Shop red-team → fix demo (with Pi)

![Find → Exploit → Fix → Prove. A red trace connects a targeted flaw, a recording of its reproduction, a code diff, and a checked retest report.](assets/juice-shop-remediation.jpg)

A small, self-contained demo that drives [Pi](https://pi.dev) through the full loop on
[OWASP Juice Shop](https://github.com/juice-shop/juice-shop): **find the flaw, demonstrate it with an exploit, fix it, and prove the fix with an independent retest.**

- **`/redteam`** attacks three scoped endpoints, proves each flaw with a re-runnable exploit, and hands off a redacted `FIX-INTAKE.md`.
- **`/fixes`** picks up that report, plans minimal patches, applies them in isolated Git worktrees, then builds and starts the patched app with Docker Compose.

Pi supervises the delivery from this review workspace. The application has its own Git checkout. Planning writes a proposal here. Explicit approval authorizes patching and rebuilding the application. Keep credentials, intake evidence and run journals local.

## Clone the workspace and open Pi

Start with Git and a working Pi CLI and model provider. The demo uses Bash, Python 3.8+, Git ≥2.31, a local Docker engine and modern Compose. [Pi installation and provider setup](https://pi.dev/)

```sh
git clone https://github.com/PRJXAI/pi-redteam-fix-demo.git
cd pi-redteam-fix-demo
pi
```

Trust the checkout when Pi asks so it can load the workspace extension and skills. If you still need to connect a built-in provider, type `/login` in Pi before sending the setup prompt.

If you previously exported `JUICE_BIND`, run `unset JUICE_BIND` before launching Pi to restore the all-interface default. If the baseline is already running on the old binding, stop this checkout’s service with `.pi/skills/juice-compose/scripts/compose.sh stop ../juice-shop` and repeat setup.

## Paste this setup prompt into Pi

```text
Read ./llms.txt and prepare the full local Juice Shop environment for me now.
In your first reply, offer /model for this Pi session, /fixes setup for
delivery, and /redteam setup for assessment. Wait for my reply. I can
say “keep current” or use the pickers I want and then say “continue setup”.

After my choice, check the prerequisites, install pi-subagents locally if
missing, and verify that the scout, worker, reviewer and verifier are available.
Report the saved delivery and assessment model preferences separately.

Run ./scripts/start-demo.sh yourself to start or reuse ../juice-shop with
the default bind on all IPv4 interfaces. If I need to reload Pi or start
Docker, tell me the next action and continue when I am done. Finish with
the model choices, checkout path, Ready URL, any Network URL, commit SHA
and the exact Pi command to plan fixes from my completed intake. Stop there.
```

Pi uses the workspace bootstrap to clone Juice Shop if needed, build it and start it. A matching running baseline is reused. **Setup is complete** when Pi reports the model choices, available worker roles and the `Ready:` receipt for this checkout. You can prepare the environment before you have a findings report. [Pi setup runbook](llms.txt)

When Pi prompts you, type these commands in the **same Pi session**.

| What you’re configuring | What to do in Pi |
|---|---|
| The model answering you | Type `/model` to choose from the available models, or tell Pi to keep the current one. |
| The model used by delivery workers | Type `/fixes setup`. Use the arrow keys and Enter to select a model, then a thinking level (or the model’s default), keep the saved choice, or choose `inherit` to use each worker’s configured default. The choice is saved for the `scout`, `worker`, `reviewer` and `verifier` children that `/fixes` dispatches. |
| The assessment-model preference | `/redteam setup` has its own saved preference and provides the `assessor` child role the assessment dispatches. The demo’s documented configuration uses an open-weight model for this role. Like the other picker, it also chooses the model’s thinking level. |
| A newly installed extension | Type `/reload` if Pi asks to load it. Installing `pi-subagents` into an already-recorded session needs `"toolActivation": "eager"` merged into `~/.pi/agent/extensions/subagent/config.json`, then a Pi restart and `/reload`, before the `subagent` tool is callable. |
| Delegation is unavailable | Pi says so and works in this session instead of spawning children. The `/fixes setup` model is then not in effect: it reaches a child as a per-run override. Restart Pi after the `toolActivation` change to get delegation back. |

The workspace pickers show models in Pi’s active scope, or all available provider models if no scope is set, and ask for the thinking level of a selected model. When you finish choosing the model and its level, type `continue setup` once. To keep all current choices, reply `keep current`. Pi then checks prerequisites and starts the baseline.

The repository pins no model id. `.pi/settings.json` only declares the local `pi-subagents` package; each picker saves its preference in the gitignored `.pi/fix-delivery.json`, and every child receives that saved model as a per-run override. Setup also provides the project child roles from the skill bundle. Check the roster with `python3 .pi/skills/fix-delivery/scripts/run.py agents`.

Delivery runs the plan's tests and builds inside the container from the workspace Compose file, never with host `npm`: a fresh Juice Shop clone has no `node_modules`, no tracked lockfile and no built frontend. That container reuses a dependency cache keyed to the checkout's `package.json`, so the first finding worktree pays the install and the others reuse it; set `JUICE_DEPS=clean` when a dependency change must invalidate it. Pi records any change of test or build approach in the journal, so the shipped evidence still matches the plan you approved.
Findings that the plan marks independent patch in parallel lanes, one worktree each, while integration stays one accepted commit at a time in plan order. That is where the delivery clock goes: the serial version of three findings costs one install, one review cycle and one patch after another, whereas lanes overlap the patching and the container checks. `journal next` prints the exact next command for the saved stage, so the supervisor does not have to reconstruct the sequence.

When you have a completed intake for the checked-out revision, run this in Pi to produce a plan. If the report is elsewhere, substitute its path.

```text
/fixes "../juice-shop" "FIX-INTAKE.md"
```

## Operator commands in Pi

| When | Command | Result |
|---|---|---|
| Check progress | `/fixes status` | See stage, artifact, worker status and next action. |
| You have reviewed and approved the sealed plan | `/fixes apply` | Pi patches independent findings in parallel worktrees, reviews and integrates one commit at a time, runs combined checks in the container and ships the tested commit. |
| Independent results are available | `/fixes review "independent-results.md"` | Pi records verification or the findings that still need follow-up. |

Give the independent reviewer `FIXREPORT.md` and `VALIDATION.md` from the run directory, or let the `verifier` child produce that report by exercising the shipped build. Results must identify the shipped SHA and cover each fix and its normal behavior. [Report handoff formats](docs/report-handoff.md)

When review is complete, stop this checkout’s service from the terminal.

```sh
.pi/skills/juice-compose/scripts/compose.sh stop ../juice-shop
```

### Manual setup or planning from an existing report

If you already have the source at the assessed revision and a completed intake, you can go straight to planning. To obtain just the source, run this from the review workspace and select the revision identified by the report.

```sh
git clone https://github.com/juice-shop/juice-shop.git ../juice-shop
```

To prepare the running baseline yourself, install `pi-subagents` with `pi install --local npm:pi-subagents` if it is missing from `pi list`. Then run the following in the review workspace. The baseline and patched service both publish port 3000 on all IPv4 interfaces (`0.0.0.0`) by default. The `Ready:` line reports the local HTTP check. When the helper verifies a LAN address, it also prints a `Network:` URL for other hosts.

```sh
./scripts/start-demo.sh
pi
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
