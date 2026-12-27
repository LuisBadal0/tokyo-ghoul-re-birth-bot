# Changelog

What changes for people using this project, newest first. Each release on
GitHub uses its section from this file as its release notes.

Add a bullet under **Unreleased** in every pull request that changes what users
get, under **Added**, **Changed**, **Fixed** or **Removed**. Releases are
batched: a release pull request bumps the version, renames **Unreleased** to
that version and date, and starts a new, empty **Unreleased** section above it.

## [Unreleased]

## [1.11.11] - 2026-12-27

### Fixed

- "Update wards" and the ward queue find the last wards whose small number in
  the Incident list went unread, such as #20. Press **Update wards** once more
  to correct them.

## [1.11.10] - 2026-12-27

### Fixed

- "Update wards" and the ward queue find every ward again. The game moved the
  small ward number in the Incident list against the row's border, so the bot
  passed over those wards, and the update removed them from the app. Press
  **Update wards** once to get them back.
- Snow falling over a ward's number no longer makes "Update wards" leave the
  ward out or the ward queue stop: the bot waits until the number shows.
- "Update wards" removes no ward when it could not read a row of the list.

## [1.11.9] - 2026-12-27

### Fixed

- Raid and Strike buy souls again when **Buy 5 for 1 Kaku Gem** is on. The game
  now writes the price a little smaller, and the bot took it for another price
  and stopped. It also waits for the offer to finish fading in before it reads
  the price. Any price but 1 Kaku Gem still gets No.

## [1.11.8] - 2026-12-27

### Fixed

- Strike finds the wards with an ATK bonus again. The game redrew the Strike
  list with lighter rows, and the bot stopped with "No ward in Strike has an
  ATK bonus". It also reads x1.2 in the new font now.
- The ward queue and "Update wards" read every ward number in the game's new
  font. A ward with a 6 in its number could go unread in the list, and one with
  a 5 on the ward's own screen.

## [1.11.7] - 2026-12-12

### Fixed

- The bot turns Auto back on in every arena. It knew the new button by a
  corner that has a little of the arena's floor in it, so in another arena a
  battle that started with Auto off could stay off.
- Strike reads an x1.4 ATK bonus in the game's new font, so it is chosen over
  any other bonus. Only x1.2 and x1.3 still count the same there.
- The ward queue and "Update wards" play again with the game's new font. The
  bot recognises the Incident list, each ward's number, the ward's screen and
  the team screen again; it went between the map and the list without end.
- Auto-repeat counts every run again. The bot reads the game's new yellow
  "3/10 ON" counter and the AutoRepeat Summary, so it no longer plays more runs
  than the queue asks for.
- Story plays again with the game's new font. The bot waited on the chapter
  map without opening an episode.

## [1.11.6] - 2026-12-11

### Fixed

- Raid plays again with the game's new font. The bot recognises the Raid
  list's title and its targets' Details buttons, the target's "Select
  Difficulty" and the team screen's "Commence Raid", so it opens a target
  instead of tapping Raid over and over on the Territory map.
- A raid target's defeat report ("Raid Target Defeated") has its own rule, so
  its grey Close is pressed: the bot no longer taps the dimmed results under
  it until it stops.

## [1.11.5] - 2026-12-11

### Fixed

- Strike plays again with the game's new font. The bot again finds the Strike
  list and the ward with the highest ATK bonus, Commence Strike, the Weak
  opponent and its Yes, the battle (and turns Auto back on when it is off),
  the results (Next, RC Cradle rewards, Back) and the soul offer. A bonus the
  bot has no picture of yet in the new font (x1.2 to x1.4) counts as higher
  than x1.1.
- The bot never answers an offer that spends a Kaku Gem with the general Yes:
  only the soul offer's own step, with your buy-souls setting, refill limit
  and price check, may say Yes to it.

## [1.11.4] - 2026-12-11

### Fixed

- Strike and the ward queue start again from the Territory map. The game now
  draws the Strike and Incident buttons' labels a little larger, so the bot
  sat on the map without tapping either.

## [1.11.3] - 2026-12-10

### Fixed

- The bot plays the game's version 2.0 again: Story, Strike, Raid, and
  repeating the Territory ward whose screen is open. Version 2.0 restyled the
  game's buttons (the red ones are pink now, the dark ones white) and its tab
  icons, so the bot no longer found Begin Battle, Auto, Next or the tabs and
  stood still.
