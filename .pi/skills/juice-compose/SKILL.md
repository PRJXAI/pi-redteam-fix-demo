---
name: juice-compose
description: Use for an actual local service operation. Start or reuse a requested Juice Shop baseline, build and start a tested release, or stop that checkout's service. Proposals use fix-delivery.
---

Use a trusted Juice Shop source checkout or reviewed fork. Check the package name and that its Dockerfile builds local source. Building runs upstream code and needs network access for dependencies. The helper requires Bash, Git, tar, shasum, curl, modern Compose and a local Docker engine on a Unix socket.

Set `script="$PWD/.pi/skills/juice-compose/scripts/compose.sh"` in the review workspace. Execute the row for the requested operation. The helper checks the image and polls readiness itself. Pass the same absolute checkout root each time. Its path identifies the project, and the commit identifies the image.

| Operator request | Command and expected result |
|---|---|
| Prepare the baseline | `"$script" baseline "$repo"` checks a clean checkout. It reuses a running instance on the matching binding and image, or builds and starts once. A mismatch leaves the running instance in place. The demo's `scripts/start-demo.sh [CHECKOUT]` also handles cloning and requires the official origin for reuse. |
| Ship a tested revision | Run `"$script" build "$repo"` and, on success, `"$script" start "$repo"`. Build archives clean HEAD. Start uses the local commit-tagged image and recreates this project's service. Recreation can reset application state. |
| Stop this checkout's instance | `"$script" stop "$repo"` |

`JUICE_PORT` defaults to 3000 and `JUICE_BIND` to `0.0.0.0` (all interfaces). Use the operator's selected port and bind throughout. Report a port conflict or unavailable daemon and leave unrelated services alone.

Start and baseline check the running image ID and ordinary HTTP readiness. Capture the complete `Ready: <url> commit=<sha> image=<image-id> container=<container-id>` line for the journal. If present, the preceding `Network:` line gives a route for reviewers on another host. On failure capture the error and relevant container logs and stop delivery. Leave a successful release running for independent validation. Preserve volumes and images.
