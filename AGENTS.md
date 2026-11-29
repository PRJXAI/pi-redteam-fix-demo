# Repository context

This repository is the Pi review workspace. Juice Shop lives in a separate checkout, usually `../juice-shop`. Application patches belong to that checkout. Reports and run state live here so they survive disposal of a patch worktree.

For Pi setup and operation, follow the requested step in [llms.txt](llms.txt). For a fresh full setup in interactive Pi, use the first reply to offer model selection. Wait for the operator to choose or keep their models before checking prerequisites. Select the skill for the immediate operation from its description. Read its entry point, then open a reference only when the current step calls for it. For skill changes, run `python3 tests/eval_skills.py` from this workspace.

## Structure

- [`.pi/prompts/`](.pi/prompts/) defines the slash commands. [`.pi/extensions/`](.pi/extensions/) handles interactive model selection before Pi expands a prompt.
- [`.pi/skills/`](.pi/skills/) contains the delivery journal (`fix-delivery`), per-finding Git isolation (`finding-worktree`), and local build and startup helpers (`juice-compose`). `.pi/agents/` holds the project child role that setup provisions from the skill bundle.
- [`scripts/start-demo.sh`](scripts/start-demo.sh) prepares the baseline. [`tests/`](tests/) covers the demo tooling. Its delivery integration test uses real Git repositories and simulated Docker and HTTP responses.

## Delivery principles

- Planning records a proposal. Explicit operator approval authorizes patching and rebuilding the application.
- The supervising Pi session owns the journal and integrates one reviewed finding at a time. Each patch starts from the previous integrated commit. Findings the plan marks independent may patch in parallel lanes; only the release worker builds an image.
- Delegation is the default: each phase runs in a reserved child on the saved delivery model. When the `subagent` tool is not callable, the parent does that role's work in-session, journals the reason with `journal note`, and says the saved model is not in effect.
- Application commands run in the container from the workspace Compose file. The host runs only Git, the helpers and the journal.
- Intake evidence describes the assessed build. Verification requires independent results for the exact shipped commit, covering both the fix and normal behavior for every shipped finding. `VALIDATION.md` requests that evidence. [Report handoff formats](docs/report-handoff.md)
