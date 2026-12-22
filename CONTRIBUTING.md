# Contributing

## Set up

Windows 10 or 11 with Python 3.13. Install the dependencies from the lockfile:

```powershell
python -m pip install --require-hashes -r requirements.lock
```

To try the bot for real you also need BlueStacks 5 with the game open
(portrait, 1080x1920) and **Settings → Advanced → Android Debug Bridge**
turned on. Nothing else in this file needs BlueStacks.

## Run

```powershell
python app.py              # the window
python bot.py --test       # print what the bot sees on the game screen, without tapping
python bot.py --help       # every command-line option
```

Run from source, the app reads and writes the project's own `data/` folder.
Without BlueStacks the window still opens and every control works; pressing
Start then stops with "Could not start: is BlueStacks open?".

## Test

```powershell
python -m unittest discover -s tests -t . -v
```

The tests are offline: they never touch BlueStacks, the game or the update
server. After changing the window or anything packed into the exe, also build
and self-test it:

```powershell
build.bat
TokyoGhoulBot.exe --self-test report.json   # exit code 0 and "ok": true in report.json
```

## Verify

Before opening a pull request, run the change as a user would and write what
you ran and saw in **Checks**. For agents this is the `verify` skill in
`.claude/skills/verify/`. The scripts in `.claude/hooks/` install dependencies
when an agent session starts, format each file the agent edits, and run the
fast checks whenever the agent finishes with uncommitted changes, sending it
back to fix failures. Claude Code runs them from `.claude/settings.json` and
Codex from `.codex/hooks.json`. Codex asks you to trust the project's hooks the
first time, and again after they change (`/hooks`). On Windows both run the
scripts with Git Bash, which must be installed. Agents sometimes write files
with shell commands, which aren't formatted on edit, so the fast checks should
include the formatter's check. `bash .claude/hooks/test-hooks.sh` tests the
scripts. Reviews follow [REVIEW.md](REVIEW.md); change it, CI or hooks in
their own pull request. Tests for a change go in the same pull request as the
change.

Screenshots of the game (for example from `unknown/`) can show your player
name or account: crop or blur them before putting them in a pull request.

## Branches and pull requests

- Branch from `main`: `feature/<name>`, `fix/<name>`, `chore/<name>` or
  `docs/<name>`, lowercase and hyphenated. One focused change per branch.
- Open a pull request and fill in the template: **Changes**, **Checks** and
  **Version**. CI must pass. Pull requests are squash-merged and the branch is
  deleted.
- If users will notice the change, add a bullet under **Unreleased** in
  `CHANGELOG.md`, written for them, under **Added**, **Changed**, **Fixed** or
  **Removed**. Leave the version alone.

## Versions and releases

The version follows [semantic versioning](https://semver.org) and lives in
`tgbot/__init__.py` and `packaging/version_info.txt` (listed in
`.github/version-files`). CI fails if they disagree.

Releases are batched. When the maintainer decides to release, a separate pull
request on `chore/release-x.y.z`, titled `Release x.y.z (vx.y.z)`:

- picks MAJOR, MINOR or PATCH from everything under **Unreleased**;
- bumps the version in both files;
- renames **Unreleased** to `[x.y.z] - YYYY-MM-DD` and adds a new, empty
  **Unreleased** above it.

When it merges, CI builds and self-tests `TokyoGhoulBot.exe`. The release then
waits for the maintainer to approve the `release` environment run, which signs
the in-app update manifest (`update.json`) and publishes GitHub release
`vX.Y.Z` with the exe, `SHA256SUMS.txt` and the signed manifest. Its notes are
the version's `CHANGELOG.md` section, with each wrapped bullet joined into one
line, then GitHub's "What's Changed" list of merged pull requests and the
compare link to the previous release. CI fails when the current version has no
dated section with at least one bullet.

Only the merge that changes the version publishes it: later merges neither
publish nor ask for approval, even while the release still waits. If the release
run fails, re-run its failed jobs, which publishes the release's own commit (not
once a newer version is out: GitHub could then offer the older one as the latest).
If that can't work, because the commit itself doesn't build or the run is too old
(GitHub allows re-runs for 30 days), merge any fix and run **Build** by hand on
`main` (**Actions → Build → Run workflow**). That publishes `main` as it is now,
after the same approval. It refuses while **Unreleased** lists changes, which the
notes would leave out: move them to the version's own section, or release a new
version instead. A version that is already released is not published again;
releases cannot be changed once published.

Installed copies of the app find the release by themselves and offer an
**Update** button. They install it only if `update.json` is signed with the
project's key, so a release is never published unsigned.

## What not to commit

Credentials, tokens, keys (the update signing key above all), `.env` files,
account or device data, game screenshots, logs with personal data, and build
output (`TokyoGhoulBot.exe`). Release files belong on GitHub Releases.

Keep real credentials outside the project folder. `.claude/settings.json`
denies Claude Code the obvious ways of reading secret files (its file tools and
commands like `cat`), but a script or a search can still open them, and Codex
has no such rules. On macOS, Linux and WSL2, Claude Code's sandbox can enforce
this for every command (`sandbox.filesystem.denyRead`); on native Windows it
doesn't run.
