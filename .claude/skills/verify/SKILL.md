---
name: verify
description: Run this project and check a change the way a user would, then report the evidence. Use before saying a change is done, before committing, and when asked to verify, test or try a change.
---

# Verify a change

Passing unit tests is not enough. Run the real thing, use the changed feature
as a user would, and report what you saw.

## 1. Fast checks

```powershell
python -m unittest discover -s tests -t . -v
bash .github/scripts/version.sh
```

Run them first; fix failures before going further. They are offline: no
BlueStacks, game or update server.

## 2. Start the project

- The window: `python app.py`. It opens "Tokyo Ghoul bot" (960x1000) and is
  ready when the line under the title shows the version ("v1.4.0"). It needs no BlueStacks to open;
  without BlueStacks, Start stops with "Could not start: is BlueStacks open?".
- Do not let a check tap the real game. Drive the window without pressing
  Start, or simulate a run the way the existing checks do: feed the app fake
  bot log lines through `App._track`, or start a stand-in bot process
  (`python -c "print('...')" --control`): replace `App._command` with one that
  calls the real method first, which sets up the queue and totals, and returns
  the stand-in's command line instead.
- Never let a check write over the person's own files: before creating `App`,
  patch `paths.PROGRESS` and `paths.SETTINGS` to scratch files and stub
  `App._store`.
- The exe: `build.bat`, then the self-test (exit 0, `"ok": true`). The exe has no
  console, so PowerShell doesn't wait for a plain call: wait for it, as CI does,
  before reading the report. To check it works on its own, copy only the exe to an
  empty folder and run the self-test there.

  ```powershell
  $p = Start-Process .\TokyoGhoulBot.exe -ArgumentList '--self-test', 'self-test.json' -Wait -PassThru
  $p.ExitCode; Get-Content self-test.json
  ```

## 3. Use the change

Main flows, as "do this → expect that":

- Queue wards (click cards) → the Queue panel lists them in order with runs and
  difficulty and the total runs.
- All runs / All difficulty → every card changes; the panel refreshes once.
- Fake a run of queued wards (`Ward #N <name> (A): starting run k/r`,
  `Ward #N <name>: k/r runs done`, `Quests cleared this session: k`,
  `Next: Ward #N`) → panel highlights the current ward with runs left; the line
  under the title shows "● Running · Ward #N ... · done/total" and the thin line
  under the header fills; `data/progress.json` (the patched copy) has the counts.
- Stop, then Start with the same queue → asks to continue; Yes gives the bot
  only the remaining runs.
- Pause / Resume (fake "Paused." / "Resumed." lines) → button, the line under
  the title (amber "Paused") and panel follow.
- Click the ACTIVITY header → the log folds to one line (its latest entry) and
  back; the choice is kept in the settings.
- A stand-in bot that exits without "Stopped (...)" after "Running. F8" → crash
  path: notify and, with the shutdown option, shutdown first (stub
  `shutdown_pc`, `notify_stop`; never shut the PC down for real).
- Updater changes → `tests/test_updater.py`, plus the helper on dummy files
  with `UPDATE_LAUNCH=0`; never download or install a real update in a check.
- Window changes → screenshot the window (Pillow `ImageGrab`) at 960x1000 and
  at the minimum 900x760, and look at it.

Exercise the flows the change touches, plus one neighbouring flow it could
break.

## 4. Report

- What you ran and what each step showed (output, screenshots, logs with
  personal data removed; game screenshots can show a player name).
- What you could not verify, and why (for example: a real run in the game).
- Put the same summary in the PR's **Checks** section.

## Rules

- Never skip a failing or flaky test, add sleeps, or retry until it passes.
  Find the cause; if you cannot, say so and leave the test failing.
- Do not weaken, skip or delete tests, or change CI, hooks or `REVIEW.md`, to
  make a change pass. New tests for the change, and updates to tests for
  behaviour it changes on purpose, go in the same PR; say in **Checks** why each
  existing test changed.
- After three failed rounds of fixing, stop and ask the owner.
