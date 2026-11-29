---
name: juice-compose
description: Use for an actual local service or container-check operation. Start or reuse a requested Juice Shop baseline, build and start a tested release, run one plan command in the container, or stop that checkout's service. Proposals use fix-delivery.
---

Use a trusted Juice Shop source checkout or reviewed fork. Check the package name and that its Dockerfile builds local source. Building runs upstream code and needs network access for dependencies. The helper requires Bash, Git, tar, shasum, curl, modern Compose and a local Docker engine on a Unix socket that answers for the current user; when it only answers through a group wrapper such as `sg docker -c`, report that wrapper as an environment fact.

Set `script="$PWD/.pi/skills/juice-compose/scripts/compose.sh"` in the review workspace. Execute the row for the requested operation. The helper checks the image and polls readiness itself. Pass the same absolute checkout root each time. Its path identifies the project, and the commit identifies the image.

| Operator request | Command and expected result |
|---|---|
| Prepare the baseline | `"$script" baseline "$repo"` checks a clean checkout. It reuses a running instance on the matching binding and image, or builds and starts once. A mismatch leaves the running instance in place. The demo's `scripts/start-demo.sh [CHECKOUT]` also handles cloning and requires the official origin for reuse. |
| Ship a tested revision | Run `"$script" build "$repo"` and, on success, `"$script" start "$repo"`. Build archives clean HEAD. Start uses the local commit-tagged image and recreates this project's service. Recreation can reset application state. |
| Run one plan check in the container | `"$script" test "$repo" "npm run test:api"` runs that command in the `test` service against this checkout, then hands root-owned build products back to the caller. Quote the command as one argument; it replaces the manual `dc run` recipe below. |
| Stop this checkout's instance | `"$script" stop "$repo"` |

`JUICE_PORT` defaults to 3000 and `JUICE_BIND` to `0.0.0.0` (all interfaces). Use the operator's selected port and bind throughout. Report a port conflict or unavailable daemon and leave unrelated services alone.

## Run the checkout's tests in a container

The `test` service in `compose.yaml` runs the application's own commands inside `node:24` with the checkout bind-mounted, a shared npm cache volume and a `node_modules` volume keyed to the checkout's `package.json`. Use it instead of running `npm` on the host: a fresh checkout has no `node_modules`, no tracked lockfile and no built frontend, so host commands fail with `Exiting due to unsatisfied precondition!`.

Keep that dependency cache: it is what makes a second or third finding worktree install in seconds instead of a minute and a half. `JUICE_DEPS` defaults to `cache`; set it to `clean` when a dependency change must invalidate the volume, or when a stale install must be proven absent.

```sh
dc() { docker compose --env-file /dev/null -p "juice-fix-$CHECKOUT_KEY" -f "$skill/compose.yaml" "$@"; }
BUILD_CONTEXT=$repo CHECKOUT_KEY=$CHECKOUT_KEY FIX_SHA=$FIX_SHA \
  dc run --rm -T test sh -c 'npm install --no-audit --no-fund && npm run test:api'
```

Pass the same three environment variables the build uses. The container writes root-owned build products (`node_modules/`, `frontend/dist/`) into the tree; they are gitignored, and the container removes or re-owns them before worktree cleanup. End the check with an ownership handback so `worktree.sh cleanup` can remove the tree:

```sh
dc run --rm -T test sh -c 'chown -R $(id -u):$(id -g) /juice-shop'
```

Stop the baseline service first: only one service can publish the port. Parallel finding worktrees may each run `"$script" test` on their own tree; they share the dependency cache, not the port.

Start and baseline check the running image ID and ordinary HTTP readiness. Capture the complete `Ready: <url> commit=<sha> image=<image-id> container=<container-id>` line for the journal. If present, the preceding `Network:` line gives a route for reviewers on another host. On failure capture the error and relevant container logs and stop delivery. Leave a successful release running for independent validation. Preserve volumes and images.
