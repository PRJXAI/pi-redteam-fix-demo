#!/usr/bin/env bash
# Offline integration checks: real Git repositories, stubbed Docker and HTTP.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd -P)
wtctl=$project/.pi/skills/finding-worktree/scripts/worktree.sh
ctl=$project/.pi/skills/juice-compose/scripts/compose.sh
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
repo="$tmp/source with spaces"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_ALLOW_PROTOCOL=file
reject() { if "$@" >/dev/null 2>&1; then echo "unexpected success: $*" >&2; exit 1; fi; }
git init -qb delivery "$repo"
git -C "$repo" config user.name Test
git -C "$repo" config user.email test@example.invalid
printf 'FROM scratch\n' > "$repo/Dockerfile"
printf '{"name":"juice-shop"}\n' > "$repo/package.json"
printf 'ignored\n' > "$repo/.gitignore"
git -C "$repo" add . && git -C "$repo" commit -qm base
mkdir "$tmp/review"
cd "$tmp/review"
journal() { python3 "$project/.pi/skills/fix-delivery/scripts/run.py" "$@"; }
echo 'Confirmed fixture findings F1 and F2' > FIX-INTAKE.md
run=$(journal open "$repo" FIX-INTAKE.md | python3 -c 'import json,sys; print(json.load(sys.stdin)["run"])')
echo 'Review and integrate the two fixture commits' > "$run/FIXPLAN.md"
journal seal --run "$run" >/dev/null
journal begin --run "$run" >/dev/null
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
  if [[ $id == F1 ]]; then
    reviewed=$(git -C "$tree" rev-parse HEAD)
    base=$(git -C "$repo" rev-parse HEAD)
    git -C "$tree" commit --amend -qm 'fix(F1): amended fixture'
    reject "$wtctl" merge "$repo" delivery "$id" "$reviewed"
    [[ $(git -C "$repo" rev-parse HEAD) == "$base" && -d $tree ]]
    "$wtctl" merge "$repo" delivery "$id" "$(git -C "$tree" rev-parse HEAD)"
  else
    "$wtctl" merge "$repo" delivery "$id" # existing four-argument interface
  fi
  [[ $(git -C "$repo" rev-parse HEAD) == "$(git -C "$tree" rev-parse HEAD)" ]]
  "$wtctl" cleanup "$repo" delivery "$id"
  [[ ! -e $tree && -f $repo/$id ]]
  reject git -C "$repo" show-ref --verify "refs/heads/fix/delivery/$id"
done

# A container can leave build products the current user cannot unlink. Git then removes
# the worktree registration but not the directory: cleanup retires the merged branch,
# reports the retained tree, and reports completion after the operator deletes it.
tree=$("$wtctl" create "$repo" delivery F3)
printf 'F3\n' > "$tree/F3"
git -C "$tree" add F3 && git -C "$tree" commit -qm 'fix(F3): fixture'
"$wtctl" merge "$repo" delivery F3 "$(git -C "$tree" rev-parse HEAD)"
mkdir "$tree/ignored" && printf 'root-owned\n' > "$tree/ignored/lock" && chmod 500 "$tree/ignored"
reject "$wtctl" cleanup "$repo" delivery F3
[[ -d $tree/ignored ]] || { echo 'expected the retained tree' >&2; exit 1; }
reject git -C "$repo" show-ref --verify refs/heads/fix/delivery/F3
chmod 755 "$tree/ignored"
reject "$wtctl" cleanup "$repo" delivery F3
rm -rf "$tree"
"$wtctl" cleanup "$repo" delivery F3

