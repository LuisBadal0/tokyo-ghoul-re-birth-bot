#!/usr/bin/env bash
# Decides whether this run of build.yml on main publishes the current version, and
# prints "publish=true|false" and "tag=v<version>" for $GITHUB_OUTPUT.
#
# Only the push that changes the version publishes it. A later push keeps the
# version, so it neither publishes nor asks for approval, even while the release
# still waits or after its run failed: it would publish code the release notes
# don't describe. A run started by hand publishes a version that has no release.
#
# Reads VERSION, EVENT (push or workflow_dispatch), BEFORE (main's commit before
# the push), GH_REPO and GH_TOKEN. Test: bash .github/scripts/test-decide-release.sh
set -euo pipefail

if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "::error::Unexpected version '$VERSION'." >&2
  exit 1
fi
tag="v$VERSION"

decide() { # true or false, and why
  echo "$2" >&2
  echo "publish=$1"
  echo "tag=$tag"
  exit 0
}

# A draft left by a run that was cut short is not a release.
if [ "$(gh release view "$tag" --json isDraft --jq .isDraft 2>/dev/null)" = false ]; then
  decide false "::notice::$tag is already released. Bump the version to publish a new release."
fi

if [ "$EVENT" = workflow_dispatch ]; then
  decide true "Publishing $tag after approval (run by hand)."
fi

# The version before this push, from the first file in .github/version-files, read
# as version.sh does. GitHub's error text has no version, so it reads as none.
previous=$(gh api -H "Accept: application/vnd.github.raw" \
  "repos/$GH_REPO/contents/tgbot/__init__.py?ref=$BEFORE" 2>/dev/null |
  sed -n "s/^__version__[[:space:]]*=[[:space:]]*[\"']\([^\"']*\)[\"'].*/\1/p" || true)
if [ "$previous" = "$VERSION" ]; then
  decide false "::notice::$tag was set by an earlier push to main, and only that push's run publishes it. If that run failed, re-run it, or run this workflow by hand on main."
fi
if [ -z "$previous" ]; then
  echo "::warning::Couldn't read the version before this push (at ${BEFORE:-no commit}), so publishing $tag as if this push set it." >&2
fi
decide true "Publishing $tag after approval."
