# Tokyo Ghoul: re Birth bot

Plays Tokyo Ghoul: re Birth in BlueStacks for you:

- **Story**: in the book you choose (Tokyo Ghoul, Tokyo Ghoul √A or Tokyo
  Ghoul:re) on Normal, Hard or Hell, plays the first stage that is not cleared,
  presses **Begin Battle**, lets the battle auto-play, taps through the
  results and pop-ups, skips story scenes, and moves on to the next episode
  and chapter.
- **Territory wards**: plays a list of wards, e.g. ward #14 thirty times,
  then ward #2 fifty times, choosing the difficulty for each and moving
  between wards through **Territory → Incident**.
- **Strike**: opens the Strike ward with the highest ATK bonus (x1.1 to
  x1.4), sets the **Soul Bonus** to x5 and fights the **Weak**
  opponent, again and again until you have fewer than 5 souls, or, if you turn
  it on, buys 5 souls for 1 Kaku Gem and carries on.
- **Raid**: opens a raid target picked at random in **Territory → Raid** and
  plays it on the difficulty you choose (**C**, **B** or **A**: 1, 2 or 3
  souls a run), again and again until the souls run out, or, if you turn it on, buys 5 souls for 1 Kaku Gem and
  carries on.

It reads the screen with image matching and taps through ADB, so your mouse
stays free.

## Requirements

- Windows, BlueStacks 5 with the game open (portrait, 1080x1920). At any other
  size the bot stops at Start and says the size it found.
- BlueStacks **Settings → Advanced → Android Debug Bridge (ADB)** turned on.
  The bot uses the `HD-Adb.exe` that comes with BlueStacks. (With it off, the
  bot clicks with the real mouse instead, and waits while you use the PC. The
  ward queue and **Update wards** need it on: they scroll the Incident list,
  which mouse clicks cannot do, so they stop at Start and say so.)
- With more than one BlueStacks open, the bot asks each one which app it shows
  and uses the one the game is open in, whatever its ADB port.
- To run from source or rebuild the exe: Python 3 and
  `pip install -r requirements.txt`.

## Download

