#!/usr/bin/env bash
# Tests decide-release.sh with a stand-in for gh: nothing here reaches GitHub.
# Usage, from the repository root: bash .github/scripts/test-decide-release.sh
set -uo pipefail

script="$(cd "$(dirname "$0")" && pwd)/decide-release.sh"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
failures=0

# The stand-in knows one published release (RELEASED), one unpublished draft
# (DRAFT) and tgbot/__init__.py as it was at one commit (commit "before", with
# the version PREVIOUS). Like gh, it prints GitHub's error for anything else, and
# for every release while GitHub is down (DOWN).
mkdir "$dir/bin"
cat > "$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
case "$*" in
  "release view "*)
    if [ -n "$DOWN" ]; then echo "HTTP 502: Server Error" >&2; exit 1
    elif [ -n "$RELEASED" ] && [ "$3" = "$RELEASED" ]; then echo false
    elif [ -n "$DRAFT" ] && [ "$3" = "$DRAFT" ]; then echo true
    else echo "release not found" >&2; exit 1; fi ;;
  "api "*" repos/owner/app/contents/tgbot/__init__.py?ref=before")
    if [ -n "$PREVIOUS" ]; then
      printf '"""A bot."""\n\n# Also in version_info.txt.\n__version__ = "%s"\n' "$PREVIOUS"
    else
      echo '{"message":"Server Error","status":"502"}'; echo "gh: HTTP 502" >&2; exit 1
    fi ;;
  *) echo '{"message":"Not Found","status":"404"}'; echo "gh: HTTP 404: $*" >&2; exit 1 ;;
esac
GH
chmod +x "$dir/bin/gh"

# The script reads CHANGELOG.md from the folder it runs in.
mkdir "$dir/clean" "$dir/pending"
printf '## [Unreleased]\n\n## [1.9.0] - 2026-01-02\n\n- A change.\n' > "$dir/clean/CHANGELOG.md"
printf '## [Unreleased]\r\n\r\n### Added\r\n\r\n- Merged later.\r\n\r\n## [1.9.0] - 2026-01-02\r\n\r\n- A change.\r\n' > "$dir/pending/CHANGELOG.md"

decide() { # VAR=value ...
  (cd "$dir/$changelog" && env PATH="$dir/bin:$PATH" GH_REPO=owner/app EVENT=push BEFORE=before VERSION=1.9.0 \
    RELEASED= DRAFT= PREVIOUS= DOWN= "$@" bash "$script" 2> "$dir/log")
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
expect "doesn't take a leftover draft for a release" true "after approval" PREVIOUS=1.8.3 DRAFT=v1.9.0
expect_error "fails when the previous version can't be read" "Couldn't read the version before this push" PREVIOUS=
expect_error "fails when there is no previous commit" "Couldn't read the version before this push" PREVIOUS=1.8.3 BEFORE=
expect_error "fails when GitHub can't say whether the version is released" "HTTP 502" PREVIOUS=1.8.3 DOWN=1
expect "publishes by hand a version with no release" true "by hand" $hand BEFORE= PREVIOUS=1.9.0
expect "doesn't publish by hand a released version" false "already released" $hand BEFORE= RELEASED=v1.9.0
expect_error "fails by hand when GitHub can't say whether the version is released" "HTTP 502" $hand BEFORE= DOWN=1
expect_error "refuses a version that isn't X.Y.Z" "Unexpected version" VERSION=1.9.0-beta PREVIOUS=1.8.3
changelog=pending
expect_error "doesn't publish by hand changes the notes don't list" "Unreleased" $hand BEFORE=
expect "publishes a push that changes the version whatever Unreleased lists" true "after approval" PREVIOUS=1.8.3

[ "$failures" -eq 0 ] || { echo "$failures failed"; exit 1; }