- With too few souls, Strike and Raid now stop (or buy souls, when that is
  on) when the game goes straight to "Confirm Soul Recovery", as version 2.0
  does. Before, the bot pressed Rematch and No over and over.
- On version 2.0, Strike no longer takes the ward's screen for one covered by
  a popup. Before, it waited a minute and then stopped as stuck.
- On version 2.0, Strike opens the ward with the highest ATK bonus again when
  it is the first in the list. Before, the list's new place hid that row's
  bonus, and a lower bonus was played.
- The ward queue and **Update wards** work on version 2.0: the bot reads each
  ward's number in the new Incident list, small or big, and on the ward's
  screen. Before, it found no ward in the list, so the queue skipped every
  ward and **Update wards** removed them all from the app; and it could take
  a ward's screen for another's (#6 read as #5, #10 as #16).
- **Update wards** and the ward queue wait while a ward's banner is still
  loading. Before, a scan could save a ward as "Event Ward" from the game's
  loading spinner, and a run could take the ward for one the game changed.
  A banner that never loads leaves the ward as it is in a scan; a run plays
  it as queued and checks it on its next visit.
- **Update wards** no longer removes the last wards of the Incident list
  when the game lets a couple of scrolls go by, and the ward queue no longer
  skips them as "not in the list": on version 2.0 the bot knows the list's
  end from its scrollbar. Before, a scan could remove a ward that was still
  there (#15, at the bottom).

## [1.11.2] - 2026-12-10

### Fixed

- When the game swaps two wards that are both in your queue, the queue panel,
  the saved progress and Continue now follow both of them. Before, the runs of
  one ward were counted for the other, and Start no longer offered to continue.
- A scroll of the Incident list that BlueStacks drops for a moment no longer
  counts as the end of the list. Before, **Update wards** could take every
  ward further down as gone and remove it from the app, and a queued ward
  further down could be skipped as "not in the Incident list".
- When a queued ward's screen keeps reading as another ward (for example after
  a game update changes how "Ward #NN" looks), the bot now stops after three
  tries and saves the screen in `unknown/`. Before, it went between the
  Incident list and that ward's screen until you stopped it, and a shutdown
  you had set never came.
- With BlueStacks' Android Debug Bridge setting off, the ward queue and
  **Update wards** now stop at Start and say which setting to turn on. Before,
  they crashed on the first Incident list, because mouse clicks cannot scroll
  it, and a shutdown you had set turned the PC off.
- A save cut short by a full disk or a power cut no longer loses the ward
  queue's saved progress, the app's settings or the wards the bot updated.
  Before, such a save left the file half-written, and a half-written list of
  updated wards made every later ward update fail.
- The Windows notification shows when the bot stops even if its text holds a
  curly quote, for example from a BlueStacks name such as "Ana’s game".
  Before, such text broke the notification, and PowerShell read the rest of the
  text as commands.
- Closing the window while the bot runs and answering **No** to "Stop it and
  close?" no longer cancels an update that is downloading.
- An update download that fails because of the connection now says to check
  your internet connection. Before, it said to check free disk space, or, when
  the download stopped early, that the update did not match its signature.
- When a ward in the queue is skipped (no active incident, or the game no
  longer has it), the bot no longer takes a break or stops for the time limit
  right after the queue's last quest, and the log's "in total" counts only the
  quests the queue plays.

## [1.11.1] - 2026-12-08

### Changed

- Strike fights the **Weak** opponent instead of the Strong one.

### Fixed

- With two BlueStacks open, the bot no longer connects to the one opened
  first and stops with "BlueStacks must be set to 1080x1920". It asks each
  BlueStacks which app is on screen and uses the one Tokyo Ghoul is open in,
  even when that one got a different ADB port. With mouse clicks, it clicks
  that BlueStacks' window too.

## [1.11.0] - 2026-12-06

### Changed

- When a queued ward has changed in the game, the bot no longer plays whatever
  that ward number is now. It updates every ward, as **Update wards** does,
  and then plays the ward you queued by its name under its new number: a
  queued Ward #10 Blue Quinque Ward that the game moved to #12 is played as
  #12. The queue and its saved progress follow it. A queued ward that is no
  longer in the game is skipped and marked **CHANGED**.

## [1.10.2] - 2026-12-04

### Changed

- The app uses much less memory and plays the same way. Measured on a 16-core
  PC:
  - The memory Windows sets aside for the window and for the bot is **94%
    lower**: about 30 MB each instead of about 510 MB. The maths library the
    app loads no longer reserves room for one thread per CPU core, which it
    never used.
  - While the bot reads a screen, its RAM peaks **46% lower**: about 470 MB
    instead of 870 MB. It now looks for four buttons at a time instead of
    eight, which takes about a tenth of a second longer per screen.

## [1.10.1] - 2026-12-04

### Fixed

- The exe no longer unpacks its files into the Windows Temp folder, but into
  `%LOCALAPPDATA%\TokyoGhoulBot`, so clearing Temp while the bot runs no longer
  makes its notifications show as Windows PowerShell. An update's self-check
  also keeps its report there instead of in Temp.

## [1.10.0] - 2026-12-04

### Added

- **Raid** mode: the bot opens a raid target picked at random in Territory >
  Raid and plays it on the difficulty you pick, C, B or A (1, 2 or 3 souls a
  run), again and again, until the souls run out or it has played the quests
  you set. Turn on **Buy 5 souls for 1 Kaku Gem** to restore the souls when
  they run out and carry on, at most as many times as you set (only at that
  price).

### Changed

- The **Strike** and **Raid** tabs are shorter and tidier: one line on what
  the mode does, its steps as small chips, and each setting in its own tile.
  The "at most ... times" limit dims while buying souls is off.

## [1.9.4] - 2026-12-03

### Fixed

- With **Auto-repeat x10**, the runs done go up one at a time during a
  block. The bot reads the game's "7/10 ON" counter in each battle, and the
  Activity shows "Auto-repeat run 7/10 · block 2/4". Before, most runs in a
  block went uncounted until the AutoRepeat Summary, where the count jumped
  by up to 10.

## [1.9.3] - 2026-12-03

### Changed

- **Strike** knows every ATK bonus from x1.1 to x1.4 in the Strike list and
  opens the ward with the highest. Before, it only knew x1.4 and x1.2, and
  with only an x1.1 or x1.3 ward it stopped with "No ward in Strike has an
  ATK bonus".

## [1.9.2] - 2026-12-03

### Changed

- **Strike** plays on the ward it is on when you press Start, keeping its
  Win Streak, instead of going back to the Strike list first.

### Fixed

- **Strike** works with the game's new soul panel, which shows a red flame
  and your souls ("x7") instead of the Soul Bonus flames. The bot did not
  know that screen and sat on it until it gave up. Now it presses
  **Rematch**; when fewer than 5 souls are left and the game offers to
  recover them, it closes the offer and stops, or with **Buy 5 souls for 1
  Kaku Gem** on, buys them and carries on.

## [1.9.1] - 2026-12-03

### Changed

- **Auto-repeat** is a card under the Queue, and with it on each ward in the
  Queue shows how it will be played (`4 × 10`, `2 × 10 + 5`) and the Queue
  how many blocks of 10 there are.
- **Shut down the PC when it stops** is now the **Shutdown** chip next to
  **Human-like**: it opens a small **When the bot stops** window, and turns
  amber with the delay ("Shutdown in 60 s") while it is on.

### Fixed

- With **Auto-repeat x10**, **Human-like** breaks and the time limit work
  again: each block of 10 counts as one toward a break, and the break or the
  stop comes on the AutoRepeat Summary, before Next. Before, a queue played
  in blocks never took a break and never stopped at the time limit.
- **Auto-repeat x10** goes on after a block's AutoRepeat Summary. The bot
  tapped the middle of the screen, which missed Next on the summary's first
  page (it sits on the right), and after 25 taps it stopped as stuck. It now
  taps Next where it is on both pages.

## [1.9.0] - 2026-12-03

### Added

- **Auto-repeat x10** (under the Queue): the bot turns on the game's new
  AutoRepeat button and lets the game play 10 runs at a time. A ward with 40
  runs plays 4 blocks; one with 25 plays 2 blocks, then 5 runs one by one.
- **Human-like behaviour** (the **Human-like** button next to the shutdown
  switch, on unless you turn it off): the bot plays at a person's pace. Set
  how often a tap waits longer and for how long, how often it takes a break
  (every 12 to 25 quests) and for how long (3 to 10 minutes), how far taps
  land from a button's centre, and how many hours it plays before it stops.
  Breaks and the time limit only come after a cleared quest, never in a
  battle; the line under the title shows when a break ends.

## [1.8.1] - 2026-12-03

### Fixed

- The bot finds a ward in **Territory > Incident** whether its "#NN" shows
  white on grey or yellow on red. Before, a ward could go missing from the
  list ("not in the Incident list"), as ward #17 did after **Update wards**
  saved it in red.

## [1.8.0] - 2026-12-02

### Changed

- **Strike** opens the ward with the highest ATK bonus the list shows: x1.4
  when a ward has it, otherwise x1.2 (for ghoul, human or all allies). Before,
  it only played an x1.4 ward and stopped when there was none.

## [1.7.1] - 2026-12-02

### Changed

- The bot reads the screen about twice as fast and looks again soon after
  each screen, so it taps a button shortly after it shows instead of after a
  wait of up to 3 seconds.

### Fixed

- In battle the bot no longer turns Auto off. It mistook the red AUTO button
  (Auto already on) for the grey one whenever its text blinked on, and tapped
  it several times a battle, so the battle ran without Auto until it was
  turned back on. Battles now stay on Auto and finish sooner.

## [1.7.0] - 2026-12-02

### Added

- The bot keeps up with the game's wards. When a ward it plays has become
  another kind (say Red Kagune to Blue Quinque), it reads the new banner,
  updates the ward's name and picture, and plays it instead of skipping it.
- **Update wards** (above the ward list): the bot opens every ward in
  Territory → Incident, updates the ones the game changed (also when the game
  reshuffles all its wards) and adds new ward numbers, then says in the log
  what it found. A ward an event took over gets the event's banner and name,
  such as "One Who Devours: Toka", and goes back to normal at the next scan
  after the event.
- **Update wards** also removes the wards the game no longer has: after
  reading the whole Incident list, the wards it no longer shows leave the
  ward list. A ward that comes back is added again by the next scan.
- What is updated is saved next to the app and kept across updates.

### Changed

- The ward list shows Gold Ward, Common Front and Growth Ward, in that order,
  right after the colour wards, and event wards and other new kinds after
  them.

### Fixed

- Ward #5 is recognised: **Update wards** adds it (it is the last row of the
  Incident list), and a run queued for #8 no longer opens #5 by mistake.
