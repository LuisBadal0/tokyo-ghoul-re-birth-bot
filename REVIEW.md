# Review guide

What a reviewer (person or agent) checks in every pull request. Reviews use the
copy of this file on `main`; a pull request that edits it does not change how
that same pull request is reviewed.

## Focus

- Correctness: does the change do what the PR says, including edge cases and
  error paths?
- Evidence: does **Checks** show the change was run, not only that unit tests
  pass? Say so when it was not.
- Tests: are new behaviours covered, preferably by a test that uses the feature
  as a user would? Were any existing tests changed, weakened, skipped or
  deleted, and does **Checks** say why?
- Secrets and privacy: no credentials, account data, device identifiers or
  personal data in code, fixtures, logs or screenshots.
- Scope: one focused change; `CHANGELOG.md` updated if users notice it.

## Project rules

- Tests never tap the game, talk to BlueStacks or reach the update server.
- No game screenshots (`unknown/`, or crops showing a player name) in the diff,
  fixtures or the PR description.
- The updater keeps all of its checks: signature before parsing, newer
  versions only, signed size and SHA-256 on download, `--self-test` of the new
  exe, and the helper's SHA-256 check right before the swap. A change that
  removes or loosens one is **Important**.
- The signing key is only ever read from the `release` environment, inside the
  release job. A workflow change that exposes it to another job, prints it,
  or runs third-party code in that job is **Important**.
- Every action in `.github/workflows` is pinned to a full commit SHA.
- Files the person changes (settings, progress, renamed wards) are written
  next to the exe, never into the packed `data/`, and updates never touch them.
- Rules and images added under `data/` come with a rule that uses them, and
  `tests/test_data.py` still finds every image a rule names.

## Findings

Tag each finding:

- **Important**: must be fixed before merging.
- **Nit**: optional improvement.
- **Pre-existing**: a problem the change did not introduce.

## Review rounds

If a pull request reaches a third round of review on the same problems, stop
listing findings and recommend rethinking the approach instead.

## Keep it short

When a review misses a bug that later breaks something, add a rule above. Remove
rules that no longer catch anything.
