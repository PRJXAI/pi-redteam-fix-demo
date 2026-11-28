#!/usr/bin/env bash
# Offline integration checks: real Git repositories, stubbed Docker and HTTP.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd -P)
wtctl=$project/.pi/skills/finding-worktree/scripts/worktree.sh
ctl=$project/.pi/skills/juice-compose/scripts/compose.sh
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
repo="$tmp/source with spaces"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
reject() { if "$@" >/dev/null 2>&1; then echo "unexpected success: $*" >&2; exit 1; fi; }
git init -qb delivery "$repo"
git -C "$repo" config user.name Test
git -C "$repo" config user.email test@example.invalid
printf 'FROM scratch\n' > "$repo/Dockerfile"
printf '{"name":"juice-shop"}\n' > "$repo/package.json"
printf 'ignored\n' > "$repo/.gitignore"
git -C "$repo" add . && git -C "$repo" commit -qm base
reject "$wtctl" create "$repo" wrong F1
reject "$wtctl" create "$repo" delivery '../F1'
for id in F1 F2; do
  tree=$("$wtctl" create "$repo" delivery "$id")
  reject "$wtctl" create "$repo" delivery "$id"
  reject "$wtctl" merge "$repo" delivery "$id" # no commit
  printf '%s\n' "$id" > "$tree/$id"
  reject "$wtctl" cleanup "$repo" delivery "$id" # dirty worktree
  git -C "$tree" add "$id" && git -C "$tree" commit -qm "fix($id): fixture"
  reject "$wtctl" cleanup "$repo" delivery "$id" # unmerged commit
  touch "$repo/untracked"
  reject "$wtctl" merge "$repo" delivery "$id"
  rm "$repo/untracked"
  "$wtctl" merge "$repo" delivery "$id"
  [[ $(git -C "$repo" rev-parse HEAD) == "$(git -C "$tree" rev-parse HEAD)" ]]
  "$wtctl" cleanup "$repo" delivery "$id"
  [[ ! -e $tree && -f $repo/$id ]]
  reject git -C "$repo" show-ref --verify "refs/heads/fix/delivery/$id"
done

mkdir "$tmp/bin"
unset DOCKER_HOST DOCKER_CONTEXT
export PATH="$tmp/bin:$PATH" LOG="$tmp/calls" JUICE_PORT=3031
export EXPECTED_SHA; EXPECTED_SHA=$(git -C "$repo" rev-parse HEAD)
printf 'not part of the image\n' > "$repo/ignored"
# These doubles assert the build context, release identity and project-scoped
# CLI contract. They do not simulate a real image build or HTTP server.
cat > "$tmp/bin/docker" <<'MOCK_DOCKER'
#!/usr/bin/env bash
set -eu
case "$1 $2" in
  "context inspect") echo unix:///tmp/mock-docker.sock; exit;;
  "compose version") exit 0;;
  "image inspect") [[ ${!#} == local/juice-shop-*:$EXPECTED_SHA ]]; echo sha256:built; exit;;
  "inspect --format") echo "${RUNNING_IMAGE:-sha256:built}"; exit;;
  "compose --env-file") shift;;
  *) exit 30;;
esac
[[ $1 == --env-file && $3 == -p && $4 == juice-fix-$CHECKOUT_KEY && $5 == -f && -f $6 ]]
shift 6
printf "%s\n" "$*" >> "$LOG"
case "$*" in
  "build juice-shop") [[ $FIX_SHA == "$EXPECTED_SHA" && -f $BUILD_CONTEXT/F2 && ! -e $BUILD_CONTEXT/.git && ! -e $BUILD_CONTEXT/ignored ]];;
  "ps -q juice-shop") if [[ -z ${STATE:-} || -e ${STATE:-} ]]; then echo container-id; fi;;
  "port juice-shop 3000") echo "${JUICE_BIND:-0.0.0.0}:${BOUND_PORT:-3031}";;
  "up -d --no-build --pull never --force-recreate juice-shop") if [[ -n ${STATE:-} ]]; then touch "$STATE"; fi;;
  down) :;;
  *) exit 31;;
esac
MOCK_DOCKER
cat > "$tmp/bin/curl" <<'MOCK_CURL'
#!/usr/bin/env bash
[[ ${!#} == http://127.0.0.1:3031/ ]]
MOCK_CURL
chmod +x "$tmp/bin/"*
touch "$repo/untracked"
reject "$ctl" build "$repo"
rm "$repo/untracked"
"$ctl" build "$repo"
ready=$("$ctl" start "$repo")
[[ $ready == *"commit=$EXPECTED_SHA image=sha256:built container=container-id" ]]
RUNNING_IMAGE=wrong reject "$ctl" start "$repo"
"$ctl" stop "$repo"
grep -qx 'build juice-shop' "$LOG" && grep -qx down "$LOG" || exit 1
JUICE_PORT=0 reject "$ctl" start "$repo"
DOCKER_HOST=ssh://remote reject "$ctl" start "$repo"
# Exercise the public bootstrap with a local Git mirror; never hit GitHub.
export GIT_CONFIG_GLOBAL="$tmp/gitconfig" STATE="$tmp/running"
git config --global "url.file://$repo.insteadOf" https://github.com/juice-shop/juice-shop.git
bootstrap=$project/scripts/start-demo.sh
checkout="$tmp/baseline checkout"
: > "$LOG"
"$bootstrap" "$checkout"
[[ $(git -C "$checkout" branch --show-current) == remediation && -e $STATE ]]
"$bootstrap" "$checkout"
BOUND_PORT=3011 reject "$bootstrap" "$checkout"
RUNNING_IMAGE=mismatched reject "$bootstrap" "$checkout"
reject "$bootstrap" "$repo" # unrelated checkout; never repurpose it
touch "$checkout/untracked"
reject "$bootstrap" "$checkout"
[[ $(grep -c '^up ' "$LOG") == 1 && $(grep -c '^build ' "$LOG") == 1 ]]
cmp "$project/fixes.md" "$project/.pi/prompts/fixes.md"
cmp "$project/redteam.md" "$project/.pi/prompts/redteam.md"
echo 'Delivery helper tests passed.'