# Parallel lanes patch the same tip. Integration stays one commit at a time: the first
# lane merges directly, the second is rebased onto the new tip before its merge.
tree4=$("$wtctl" create "$repo" delivery F4)
lane=$("$wtctl" create "$repo" delivery F5)
printf 'F4\n' > "$tree4/F4" && git -C "$tree4" add F4 && git -C "$tree4" commit -qm 'fix(F4): fixture'
printf 'F5\n' > "$lane/F5" && git -C "$lane" add F5 && git -C "$lane" commit -qm 'fix(F5): fixture'
"$wtctl" merge "$repo" delivery F4 "$(git -C "$tree4" rev-parse HEAD)" >/dev/null
reject "$wtctl" merge "$repo" delivery F5 "$(git -C "$lane" rev-parse HEAD)"
[[ $("$wtctl" rebase "$repo" delivery F5) == $(git -C "$lane" rev-parse HEAD) ]]
"$wtctl" merge "$repo" delivery F5 "$(git -C "$lane" rev-parse HEAD)" >/dev/null
"$wtctl" cleanup "$repo" delivery F4 >/dev/null && "$wtctl" cleanup "$repo" delivery F5 >/dev/null
[[ -f $repo/F4 && -f $repo/F5 ]]

mkdir "$tmp/bin"
unset DOCKER_HOST DOCKER_CONTEXT RUNNING_IMAGE STATE BOUND_PORT FAIL_BUILD STANDALONE_ONLY
export PATH="$tmp/bin:$PATH" LOG="$tmp/calls" JUICE_PORT=3031 JUICE_BIND=127.0.0.2
export IMAGE_ID=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
export EXPECTED_SHA; EXPECTED_SHA=$(git -C "$repo" rev-parse HEAD)
printf 'not part of the image\n' > "$repo/ignored"
# These doubles assert the build context, release identity and project-scoped
# CLI contract. They do not simulate a real image build or HTTP server.
cat > "$tmp/bin/docker" <<'MOCK_DOCKER'
#!/usr/bin/env bash
set -eu
case "$1 $2" in
  "context inspect") echo context >> "$LOG"; echo unix:///tmp/mock-docker.sock; exit;;
  "compose version") echo version >> "$LOG"; [[ -z ${STANDALONE_ONLY:-} ]]; exit;;
  "image inspect") [[ ${!#} == local/juice-shop-*:$EXPECTED_SHA ]]; echo "$IMAGE_ID"; exit;;
  "inspect --format") echo "${RUNNING_IMAGE:-$IMAGE_ID}"; exit;;
  "compose --env-file") shift;;
  *) exit 30;;
esac
[[ $1 == --env-file && $3 == -p && $4 == juice-fix-$CHECKOUT_KEY && $5 == -f && -f $6 ]]
shift 6
printf "%s\n" "$*" >> "$LOG"
case "$*" in
  "build juice-shop") [[ -z ${FAIL_BUILD:-} && $FIX_SHA == "$EXPECTED_SHA" && -f $BUILD_CONTEXT/F2 && ! -e $BUILD_CONTEXT/.git && ! -e $BUILD_CONTEXT/ignored ]];;
  run\ --rm\ -T\ test\ sh\ -c\ *) printf 'test %s\n' "${@: -1}" >> "$LOG";;
  "ps -q juice-shop") if [[ -z ${STATE:-} || -e ${STATE:-} ]]; then echo abcdef012345; fi;;
  "port juice-shop 3000") echo "${JUICE_BIND:-0.0.0.0}:${BOUND_PORT:-3031}";;
  "up -d --no-build --pull never --force-recreate juice-shop")
    printf 'publish %s:%s\n' "$JUICE_BIND" "$JUICE_PORT" >> "$LOG"
    if [[ -n ${STATE:-} ]]; then touch "$STATE"; fi;;
  down) :;;
  *) exit 31;;