- Every ward number can be read, #16 included: **Update wards** adds any new
  ward, whatever its digits.

### Removed

- Ward names can no longer be edited on the cards: each card shows the ward's
  name in the game, which the bot keeps up to date. Names you gave wards
  before are no longer shown.

## [1.6.0] - 2026-12-01

### Added

- **Strike** mode: the bot opens Territory → Strike, picks the ward that
  multiplies the ATK of ghoul allies by 1.4, sets the Soul Bonus to x5 and
  fights the Strong opponent, again and again, closing the Rc Cradle reward
  pop-ups on the way. It stops when fewer than 5 souls are left. Choose
  **Strike** at the top of the app, and how many quests to play (0 = until the
  souls run out).
- Strike can buy souls when they run out: turn on **Buy 5 souls for 1 Kaku
  Gem** and set **at most N times** (0 = no limit). It only buys at that
  price; if the game asks for more, it says no and stops. With the switch off,
  any soul offer is closed and nothing is bought, in every mode.

## [1.5.0] - 2026-11-30

### Changed

- The header is simpler. The line under the title now shows the bot's status:
  a coloured dot, then what it is playing and how many runs are done (for
  example "Running · Ward #3 Kanei · 4/12"), or how the last run ended. A thin
  bar under the header shows the progress. The separate status box and the
  progress panel above the buttons are gone, so the ward list has more room.
