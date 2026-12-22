# Agent instructions

## Workflow

- Never commit to `main`. Branch from `main` as `feature/`, `fix/`, `chore/` or
  `docs/` plus a lowercase, hyphenated name. Keep one focused change per branch.
- Open a pull request using the template (Changes, Checks, Version). Merge only
  when the owner asks; merges are squash merges.
- Releases are batched. A PR that changes what users get adds a bullet under
  **Unreleased** in `CHANGELOG.md` and keeps the version.
- Release only when the owner asks: a release PR on `chore/release-x.y.z`,
  titled `Release x.y.z (vx.y.z)`, bumps every file in `.github/version-files`
  and renames **Unreleased** to `[x.y.z] - YYYY-MM-DD`, with a new, empty
  **Unreleased** above it. Merging it builds and self-tests the exe; the owner
  then approves the `release` environment run, which signs `update.json` and
  publishes the release. Its notes are that section, each wrapped bullet joined
  into one line, followed by GitHub's list of merged pull requests and the
  compare link to the previous release. Later merges don't publish it: if its
  run fails, the owner re-runs it, or runs **Build** by hand on `main`.
- Never commit secrets, account data or build output.
- Keep real secrets outside the project folder. The deny rules in
  `.claude/settings.json` stop Claude's file tools and simple shell reads
  (`cat`, `head`, `tail`) of secret files, but a script or a search such as
  `grep -r` can still open them, and Codex has no such rules.

## Verification

- Before saying a change is done, use the `verify` skill
  (`.claude/skills/verify/SKILL.md`): run the fast checks, then run the project
  and use the change as a user would. Report what you ran and what it showed in
  the PR's **Checks** section, including what was not verified.
- Never say a check passed without running it in this session and showing
  its output.
- For a bug, first reproduce it with a test that fails, then fix it and show
  the same test passing.
- Prefer tests that use the feature end to end. For code with clear rules
  (parsing, encoding, money, migrations), add property tests.
- Never skip a failing or flaky test, add sleeps, or retry until it passes. If
  you cannot find the cause, say so.
- A change never loosens its own checks: don't weaken, skip or delete tests,
  or change CI, hooks or `REVIEW.md`, to make it pass. Changes to CI, hooks and
  `REVIEW.md` get their own PR. New tests for the change belong in the same PR,
  and so do updates to tests for behaviour it changes on purpose; **Checks**
  says why each existing test changed.
- After three failed rounds of fixing the same problem, stop and ask the owner.
- Reviews follow `REVIEW.md`. Before opening a pull request that changes logic in
  code, CI, hooks or scripts, run `/code-review high` once, on the finished diff,
  plus `/security-review` when it touches credentials, network code, the updater
  or CI. Fix each finding, or say in **Checks** why it stays, then rerun the
  tests. Review again only when a fix changed the approach.
- Don't review documentation, text, version bumps or files copied unchanged from
  the project template. Say in **Checks** that the review was skipped, and why.
- Hooks in `.claude/settings.json` (Claude Code) and `.codex/hooks.json`
  (Codex) run the same scripts: they install dependencies when a session starts
  (`.claude/hooks/setup.sh`) and run the fast checks before the agent stops with
  uncommitted changes or commits it hasn't pushed (`run-checks.sh`). Reading
  secrets and force-pushing are denied in `.claude/settings.json`.

## Project