esac
MOCK_DOCKER
cat > "$tmp/bin/docker-compose" <<'MOCK_STANDALONE'
#!/usr/bin/env bash
echo standalone >> "$LOG"
exec docker compose "$@"
MOCK_STANDALONE
cat > "$tmp/bin/curl" <<'MOCK_CURL'
#!/usr/bin/env bash
expected=$JUICE_BIND
[[ $expected != 0.0.0.0 ]] || expected=127.0.0.1
[[ ${!#} == "http://$expected:3031/" ]]
MOCK_CURL
chmod +x "$tmp/bin/"*
touch "$repo/untracked"
reject "$ctl" build "$repo"
rm "$repo/untracked"
"$ctl" build "$repo"
ready=$("$ctl" start "$repo")
[[ $ready == "Ready: http://127.0.0.2:3031 commit=$EXPECTED_SHA image=$IMAGE_ID container=abcdef012345" ]]
echo 'F1 and F2 integrated' > "$run/FIXREPORT.md"
journal ship --run "$run" "$ready" | python3 -c '
import json, os, sys
state = json.load(sys.stdin)
assert state["stage"] == "shipped" and state["release"]["sha"] == os.environ["EXPECTED_SHA"]
'
[[ -s $run/VALIDATION.md ]]
default_ready=$(JUICE_BIND='' "$ctl" start "$repo")
[[ $default_ready == "Ready: http://127.0.0.1:3031 commit=$EXPECTED_SHA image=$IMAGE_ID container=abcdef012345" ]]
grep -qx 'publish 0.0.0.0:3031' "$LOG"
RUNNING_IMAGE=wrong reject "$ctl" start "$repo"
STANDALONE_ONLY=1 "$ctl" stop "$repo"
grep -qx standalone "$LOG"
grep -qx 'build juice-shop' "$LOG" && grep -qx down "$LOG" || exit 1
JUICE_PORT=0 reject "$ctl" start "$repo"
DOCKER_HOST=ssh://remote reject "$ctl" start "$repo"
# A container check reuses the dependency volume keyed to package.json, hands the tree
# back to the caller's own ids, and keeps the check's exit status even when it exits.
: > "$LOG"
deps=$tmp/deps-cache
JUICE_DEPS_CACHE=$deps "$ctl" test "$repo" "npm run test:api" >/dev/null
grep -qx 'test ( npm run test:api ); rc=$?; chown -R '"$(id -u):$(id -g)"' /juice-shop; exit $rc' "$LOG"
[[ $(find "$deps" -maxdepth 1 -type d -name 'node-modules-*' | wc -l) == 1 ]]
JUICE_DEPS_CACHE=$deps "$ctl" test "$repo" "npm run test:docker" >/dev/null
[[ $(find "$deps" -maxdepth 1 -type d -name 'node-modules-*' | wc -l) == 1 ]]
grep -q 'chown -R' "$LOG" || exit 1
JUICE_DEPS_CACHE=$deps JUICE_DEPS=clean "$ctl" test "$repo" "npm ci" >/dev/null
[[ $(find "$deps" -maxdepth 1 -type d -name 'node-modules-*' | wc -l) == 2 ]]
JUICE_DEPS=bogus reject "$ctl" test "$repo" "npm ci"
# Exercise the public bootstrap with a local Git mirror; never hit GitHub.
unset JUICE_BIND
export GIT_CONFIG_GLOBAL="$tmp/gitconfig" STATE="$tmp/running"
git config --global "url.file://$repo.insteadOf" https://github.com/juice-shop/juice-shop.git
bootstrap=$project/scripts/start-demo.sh
checkout="$tmp/baseline checkout"
: > "$LOG"
FAIL_BUILD=1 reject "$bootstrap" "$checkout"
[[ ! -e $STATE ]] && ! grep -q '^up ' "$LOG" || exit 1
: > "$LOG"
"$bootstrap" "$checkout"
[[ $(git -C "$checkout" branch --show-current) == remediation && -e $STATE ]]
grep -qx 'publish 0.0.0.0:3031' "$LOG"
[[ $(grep -cx context "$LOG") == 1 && $(grep -cx version "$LOG") == 1 ]] || {
  echo 'Cold baseline should discover the engine and Compose CLI once.' >&2; exit 1;
}
"$bootstrap" "$checkout"
BOUND_PORT=3011 reject "$bootstrap" "$checkout"
RUNNING_IMAGE=mismatched reject "$bootstrap" "$checkout"
reject "$bootstrap" "$repo" # unrelated checkout; never repurpose it
touch "$checkout/untracked"
reject "$bootstrap" "$checkout"
[[ $(grep -c '^up ' "$LOG") == 1 && $(grep -c '^build ' "$LOG") == 1 ]]
echo 'Delivery helper tests passed.'
