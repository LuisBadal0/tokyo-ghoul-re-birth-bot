#!/usr/bin/env bash
# Decides whether this run of build.yml on main publishes the current version, and
# prints "publish=true|false" and "tag=v<version>" for $GITHUB_OUTPUT.
#
# Only the push that changes the version publishes it. A later push keeps the
# version, so it neither publishes nor asks for approval, even while the release
# still waits or after its run failed: it would publish code the release notes
# don't describe. A run started by hand publishes a version that has no release,
# unless main already has changes for the next one. When GitHub doesn't answer,
# this fails instead of guessing: re-run the job.
#
# Reads VERSION, EVENT (push or workflow_dispatch), BEFORE (main's commit before
# the push), GH_REPO, GH_TOKEN and, from the current folder, CHANGELOG.md.
# Test: bash .github/scripts/test-decide-release.sh
set -euo pipefail

decide() { # true or false, and why
  echo "$2" >&2
  echo "publish=$1"
  echo "tag=$tag"
  exit 0
}
fail() { echo "::error::$1" >&2; exit 1; }

[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Unexpected version '$VERSION'."
tag="v$VERSION"

# Only GitHub's 404 means there is no release. This address leaves out drafts, such
# as one left by a run that was cut short. The release job has the same check.
if reply=$(gh api "repos/$GH_REPO/releases/tags/$tag" --jq .tag_name 2>&1); then
  decide false "::notice::$tag is already released. Bump the version to publish a new release."
elif [[ "$reply" != *"(HTTP 404)"* ]]; then
  fail "Couldn't check whether $tag is released: $reply"
fi

if [ "$EVENT" = workflow_dispatch ]; then
  pending=$(awk '/^## / { found = index($0, "## [Unreleased]") == 1; next } found && /^[[:space:]]*- /' CHANGELOG.md)
  [ -z "$pending" ] ||
    fail "CHANGELOG.md lists changes under Unreleased, which $tag's notes would leave out. Move them to $tag's section, or release a new version."
  decide true "Publishing $tag after approval (run by hand)."
fi

# The version before this push, from the first file in .github/version-files, read
# as version.sh does. GitHub's error text has no version, so it reads as none.
# Without a commit, GitHub would answer with main's current version.
[ -n "$BEFORE" ] || fail "The commit before this push is missing (BEFORE)."
previous=$(gh api -H "Accept: application/vnd.github.raw" \
  "repos/$GH_REPO/contents/tgbot/__init__.py?ref=$BEFORE" |
  sed -n "s/^__version__[[:space:]]*=[[:space:]]*[\"']\([^\"']*\)[\"'].*/\1/p") || true
[ -n "$previous" ] ||
  fail "Couldn't read the version before this push (at $BEFORE). Re-run this job. If it keeps failing and this push is a release, run this workflow by hand on main."
if [ "$previous" = "$VERSION" ]; then
  decide false "::notice::$tag was set by an earlier push to main, and only that push's run publishes it. If that run failed, re-run it, or run this workflow by hand on main."
fi
decide true "Publishing $tag after approval."
