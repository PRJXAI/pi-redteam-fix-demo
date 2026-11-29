#!/usr/bin/env bash
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 2 || ( $# == 3 && $1 == test ) ]] || fail 'Usage: compose.sh baseline|build|start|stop CHECKOUT | test CHECKOUT "CONTAINER COMMAND"'
action=$1
repo=$(cd -- "$2" && pwd -P)
skill=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
[[ $(git -C "$repo" rev-parse --show-toplevel) == "$repo" ]] || fail 'Expected checkout root'
FIX_SHA=$(git -C "$repo" rev-parse --verify HEAD)
CHECKOUT_KEY=$(printf '%s' "$repo" | shasum -a 256 | cut -c1-16)
BUILD_CONTEXT=$repo
JUICE_PORT=${JUICE_PORT:-3000}
[[ $JUICE_PORT =~ ^[1-9][0-9]{0,4}$ && $JUICE_PORT -le 65535 ]] || fail 'Invalid JUICE_PORT'
JUICE_BIND=${JUICE_BIND:-0.0.0.0}
[[ $JUICE_BIND =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$|^[0-9A-Fa-f:]+$ ]] || fail 'JUICE_BIND must be an IP address (0.0.0.0 publishes on all interfaces; 127.0.0.1 restricts to loopback)'
# One dependency tree per package.json digest, reused across worktrees and lanes.
deps_source=$repo/package.json
[[ -f $deps_source ]] || deps_source=$repo
deps_key=$(shasum -a 256 "$deps_source" | cut -c1-16)
deps_root=${JUICE_DEPS_CACHE:-$HOME/.cache/pi-juice-shop}
deps_mode=${JUICE_DEPS:-cache}
[[ $deps_mode == cache || $deps_mode == clean ]] || fail 'JUICE_DEPS must be cache (reuse the warm tree) or clean (prove the install is absent)'
if [[ $deps_mode == clean ]]; then
  # A dependency change invalidates the warm tree: install into a fresh directory.
  NODE_MODULES=${NODE_MODULES:-$deps_root/node-modules-clean-$$-$deps_key}
else
  NODE_MODULES=${NODE_MODULES:-$deps_root/node-modules-$deps_key}
fi
mkdir -p "$NODE_MODULES"
export FIX_SHA CHECKOUT_KEY BUILD_CONTEXT JUICE_PORT JUICE_BIND NODE_MODULES
# A remote daemon would publish on a different host than the readiness check.
if [[ -n ${DOCKER_CONTEXT:-} || -z ${DOCKER_HOST:-} ]]; then
  endpoint=$(docker context inspect --format '{{(index .Endpoints "docker").Host}}')
else
  endpoint=$DOCKER_HOST
fi
[[ $endpoint == unix://* ]] || fail 'Select a local Docker engine with a Unix socket'
if docker compose version >/dev/null 2>&1; then cli=(docker compose); else cli=(docker-compose); fi
dc() { "${cli[@]}" --env-file /dev/null -p "juice-fix-$CHECKOUT_KEY" -f "$skill/compose.yaml" "$@"; }
build_image() (
  # Archive only the selected commit. Keep temporary context and cleanup local to this build.
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  BUILD_CONTEXT=$(cd -- "$tmp" && pwd -P)
  git -C "$repo" archive "$FIX_SHA" | tar -x -C "$BUILD_CONTEXT"
  [[ -f $BUILD_CONTEXT/Dockerfile && -f $BUILD_CONTEXT/package.json ]] || fail 'Missing Juice Shop build inputs'
  dc build juice-shop
)
if [[ $action == baseline || $action == build ]]; then
  changes=$(git -C "$repo" status --porcelain --untracked-files=all)
  [[ -z $changes ]] || fail "$action expects a clean, committed checkout"
fi
if [[ $action == baseline ]]; then
  running=$(dc ps -q juice-shop)
  if [[ -n $running ]]; then
    [[ $(dc port juice-shop 3000) == "$JUICE_BIND:$JUICE_PORT" ]] || fail 'Already running on another binding; leaving the instance unchanged'
    action=reuse
  else
    build_image
    action=start
  fi
fi
case $action in
  build)
    build_image
    ;;
  test)
    # Checks run against the working tree, which is dirty while a patch worker edits.
    # The container is root, so hand ownership back to the caller's own ids; doing it in
    # the same shell means a failed check cannot leave a root-owned tree for
    # worktree.sh cleanup to report as retained.
    cmd=${3:?Pass the check command to run in the container}
    dc run --rm -T test sh -c "( $cmd ); rc=\$?; chown -R $(id -u):$(id -g) /juice-shop; exit \$rc"
    ;;
  start|reuse)
    # Refuse registry fallback. A build for this exact commit must already exist.
    image="local/juice-shop-$CHECKOUT_KEY:$FIX_SHA"
    image_id=$(docker image inspect --format '{{.Id}}' "$image")
    if [[ $action == start ]]; then dc up -d --no-build --pull never --force-recreate juice-shop; fi
    cid=$(dc ps -q juice-shop)
    [[ -n $cid && $(docker inspect --format '{{.Image}}' "$cid") == "$image_id" ]] || fail 'Running container image mismatch'
    probe=$JUICE_BIND
    [[ $probe == 0.0.0.0 || $probe == :: ]] && probe=127.0.0.1
    [[ $probe == *:* ]] && probe="[$probe]"
    url="http://$probe:$JUICE_PORT"
    for ((i=0; i<45; i++)); do
      if curl --noproxy '*' -fsS --max-time 2 -o /dev/null "$url/" 2>/dev/null; then
        if [[ $JUICE_BIND == 0.0.0.0 ]]; then
          # A non-loopback address lets other hosts on the network reach this instance.
          lan=$(
            { hostname -I 2>/dev/null || true; ipconfig getifaddr en0 2>/dev/null || true; ipconfig getifaddr en1 2>/dev/null || true; } |
            tr ' ' '\n' | grep -E '^([0-9]{1,3}\.){3}[0-9]{1,3}$' | grep -v '^127\.' | head -n 1 || true
          )
          if [[ -n $lan ]] && curl --noproxy '*' -fsS --max-time 2 -o /dev/null "http://$lan:$JUICE_PORT/" 2>/dev/null; then
            printf 'Network: http://%s:%s (bound on all interfaces; use this address from another host)\n' "$lan" "$JUICE_PORT"
          fi
        fi
        printf 'Ready: %s commit=%s image=%s container=%s\n' "$url" "$FIX_SHA" "$image_id" "$cid"
        exit 0
      fi
      sleep 1
    done
    fail 'HTTP readiness timed out; container retained for diagnosis'
    ;;
  stop) dc down ;;
  *) fail "Unknown action: $action" ;;
esac