Get **`TokyoGhoulBot-<version>-Windows-x64.exe`** from the
[latest release](https://github.com/LuisBadal0/tokyo-ghoul-re-birth-bot/releases/latest),
rename it to `TokyoGhoulBot.exe` if you like, and put it in a folder of its
own (for example `Documents\Tokyo Ghoul bot`). It works on its own: the rules
and button images are inside it. The app keeps your settings, saved progress
and ward names in a `data` folder it makes next to the exe.

Windows may warn the first time you open it because it is not signed:
**More info → Run anyway**.

### Updates

About 20 seconds after it starts, and every few hours, the app looks for a
new version. To look right away, click the download button (an arrow into a tray) at the top right (it
then shows **Up to date**, or the reason it could not check). When there is a
new version, the button turns green with a dot; hold the
pointer over it to see the version. Click it to download the update; the app
checks its signature and size, and runs the new
version's self-test; then **Restart** closes the app, checks the
file once more, swaps the exe and opens the new version. If anything goes wrong the old version stays, and
the activity log says why. Updates never touch your `data` folder. The button
waits while the bot is running: stop it first.

The first time a new version starts, a **What's new** window lists what
changed in it, from the release notes the exe carries. **Got it** closes it
until the next version; **Release page** opens the version on GitHub.

## Using the app

Double-click **`TokyoGhoulBot.exe`** (or run `python app.py` from the source).

1. Have the game open on any screen with the bottom menu (Territory, Story,
   Team, ...). The bot taps **Story** or **Territory** (and **Strike** or **Raid**) itself.
2. In **Territory wards** the wards are grouped by colour (red, yellow,
   green, blue, purple; Kagune before Quinque), then Gold Ward, Common Front
   and Growth Ward, then any other ward (event wards, new kinds) by number. Click the wards to queue them, in the order to
   play them (the red badge shows the order), and set **runs** and the
   difficulty (C, B or A) on each card. To give every ward the same runs,
   type the number in **All runs** above the list and press **Set all**;
   click C, B or A in **All difficulty** to set every ward's difficulty. Or switch to **Story** at the top and
   pick the book, Normal, Hard or Hell, and how many quests (0 = until the book is
   caught up). In **Strike**, set how many quests (0 = until fewer than 5
   souls are left), and whether to **Buy 5 souls for 1 Kaku Gem** when they
   run out, **at most** how many times (0 = no limit). In **Raid**, pick the difficulty (C, B or A), how
   many quests (0 = until the souls run out), and whether to **Buy 5 souls for
   1 Kaku Gem**, **at most** how many times (0 = no limit).
3. Press **Start**. The **Queue** panel beside the ward list shows the wards
   in play order: finished ones ticked, the one being played highlighted with
   its runs left and a progress bar, then what comes next, and the runs done
   in total. The panel above the buttons shows the current run; the log
   below shows each step.
   **Pause** (or **F8**) holds the bot where it is and **Resume** carries on
   with the same queue and run count; **F10** or **Stop** ends it.
4. The runs done in a ward queue are saved as they happen (in
   `data/progress.json`). After a Stop, a crash or closing the app, pressing
   **Start** with the same wards in the same order asks whether to continue
   from there or start over. Finishing the whole queue clears it.

**Auto-repeat** (the card under the Queue) uses the game's AutoRepeat button on
the team screen: a ward with 10 or more runs left is played 10 at a time by
the game (40 runs = 4 blocks), and the rest one by one with the button off
(25 runs = 2 blocks, then 5 single runs). With it on, each ward in the
Queue shows its plan (`4 × 10`, `2 × 10 + 5`) and the Queue's foot the
number of blocks. While a block plays, the bot leaves
the button and the ward alone. It counts the runs from the game's own
counter, the "7/10 ON" above MENU in each battle: the Activity shows
"Auto-repeat run 7/10 · block 2/4" and the runs done go up one at a time.
When the **AutoRepeat Summary** shows, it makes sure the whole block is
counted, then taps Next. For **Human-like** breaks a block counts as
one, like a single run: the break (and the time limit) comes on the Summary,
before Next.

The **Human-like** chip (bottom left) opens **Human-like
behaviour**, which makes the bot play at a person's pace. **Play like a
person** turns all of it on or off; each part is set on its own:

- **Longer waits**: a share of taps (10%) waits 0.5 s up to a few seconds
  (3) more.
- **Breaks**: every 12 to 25 cleared quests, a 3 to 10 minute break. The
  line under the title says until when; **Pause** holds a break's clock and
  **Stop** ends it.
- **Tap spread**: taps land up to 6 px from a button's centre.
- **Time limit**: stop after so many hours of play (0, no limit, unless you
  set one). A ward queue continues from there on the next Start.

Numbers in a range are drawn again each time. Breaks and the time limit come
only after a cleared quest, never mid-battle. Changes apply from the next
Start. Using a bot can break the game's terms of service whatever its pace:
this makes it look less like one, it does not make it allowed.

Each card shows the ward's name in the game; when the game changes a ward,
the bot updates it (see below). The **Shutdown** chip next to it opens
**When the bot stops**: turn on **Shut down the PC** (and set after how many
seconds) to turn the PC off when the bot stops by itself or because of an
error (not when you stop it). The chip turns amber and says when
("Shutdown in 60 s") while it is on.

Whenever the bot stops without you (finished, stuck, emulator gone, or an
error), Windows shows a silent notification that stays until you dismiss it.

## Command line

```powershell
python bot.py                            # story: the book and difficulty that are open
python bot.py --book re --story-difficulty hard   # story: Tokyo Ghoul:re on Hard
python bot.py --wards 14:30 2:50:B       # ward 14 x30 on A, then ward 2 x50 on B
python bot.py --mode ward                # repeat the ward whose screen is open, on A
python bot.py --mode strike              # Strike: the highest ATK bonus ward, Soul Bonus x5, Weak opponent
python bot.py --mode strike --buy-souls --max-refills 5   # ...buying souls for 1 Kaku Gem, up to 5 times
python bot.py --mode raid                # Raid: a raid target at random on difficulty C, until the souls run out
python bot.py --mode raid --raid-difficulty A   # ...on A (3 souls a run)
python bot.py --mode raid --buy-souls --max-refills 5     # ...buying souls for 1 Kaku Gem, up to 5 times
python bot.py --runs 30 --shutdown       # stop after 30 quests, then shut the PC down
python bot.py --wards 14:30 --break-every 12-25 --break-minutes 3-10 --pause-chance 10 --max-hours 3
                                         # ...at a person's pace: breaks, longer waits, at most 3 hours
python bot.py --test                     # print what it sees, no taps
python bot.py --help                     # every option
```

| Option | What it does |
|---|---|
| `--mode strike` | Strike: the ward with the highest ATK bonus and the x5 Soul Bonus, until the souls run out |
| `--buy-souls`, `--max-refills 5` | Strike or Raid: when souls run out, buy 5 for 1 Kaku Gem (only at that price), at most 5 times (0 = no limit) |
| `--mode raid` | Raid: a raid target at random on difficulty C, until the souls run out |
| `--raid-difficulty B` | Raid: play on C (1 soul a run, default), B (2) or A (3) |
| `--book tg` / `root-a` / `re` | story book: Tokyo Ghoul, Tokyo Ghoul √A, Tokyo Ghoul:re |
| `--story-difficulty normal` / `hard` / `hell` | story difficulty (while one is locked, the bot plays the selected one) |
| `--wards 14:30 2:50:B` | ward queue: `ward:runs` or `ward:runs:difficulty` |
| `--difficulty B` | difficulty for wards that do not give one (default A) |
| `--runs N` | stop after N cleared quests |
| `--auto-repeat` | ward queue: play 10 runs at a time with the game's AutoRepeat while 10 or more are left |
| `--pause-chance 10`, `--pause-max 3` | this % of taps waits 0.5 s up to 3 s longer |
| `--break-every 12-25`, `--break-minutes 3-10` | a 3-10 minute break after every 12-25 cleared quests (drawn again each time) |
| `--tap-spread 6` | taps land up to this many pixels (0-15) from a button's centre (default 6) |
| `--max-hours 3` | stop after 3 hours of play, once the quest in play is cleared |
| `--shutdown`, `--shutdown-delay 300` | shut the PC down when the bot stops by itself or because of an error, after 60 (or 300) seconds |
| `--no-notify` | no Windows notification when the bot stops by itself |
| `--mouse` | click with the mouse even when ADB taps work |
| `--device 127.0.0.1:5565` | use this BlueStacks instance / ADB port (default: the one the game is open in) |

## When it stops by itself

- The ward queue or `--runs` is done.
- Story: every episode of the chosen book is cleared on the chosen difficulty.
- Strike: fewer than 5 souls are left for the x5 Soul Bonus (they refill over
  time) and buying is off or has reached its limit; recovering souls does
  not cost exactly 1 Kaku Gem; or no Strike ward has an ATK bonus (for example, the
  event is over).
- Raid: too few souls are left for the difficulty (one refills an hour) and buying is off or has
  reached its limit; recovering souls does not cost exactly 1 Kaku Gem; or the Raid
  list has no target (for example, the Territory Battle is over).
- Stuck for 10 minutes on screens it does not know. Each unknown screen is
  saved in `unknown/` after 60 seconds, so a rule can be added for it. Time
  spent paused does not count.
- The same button tapped 25 times in a row without the game moving on (the
  tap does not work on that screen). The screen is saved in `unknown/`.
  The limit is `max_repeats` in `data/rules.json`.
- None of the queued wards has an active incident, so nothing could be played.
  (Single wards without an incident are skipped and shown as skipped.)
- None of the queued wards was played because the game changed them (see
  **Wards** below). Single changed wards are skipped and marked **CHANGED**.
- The emulator stops answering (10 failed screenshots in a row). If the ADB
  link drops, the bot reconnects by itself first.
- An error in the bot itself (shown in the log). If the bot process is killed
  or dies without a word, the app notices and treats it the same way.

Each of these shows a Windows notification and, with the shutdown option on,
shuts the PC down. An error before the bot gets going (BlueStacks not open,
bad settings) only notifies: you have just pressed Start, so you are at the PC.

While a shutdown counts down, the **Stop** button turns into **Keep PC on**,
which cancels it; pressing **Start** again also cancels it. Outside the app,
run `shutdown /a`.

## How it works

The bot keeps taking screenshots and goes through the rules from top
to bottom: first `data/rules.json` (screens every mode shares: battle,
results, pop-ups), then `data/modes/<mode>.json` (finding and starting that
mode's next quest). It acts on the first rule whose image is on screen.
After a tap it waits `interval` seconds (1 s, plus up to 0.3 s at random) for
the game to react; when there is nothing to tap it looks again after
`poll_interval` (0.2 s). Both are set in `data/rules.json`.

- **Story**: from another tab it taps **Story**. On the book page it moves
  with **<** / **>** to the chosen book and opens it. On the chapter map it
  selects Normal, Hard or Hell (the selected tab has a glow), goes to chapter 1,
  and picks the first unlocked episode (teal title bar in Normal, orange in
  Hard, pink in Hell) without a **Clear** badge; when none is left it opens the next
  chapter, up to chapter 5.
- **Wards**: from another tab it taps **Territory**. On a ward's screen it reads the ward number from the header. If
  that ward has done its runs, or is not the one wanted, it goes back to the
  Incident list, scrolls to the next ward (the list is sorted by capture
  rate, so the order changes) and opens its **Details**. It selects the
  difficulty if that one is not lit, then presses **Confirm**.
- **Changed wards**: the first time a queued ward's screen opens, the bot
  reads its banner (top right): its colour and its title (Kagune, Quinque,
  Growth, Gold, Common Front, from `data/wards/titles`). If the banner no
  longer looks like the saved one *and* its colour or title is not what the
  ward's name in `wards.json` says, the game has changed that ward. When two
  screenshots in a row agree, the bot goes back without pressing **Confirm**
  and updates every ward, as **Update wards** does (**Scan wards** below).
  Then it plays each queued ward by its name, wherever the game put it: a
  queued "Ward #10 Blue Quinque Ward" that is now #12 is played as #12 ("The
  Blue Quinque Ward is now Ward #12 (it was Ward #10): playing it there"), and
  the app's queue and saved progress follow it. A queued ward that no ward is
  any more is skipped, and the app marks it **CHANGED**.
  This update runs once a session. A ward still changed after it is handled
  as before: when its banner is a normal ward's, the bot saves the new banner
  and name ("Updated ward #20: it is now the Blue Quinque Ward") and plays it;
  otherwise (an event's banner such as "One Who Devours", or exactly another
  ward's banner) it saves the screen in `unknown/`, goes back without pressing
  **Confirm**, moves on to the next ward and the app marks the ward
  **CHANGED** with a warning at the top.
- **Scan wards**: opens each ward in **Territory > Incident**, reads its number
  from "Ward #NN" and its banner, updates the wards the game changed and adds
  the ones it has never seen (with their "#NN" label from the list), then goes
  back for the next row and stops when every row is done. It follows wards
  the game reshuffled, and a ward an event took over is named after the event
  ("One Who Devours: Toka", from the event banners in `data/wards/events`, or
  "Event Ward" for one it has no picture of); once the event ends, the next
  scan finds the ward again. Once it has read the list to the end, it removes
  the wards the list no longer shows (a scan stopped halfway,
  or one that could not read a row's number, removes none);
  their pictures are kept, so a ward that comes back is added again by the
  next scan. The log ends with what it found.
- **Strike**: from another tab it taps **Territory**, then **Strike**. In the
  Strike list it opens the **Details** of the row whose yellow line reads
  "Multiplies the ATK of ... allies by" with the highest multiplier: 1.4 (for
  ghoul, human or all allies) when a row has it, else 1.3, 1.2 or 1.1. It
  reads the last digit of each line; one it has no picture of is taken as
  1.3, the only one not captured yet. On the ward's screen it taps **>**
  until all five Soul Bonus flames are lit, then checks the soul count reads
  x5; with fewer than 5 souls it stops there, before **Rematch**. The game
  now shows a soul panel there instead: a red flame and the souls left ("x7",
  and at "x0" the time until they refill). On it the bot presses **Rematch**
  and lets the game check: each run uses 5 souls, and with fewer the game
  asks "Recover Souls?", which the bot answers **Close** and stops (or buys,
  see below). Then **Commence Strike**, and it picks the **Weak** opponent.
  After the results the game is back on the same ward's screen and it goes
  again. A ward screen that is already open when the bot starts is played as
  it is, so its Win Streak goes on.
- **Buying souls** (Strike; Raid works the same after its **Commence Raid**): with fewer than 5 souls and buying on, it presses
  **Rematch** (or the game's soul check does), answers **Yes** to "Recover Souls?", checks that
  "Confirm Soul Recovery" says **1 Kaku Gem**, and presses **Yes**; then
  **Close** and on with the run. These two popups have their own rules at the
  top of `data/rules.json`, ahead of the shared Yes and Close rules, so they
  are only ever accepted when the bot itself opened the offer to buy. In
  every other case (buying off, limit reached, an offer opened by hand, or
  another mode) it answers **Close** / **No**.
- **Raid**: from another tab it taps **Territory**, then **Raid**. In the
  Raid list it scrolls a random distance (with ADB taps), then opens the
  **Details** of a target picked at random among those on screen. On the target's
  screen it selects the difficulty you chose (**C** costs 1 soul, **B** 2 and
  **A** 3) and
  presses **Commence Raid**, then **Commence Raid** again on the team screen,
  and the battle plays on Auto. When the target still has HP the game comes
  back to its screen; when the players together brought its HP to 0, it shows
  "Raid Target Defeated", which the bot closes, and goes back to the
  Territory map, where the bot opens **Raid** again. With too few souls left,
  **Commence Raid** opens the same soul offer as Strike: the bot answers
  **Close** and stops, or, with buying on, buys 5 souls for 1 Kaku Gem as
  below and commences again.

Known wards are #1, 2, 3, 4, 7, 9, 13, 14, 17, 18, 20, 22, 23 (plus #8, and
the "One Who Devours" event wards #11 and #21, which are hidden in the app).
Game updates can move wards to other numbers. The app lists the wards in
`data/wards/wards.json`; a new ward also needs its banner in
`data/wards/banners` (its number is read, see below).

### Adding or updating a ward

Wards update by themselves while the bot plays them: a queued ward that
changed makes the bot update every ward and play that ward where it is now
(see **Changed wards** above). To check every ward at once, press **Update wards** (above the ward
list, or in the warning bar) with BlueStacks open and the bot stopped: the bot
scans every ward in the Incident list (**Scan wards** above) and adds new ward
numbers too.

The bot reads a ward number, in the Incident list and in a ward's "Ward #NN"
header, by comparing each character with the ones in `data/wards/digits`, cut
from the game's version 2.0: "#" and every digit from 0 to 9, in the list's
small and big numbers and the header's. So any ward number is read; a header
it cannot read is left alone, its screen saved in `unknown/`. (Before 2.0 it
compared the list's "#NN" with `labels` and the header's digits with
`headers`; they are still used for screens drawn as before 2.0.) A ward an event took over (such as
"One Who Devours") becomes that event's ward, banner and all, until a scan
finds it is a normal ward again. To name a new event, add its banner to
`data/wards/events` as `<Event name> - <subtitle>.png` (`-` stands for `:`).

What the bot updates goes in `data/updated-wards` next to the exe
(`captured.json` and the pictures), is kept across app updates and wins over
the wards the app ships.

For developers, from the source folder: `python bot.py --mode scan` runs a
scan, and it (or a run) writes to the project's own `data/wards`, to commit.
For a ward the bot cannot add alone,
`python -m tgbot.capture_ward 26 --name "Red Quinque Ward" --reward "weapon mods"`
on the ward's screen, then `python -m tgbot.capture_ward 26` on the Incident
list (with the new row next to a known one), saves its header, banner, label
and name. Commit only its header and label (as for #5 and #16) and rebuild:
scans add the name and banner from the game, so the shipped wards never
disagree. `--force` saves a banner that looks wrong; `--screen shot.png` reads
a saved screenshot instead of the emulator.

### Teaching it a new button

1. Get the game to the screen with the button.
2. `python -m tgbot.capture my_button --folder popups`, draw a box around the
   button, press Enter. It is saved to `data/templates/popups/my_button.png`.
3. Add a rule to `data/rules.json` if the screen can show up in any mode, or
   to `data/modes/<mode>.json` if it belongs to one mode:

   ```json
   { "name": "my_button", "template": "my_button", "cooldown": 2 }
   ```

When a game update restyles a button the bot already knows, save the new look
next to the old one as `<name>@<game version>`, for example
`python -m tgbot.capture begin_battle@2 --folder battle`
(`data/templates/battle/begin_battle@2.png`). Every rule that names
`begin_battle` then matches either look (the one that fits best); no rule
changes.
A second new look of the same button takes a suffix: `close_popup@2-white`.

Rule fields: `template` (image name), `region` `[x1, y1, x2, y2]` to search
only part of the screen, `tap_at` `[x, y]` to tap somewhere other than the
match, `tap: false` to only recognise a screen, `unless` / `requires` (other
templates that must be absent / present), `cooldown` seconds, `threshold`
(0-1), `stop: true` to end the run. Coordinates are in game pixels
(1080x1920).

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) to set up, test and release.
Report security problems privately as described in [SECURITY.md](SECURITY.md).

### Running from source and building

```powershell
python -m pip install --require-hashes -r requirements.lock   # Python 3.13
python app.py                                                 # the app
python -m unittest discover -s tests -t . -v                  # offline tests
build.bat                                                     # makes TokyoGhoulBot.exe
$p = Start-Process .\TokyoGhoulBot.exe -ArgumentList '--self-test', 'self-test.json' -Wait -PassThru
$p.ExitCode; Get-Content self-test.json   # 0 and "ok": true
```

`build.bat` packs `data/` (rules, images, ward names) into the exe, so after
changing a `.py` file or anything under `data/`, rebuild. Run from source,
the app reads and writes the project's own `data/` folder.

Releases are made by CI from a release pull request: once it merges, CI builds
and self-tests the exe, and after the maintainer approves the release run it
signs the update manifest and publishes the release. See
[CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

### Files

```
app.py                opens the app:      python app.py
bot.py                command line:       python bot.py --help
build.bat             builds TokyoGhoulBot.exe
requirements.txt      Python packages (pins); requirements.lock adds hashes
tgbot/                the code
  app.py                the window; also runs the bot with --bot
  ui.py                 dark theme and the window's custom controls
  bot.py                main loop: screenshot, match rules, tap
  device.py             BlueStacks: ADB screenshots, taps, swipes
  vision.py             finding template images on the screen
  story.py              story: next episode / chapter
  wards.py              wards: queue, difficulty, Incident list
  banner.py             reads a ward's banner to notice a changed ward
  capture.py            saves a new template from the screen
  capture_ward.py       saves a ward's header, banner, label and name
  scan.py               scan mode: reads every ward, updates and adds wards
  notify.py             Windows notification when the bot stops
  updater.py            signed in-app updates
  selftest.py           offline checks of a built exe (--self-test)
  paths.py, common.py   file locations, logging
data/                 packed into the exe
  rules.json            screens every mode shares
  modes/                story.json, ward.json
  templates/            button images: battle, popups, story, territory
  wards/                wards.json (names), digits, labels, headers, banners, titles
  icon.ico              window and exe icon
packaging/            exe version info, update signing public key
tests/                offline tests
.github/              CI workflow, version and release-notes scripts, templates
.claude/              agent settings, hooks and the verify skill
```

Next to the exe, the app makes `data/` for your files (`app_settings.json`,
`progress.json`, wards the bot updated) and `unknown/` for screens it did not
recognise. Neither is part of the source.

#### What the app's activity log shows

The bot's taps are hidden unless **Show taps** is on. You see what is being
played and the runs done, for example:

```
Ward #14 Purple Kagune Ward (A): starting run 3/30
Ward #14 Purple Kagune Ward: 3/30 runs done · 3/80 in total
Playing Tokyo Ghoul:re · Normal · chapter 1 · episode #041
Run 1/5 done · Tokyo Ghoul:re · Normal · chapter 1 · episode #041
```

## License

[MIT](LICENSE). This project is not affiliated with the makers of Tokyo Ghoul: re Birth;
the button images under `data/` are captured from the game to recognise its screens.