- The update button is a small download icon. It turns green with a dot
  when a new version is out, and into **Restart** once the update
  is ready.

### Added

- Click the **Activity** header to fold the log to one line with its latest
  entry, and click it again to open it. The app remembers your choice.

## [1.4.0] - 2026-11-30

### Added

- When the game changes a ward (a different colour or kind behind the same
  number), the bot notices it from the banner, skips that ward without
  starting it, and saves the screen in `unknown/`. The app marks the ward
  **CHANGED** and shows a warning. If none of the queued wards could be
  played, the bot stops and sends a notification.
- If BlueStacks is not set to 1080x1920 (portrait), the bot stops at Start and
  says so, with the size it found. Before, it ran and found nothing.
- In battle, the bot turns **Auto** on when it is off. Before, a battle with
  Auto off never moved on.

### Fixed

- Notifications now show the bot's name and icon instead of
  "Windows PowerShell".

## [1.3.2] - 2026-11-30

### Fixed

- Turning **Shut down the PC when it stops** on or off while the bot is
  running now takes effect, and so does a new delay: the choice used to be
  fixed at Start, so the PC stayed on when the option was turned on after
  pressing Start.

## [1.3.1] - 2026-11-30

### Fixed

- After an update, **Restart to update** opens the new version instead of
  failing with "Failed to load Python DLL ... python313.dll". The update
  itself was always installed. The version you update from does the restart,
  so the update to this version can still show the error once: then open the
  bot again and it starts on the new version.

