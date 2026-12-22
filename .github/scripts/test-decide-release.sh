#!/usr/bin/env bash
# Tests decide-release.sh, and the release job's own "already released" check in
# build.yml, with a stand-in for gh: nothing here reaches GitHub.
# Usage, from the repository root: bash .github/scripts/test-decide-release.sh
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
script="$here/decide-release.sh"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
failures=0

# The stand-in knows one published release (RELEASED) and tgbot/__init__.py at one
# commit (commit "before", with the version PREVIOUS) and on main (no commit, with
# VERSION). Like gh, it prints GitHub's error for anything else, and for every
# release while GitHub is down (DOWN).
mkdir "$dir/bin"
cat > "$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
error() { echo "{\"message\":\"$1\",\"status\":\"$2\"}"; echo "gh: $1 (HTTP $2)" >&2; exit 1; }
case "$*" in
  "api repos/owner/app/releases/tags/"*)
    [ -z "$DOWN" ] || error "Server Error" 502
    [ -n "$RELEASED" ] && [ "$2" = "repos/owner/app/releases/tags/$RELEASED" ] || error "Not Found" 404
    echo "$RELEASED" ;;
  "api "*" repos/owner/app/contents/tgbot/__init__.py?ref=before")
    [ -n "$PREVIOUS" ] || error "Server Error" 502
    printf '"""A bot."""\n\n# Also in version_info.txt.\n__version__ = "%s"\n' "$PREVIOUS" ;;
  "api "*" repos/owner/app/contents/tgbot/__init__.py?ref=") echo "__version__ = \"$VERSION\"" ;;
  *) error "Not Found" 404 ;;
esac
GH
chmod +x "$dir/bin/gh"

# The script reads CHANGELOG.md from the folder it runs in.
mkdir "$dir/clean" "$dir/pending"
printf '## [Unreleased]\n\n## [1.9.0] - 2026-01-02\n\n- A change.\n' > "$dir/clean/CHANGELOG.md"
printf '## [Unreleased]\r\n\r\n### Added\r\n\r\n- Merged later.\r\n\r\n## [1.9.0] - 2026-01-02\r\n\r\n- A change.\r\n' > "$dir/pending/CHANGELOG.md"

decide() { # VAR=value ...
  (cd "$dir/$changelog" && env PATH="$dir/bin:$PATH" GH_REPO=owner/app EVENT=push BEFORE=before VERSION=1.9.0 \
    RELEASED= PREVIOUS= DOWN= "$@" bash "$script" 2> "$dir/log")
}
changelog=clean

expect() { # name, publish, text in the log, VAR=value ...
  local name=$1 publish=$2 log=$3 out
  shift 3
  if ! out=$(decide "$@"); then
    echo "FAIL $name: exited with an error"; cat "$dir/log"; failures=$((failures + 1))
  elif [ "$out" != "$(printf 'publish=%s\ntag=v1.9.0' "$publish")" ]; then
    printf 'FAIL %s: got\n%s\n' "$name" "$out"; failures=$((failures + 1))
  elif ! grep -qF -- "$log" "$dir/log"; then
    printf 'FAIL %s: logged\n%s\n' "$name" "$(cat "$dir/log")"; failures=$((failures + 1))
  else
    echo "ok   $name"
  fi
}

expect_error() { # name, text in the log, VAR=value ...
  local name=$1 log=$2 out
  shift 2
  if out=$(decide "$@"); then
    printf 'FAIL %s: should have failed, got\n%s\n' "$name" "$out"; failures=$((failures + 1))
  elif [ -n "$out" ] || ! grep -qF -- "$log" "$dir/log"; then
    printf 'FAIL %s: got\n%s\n%s\n' "$name" "$out" "$(cat "$dir/log")"; failures=$((failures + 1))
  else
    echo "ok   $name"
  fi
}

hand="EVENT=workflow_dispatch"
expect "publishes the push that changes the version" true "after approval" PREVIOUS=1.8.3
expect "doesn't publish a push that keeps the version" false "earlier push" PREVIOUS=1.9.0
expect "doesn't publish a released version" false "already released" PREVIOUS=1.8.3 RELEASED=v1.9.0
expect_error "fails when the previous version can't be read" "Couldn't read the version before this push" PREVIOUS=
expect_error "fails when there is no previous commit" "commit before this push is missing" PREVIOUS=1.8.3 BEFORE=
expect_error "fails when GitHub can't say whether the version is released" "HTTP 502" PREVIOUS=1.8.3 DOWN=1
expect "publishes by hand a version with no release" true "by hand" $hand BEFORE= PREVIOUS=1.9.0
expect "doesn't publish by hand a released version" false "already released" $hand BEFORE= RELEASED=v1.9.0
expect_error "fails by hand when GitHub can't say whether the version is released" "HTTP 502" $hand BEFORE= DOWN=1
expect_error "refuses a version that isn't X.Y.Z" "Unexpected version" VERSION=1.9.0-beta PREVIOUS=1.8.3
changelog=pending
expect_error "doesn't publish by hand changes the notes don't list" "Unreleased" $hand BEFORE=
expect "publishes a push that changes the version whatever Unreleased lists" true "after approval" PREVIOUS=1.8.3

# The release job repeats the check after the approval, in a step of its own.
awk '/- name: Stop if this version is already released/ { step = 1; next }
  step && /^      - / { exit }
  run { sub(/^          /, ""); print }
  step && /^        run: \|/ { run = 1 }' "$here/../workflows/build.yml" > "$dir/step.sh"
[ -s "$dir/step.sh" ] || { echo "FAIL build.yml has no already-released check"; failures=$((failures + 1)); }

expect_step() { # name, exit code, output, VAR=value ...
  local name=$1 code=$2 output=$3 got=0
  shift 3
  : > "$dir/output"
  env PATH="$dir/bin:$PATH" GH_REPO=owner/app TAG=v1.9.0 GITHUB_OUTPUT="$dir/output" RELEASED= DOWN= "$@" \
    bash -e "$dir/step.sh" > "$dir/log" 2>&1 || got=$?
  if [ "$got" -ne "$code" ] || [ "$(cat "$dir/output")" != "$output" ]; then
    printf 'FAIL %s: exit %s, output "%s"\n%s\n' "$name" "$got" "$(cat "$dir/output")" "$(cat "$dir/log")"
    failures=$((failures + 1))
  else
    echo "ok   $name"
  fi
}
expect_step "the release job stops when the version is already released" 0 "done=true" RELEASED=v1.9.0
expect_step "the release job goes on when it isn't" 0 ""
expect_step "the release job fails when GitHub can't say" 1 "" DOWN=1

[ "$failures" -eq 0 ] || { echo "$failures failed"; exit 1; }
