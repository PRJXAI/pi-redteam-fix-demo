---
name: juice-compose
description: Build OWASP Juice Shop from a local Git revision and start or stop its Docker Compose deployment. The published port binds to all interfaces by default; set JUICE_BIND to restrict it. Use to ship a merged security fix or manage a local review instance.
---

Requires a **local** running Docker engine accessed via a Unix socket, modern Compose (`docker compose` or `docker-compose`), Git, Bash, tar, shasum and curl. Use a trusted checkout of https://github.com/juice-shop/juice-shop (or the operator's reviewed fork), not a registry image. Check that `package.json` identifies `juice-shop` and the revision's Dockerfile builds the app from local source. Image builds run upstream code and need network access for dependencies.

Resolve `scripts/compose.sh` relative to this skill. Use the same absolute checkout root for `baseline`, `build`, `start` and `stop`; its path determines the Compose project, so two clones at the same SHA are not interchangeable. Set `JUICE_PORT` if port 3000 is occupied. Set `JUICE_BIND` to restrict the published port to one address; it defaults to `0.0.0.0` (all interfaces), so a non-privileged host can reach the demo from its network. Never tear down an unrelated service to free a port.

```sh
# From the review workspace; set repo to the chosen checkout root.
script="$PWD/.pi/skills/juice-compose/scripts/compose.sh"
"$script" baseline "$repo" # first-time local service; reuse a matching running instance
"$script" build "$repo"   # git archive of clean HEAD → local commit-tagged image
"$script" start "$repo"   # replaces this project's app; no pull or rebuild
# When the operator wants to take this checkout's instance down:
"$script" stop "$repo"
```

In the demo repository, `scripts/start-demo.sh [CHECKOUT]` also handles cloning before calling `baseline`. Unlike the lower-level Compose helper, the bootstrap accepts an existing checkout only with the official Juice Shop `origin`. A reused checkout is not pulled, reset or switched. A running service on a mismatched binding or image is left alone. For a fixed release, use `build` then `start` as an exclusive release step, not `baseline`.

`start` publishes on all interfaces by default (`JUICE_BIND` selects a specific address), checks the container image ID and waits for an ordinary HTTP response on the bound address. Capture the complete `Ready: <url> commit=<sha> image=<image-id> container=<container-id>` line. If a reachable non-loopback address exists, a `Network: <url>` line precedes it; capture that too and pass the `Network:` address to tooling that must reach the instance from another host. The bootstrap's earlier `Baseline source:` line identifies source only; it is not a readiness receipt. If the daemon is unreachable or the port is occupied, resolve that blocker instead of changing the binding to work around it. Success means ready for review, **not** security-verified. A failed build does not replace a running service. If start or readiness fails, capture the error and container logs, stop delivery, and report deployment failure. Do not discard volumes or prune images. This demo has no persistent service volume; recreation can reset app state. Leave a successful release running for independent validation.