## [1.3.0] - 2026-11-30

### Added

- **What's new**: the first time a new version starts, a window lists what
  changed in it, read from the release notes the exe carries. **Got it**
  closes it until the next version, and **Release page** opens the version on
  GitHub.

## [1.2.0] - 2026-11-30

### Changed

- The ward list is grouped by colour (red, yellow, green, blue, purple, with
  Kagune before Quinque), then Common Front, Growth and Gold, instead of by
  ward number, so wards that drop the same colour sit together. Renaming a
  ward does not move it.

### Fixed

- The territory wards match the game again after its update, which moved
  most wards to new numbers. Ward #18 (Common Front) is recognised, where the
  bot used to mistake it for #13, and every ward has its new name and banner.
  Now: Red #20 / #22, Yellow #14 / #23, Green #7 / #9, Blue #17 / #3, Purple
  #4 / #13 (Kagune / Quinque), Growth #1, Gold #2, Common Front #18. If you
  saved a ward queue or renamed wards, check them: a ward number may now be a
  different ward. The "One Who Devours" event wards (#11, #21) are not listed.

## [1.1.0] - 2026-11-29

### Added

- A **Check for updates** button at the top: look for a new version any
  time, instead of waiting for the automatic check. It shows **Up to date** or
  why it could not check, and turns into **Update to vX.Y.Z** when there is
  one.

### Changed

- Updates are checked once more right before they replace the exe: if the
  downloaded file changed after it was checked, the update is not installed
  and the bot stays on its current version.
- The bot is built with newer versions of OpenCV (5.1), numpy (2.5) and
  cryptography (50). Button recognition is unchanged. cryptography 50 also
  fixes a security issue in a part of it the bot does not use.

### Fixed

- If an update cannot even be started, the app says so and offers to retry,
  instead of the Restart button doing nothing.
- In the rare case an update leaves no exe in place, a note next to it says
  how to get the bot back.

## [1.0.0] - 2026-11-29

First public release.

- Plays the main story in the book and on the difficulty you choose, from the
  first stage that is not cleared to the end of the book.
- Plays a queue of Territory wards, each with its own number of runs and
  difficulty, moving between wards through Territory → Incident.
- Download one file: `TokyoGhoulBot.exe` carries its rules and images and
  works on its own. Your settings, progress and ward names are kept in a
  `data` folder next to it.
- Updates itself: when a new version is out, an **Update** button appears.
  Each update is signed, checked and tested before it replaces the exe, and
  the old version comes back if anything goes wrong.
- **Pause** / **Resume** keeps your place in the queue, and runs done are
  saved, so **Start** can continue after a Stop, a crash or closing the app.
- A **Queue** panel shows the wards in order, the one being played with its
  runs left, and the total.
- **All runs** and **All difficulty** set every ward at once.
- A silent Windows notification when the bot stops by itself or because of an
  error, and an option to shut the PC down then. While the shutdown counts
  down, **Keep PC on** cancels it.
- Stops instead of looping when a screen is unknown for 10 minutes or the same
  button is tapped 25 times without the game moving on, and saves that screen
  in `unknown/`.