A Windows app that plays the mobile game Tokyo Ghoul: re Birth in BlueStacks:
it takes screenshots over ADB, matches button images (OpenCV) against rules,
and taps. `tgbot/app.py` is the Tkinter window; it runs the bot
(`tgbot/bot.py`) as a child process of the same program and follows its log.
`tgbot/wards.py`, `tgbot/story.py`, `tgbot/strike.py` and `tgbot/raid.py` play the four modes (`tgbot/banner.py`
notices a ward the game changed), `tgbot/pacing.py` sets the
bot's human-like pace (waits, breaks, tap spread, time limit) and
`tgbot/human.py` is the app's "Human-like behaviour" window for it,
`tgbot/shutdown_window.py` is the "When the bot stops" window behind the
footer's Shutdown chip, `tgbot/device.py`
talks to BlueStacks, `tgbot/updater.py` installs signed updates,
`tgbot/scan.py` is the scan mode behind the app's "Update wards" (it updates
changed wards and adds new ones), `tgbot/glyphs.py` reads a ward's "#NN" in
the Incident list and on its screen (with the characters in
`data/wards/digits`), `tgbot/wards.py` runs that scan during a run
when a queued ward changed, then plays each queued ward by its name wherever it
is now, `tgbot/capture_ward.py` is the developer command that
saves one ward's pictures and name by hand,
`tgbot/release_notes.py` reads the version's `CHANGELOG.md` section for the
"What's new" window shown once per version, and `tgbot/selftest.py` checks a
built exe. `data/` holds the rules, button images and ward pictures, which
`build.bat` packs with `CHANGELOG.md` into the single-file
`TokyoGhoulBot.exe` (PyInstaller).

## Commands

| Task  | Command |
|-------|---------|
| Setup | `python -m pip install --require-hashes -r requirements.lock` (Python 3.13) |
| Run   | `python app.py` (the window), `python bot.py --test` (what the bot sees, no taps) |
| Test  | `python -m unittest discover -s tests -t . -v` |
| Build | `build.bat`, then the self-test as in the `verify` skill, which waits for the exe (exit 0 and `"ok": true`) |

`requirements.txt` holds the pins; after changing it, regenerate the lock with
`uv pip compile requirements.txt --generate-hashes --python-version 3.13 --python-platform windows --no-header -o requirements.lock`.
`tests/test_dependency_pins.py` fails while the two files disagree, which is how
a Dependabot pull request (it bumps `requirements.txt` only) shows up: regenerate
the lock on its branch, then check the new versions as the `verify` skill says.

## Version files

- `tgbot/__init__.py` (`__version__`)
- `packaging/version_info.txt` (the exe's Windows version info)

`tests/test_version.py` checks they match, that the updater accepts the
version's format, and that `CHANGELOG.md` has a dated section for it.

## Project rules

- Tests are offline: never tap the game, talk to BlueStacks or reach the
  update server in a test. Use fakes, such as the throwaway signing key in
  `tests/test_updater.py`.
- `unknown/` holds screenshots of the person's game, which can show their
  player name: never commit them or put them in an issue or pull request.
- Data the app ships (rules, images, ward names) is under `data/` and is packed
  into the exe. Files the person changes (`data/app_settings.json`,
  `data/progress.json`, and wards the bot updated in `data/updated-wards/`)
  are written next to the exe and are never committed. The exe never writes
  into `data/wards`, which next to an exe built in the project folder is the
  shipped one. Run from source, updated wards go into the shipped `data/wards`
  itself, to commit on purpose.
- After changing `tgbot/app.py`, `tgbot/ui.py` or anything the exe packs,
  rebuild with `build.bat` and run the self-test before saying a change is done.
- Updates: a release publishes `TokyoGhoulBot-<version>-Windows-x64.exe`,
  `SHA256SUMS.txt`, and `update.json` with its signature `update.json.sig`.
  The updater installs an update only when the manifest verifies against
  `PUBLIC_KEY` in `tgbot/updater.py` (the same key as
  `packaging/update-signing-key.pub`; a test checks they match), the download
  matches the signed SHA-256, the new exe passes `--self-test`, and the swap
  helper finds the same SHA-256 right before replacing the exe. Keep every one
  of these checks when changing the updater.
- The private signing key is the `UPDATE_SIGNING_KEY` secret of the `release`
  environment (required reviewer: the owner; `main` only). Never commit it,
  print it or move it to a repository secret. Without it, CI refuses to publish.
- `main` is protected: pull requests only, squash merges, the required checks
  must pass, no force-push or deletion. Actions must be pinned to a full commit
  SHA, and releases are immutable once published.
