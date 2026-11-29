# Project workflow

The global workflow rules apply (branches, commits, pull requests, batched
releases). This file adds what is specific to this project.

## Set up, run, test, build

- Install: `python -m pip install --require-hashes -r requirements.lock`
  (Python 3.13). `requirements.txt` holds the pins; regenerate the lock after
  changing it with
  `uv pip compile requirements.txt --generate-hashes --python-version 3.13 --python-platform windows --no-header -o requirements.lock`.
- Run the app: `python app.py`. Run the bot from the command line:
  `python bot.py --help`. `python bot.py --test` only reports what it sees.
- Tests: `python -m unittest discover -s tests -t . -v`. They are offline:
  never tap the game or talk to BlueStacks in a test.
- Build: `build.bat` makes `TokyoGhoulBot.exe` with the rules and images
  packed inside it. Check a build with
  `TokyoGhoulBot.exe --self-test report.json` (exit code 0 and `"ok": true`).
- CI (`.github/workflows/build.yml`) runs the tests, builds and self-tests the
  exe on every pull request. On `main`, the `decide` job checks whether the
  version has a release yet; if not, the `release` job waits for the owner to
  approve it (GitHub environment `release`), then signs and publishes.
- `main` is protected: changes go through a pull request whose `build` check
  passes (admins included); no force-push or deletion. Actions must be pinned
  to a full commit SHA, releases are immutable once published, and Dependabot
  security updates are on.

## Versions and releases

- The version lives in `tgbot/__init__.py` and `packaging/version_info.txt`;
  `tests/test_version.py` checks they match and that `CHANGELOG.md` has a dated
  section for it.
- A release publishes `TokyoGhoulBot-<version>-Windows-x64.exe`,
  `SHA256SUMS.txt`, and `update.json` with its signature `update.json.sig`.
  The app's updater (`tgbot/updater.py`) only installs an update whose
  manifest verifies against the public key built into it.
- The signing key's public half is `packaging/update-signing-key.pub` and the
  same text is `PUBLIC_KEY` in `tgbot/updater.py` (a test checks they match).
  The private half is the `UPDATE_SIGNING_KEY` secret of the `release`
  environment (not a repository secret), so only an approved release run from
  `main` can read it; never commit it. Without it, CI refuses to publish.
- The updater checks the downloaded exe's signed SHA-256 when downloading, and
  its swap helper checks it again with `certutil` right before replacing the
  exe; keep both checks when changing either.

## Rules for this project

- Data the app ships (rules, images, ward names) is under `data/` and is packed
  into the exe. Files the person changes (`data/app_settings.json`,
  `data/progress.json`, renamed wards) are written next to the exe and are
  never committed; `.gitignore` lists them.
- `unknown/` holds screenshots of the person's game: never commit them or put
  them in an issue or pull request.
- After changing `tgbot/app.py`, `tgbot/ui.py` or anything the exe packs,
  rebuild with `build.bat` before saying a change is done.
