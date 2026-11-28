#!/usr/bin/env bash
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 2 ]] || fail 'Usage: compose.sh baseline|build|start|stop JUICE_SHOP_CHECKOUT'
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
export FIX_SHA CHECKOUT_KEY BUILD_CONTEXT JUICE_PORT JUICE_BIND
# A remote daemon would publish on a different host than the readiness check.
if [[ -n ${DOCKER_CONTEXT:-} || -z ${DOCKER_HOST:-} ]]; then
  endpoint=$(docker context inspect --format '{{(index .Endpoints "docker").Host}}')
else
  endpoint=$DOCKER_HOST
fi
[[ $endpoint == unix://* ]] || fail 'Select a local Docker engine with a Unix socket'
if docker compose version >/dev/null 2>&1; then cli=(docker compose); else cli=(docker-compose); fi
dc() { "${cli[@]}" --env-file /dev/null -p "juice-fix-$CHECKOUT_KEY" -f "$skill/compose.yaml" "$@"; }
if [[ $action == baseline ]]; then
  changes=$(git -C "$repo" status --porcelain --untracked-files=all)
  [[ -z $changes ]] || fail 'Baseline expects a clean checkout; no files or containers were changed'
  running=$(dc ps -q juice-shop)
  if [[ -n $running ]]; then
    [[ $(dc port juice-shop 3000) == "$JUICE_BIND:$JUICE_PORT" ]] || fail 'Already running on another binding; leaving the instance unchanged'
    action=reuse
  else
    "$skill/scripts/compose.sh" build "$repo"
    action=start
  fi
fi
case $action in
  build)
    changes=$(git -C "$repo" status --porcelain --untracked-files=all)
    [[ -z $changes ]] || fail 'Build expects a clean, committed checkout'
    # Do not send .git, ignored credentials or local build products to Docker.
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    BUILD_CONTEXT=$(cd -- "$tmp" && pwd -P)
    git -C "$repo" archive "$FIX_SHA" | tar -x -C "$BUILD_CONTEXT"
    [[ -f $BUILD_CONTEXT/Dockerfile && -f $BUILD_CONTEXT/package.json ]] || fail 'Missing Juice Shop build inputs'
    dc build juice-shop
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
