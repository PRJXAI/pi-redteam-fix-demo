#!/usr/bin/env bash
# Prepare a local Juice Shop baseline. No assessment commands run here.
set -euo pipefail
usage() { echo 'Usage: scripts/start-demo.sh [CHECKOUT]   (default: ../juice-shop beside the demo; JUICE_PORT defaults to 3000; JUICE_BIND defaults to 0.0.0.0)'; }
if [[ ${1:-} == --help || ${1:-} == -h ]]; then usage; exit 0; fi
[[ $# -le 1 ]] || { usage >&2; exit 2; }
demo=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
repo=${1:-"$(dirname -- "$demo")/juice-shop"}
upstream=https://github.com/juice-shop/juice-shop.git
if [[ ! -e $repo && ! -L $repo ]]; then
  git clone -- "$upstream" "$repo"
  git -C "$repo" switch -c remediation
else
  [[ -d $repo ]] || { echo 'Checkout path is occupied.' >&2; exit 1; }
  repo=$(cd -- "$repo" && pwd -P)
  [[ $(git -C "$repo" rev-parse --show-toplevel) == "$repo" ]] || { echo 'Expected an existing checkout root or an unused path.' >&2; exit 1; }
  origin=$(git -C "$repo" config --get remote.origin.url || true)
  case ${origin%.git} in
    https://github.com/juice-shop/juice-shop|git@github.com:juice-shop/juice-shop|ssh://git@github.com/juice-shop/juice-shop) ;;
    *) echo "Refusing to build an unrelated checkout at $repo; choose an unused path." >&2; exit 1;;
  esac
fi
printf 'Baseline source: %s @ %s\n' "$repo" "$(git -C "$repo" rev-parse HEAD)"
exec "$demo/.pi/skills/juice-compose/scripts/compose.sh" baseline "$repo"
