"""Territory wards: the ward queue, the ward screen and the Incident list.

The Incident list (Territory > Incident) has one row per ward with an active
incident, sorted by capture rate, so the order changes. Each row shows
"Ward #NN" on the left and a Details button on the right; a row's ward is
whichever label in data/wards/labels matches it best. Every label must stay
there (even for wards hidden in the app) so look-alikes such as #3 and #8
are told apart.

data/wards/wards.json holds what each ward is ("Purple Kagune Ward", ...);
the app lists only the wards in it, grouped by the colour in that name.
Wards you captured from the game (tgbot/capture_ward.py, "Update a ward" in
the app) are added to it, and their pictures win over the shipped ones.

The game can change what a ward is. Before playing a queued ward, the bot
reads its banner once (tgbot/banner.py); if the ward is no longer what its
name says, it goes back without pressing Confirm and moves on.
"""
import json
import os
import time

import cv2
import numpy as np

from . import banner, paths
from .common import Finished, log
from .vision import best_match, load_numbered, save_unknown

LIST_TOP, LIST_BOTTOM = 440, 1480  # visible part of the Incident list
BACK_BUTTON = (60, 1840)

# Ward screen: centres of the C / B / A difficulty icons. The selected one sits
# on a bright cyan plate; on the plate's strip just left of the letter it
# reads V about 170, the others about 94, cleared or not.
DIFFICULTY_X = {"C": 365, "B": 545, "A": 723}
DIFFICULTY_Y = 1160


# ---------- ward names ----------

def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def game_info():
    """{ward number: {"name": ..., "reward": ...}}: what each ward is in the
    game. The shipped wards, with the ones you captured from the game added
    or put in their place."""
    info = _read(paths.WARD_INFO)
    if not paths.same(paths.USER_WARD_CAPTURED, paths.WARD_INFO):
        for n, captured in _read(paths.USER_WARD_CAPTURED).items():
            if isinstance(captured, dict) and captured.get("name"):
                info[n] = dict(info.get(n, {}), **captured)
    return info


def load_pictures():
    """(labels, headers) {ward number: image}: yours over the shipped ones."""
    return (load_numbered(paths.WARD_LABELS, paths.USER_WARD_LABELS),
            load_numbered(paths.WARD_HEADERS, paths.USER_WARD_HEADERS))


def load_info():
    """{ward number: {"name": ..., "reward": ...}}: the wards in the game
    (game_info), with the names you gave them. Only those wards are listed, so
    an update can add or remove wards without your file getting in the way."""
    info = game_info()
    if not paths.same(paths.USER_WARD_INFO, paths.WARD_INFO):
        for n, mine in _read(paths.USER_WARD_INFO).items():
            if n in info and isinstance(mine, dict) and mine.get("name"):
                info[n] = dict(info[n], name=mine["name"])
    return info


COLOURS = ("red", "yellow", "green", "blue", "purple")
KINDS = ("kagune", "quinque")


def by_colour(numbers):
    """Ward numbers in the order the app lists them: by colour (red, yellow,
    green, blue, purple), Kagune before Quinque, then the wards without a
    colour (Growth, Gold, Common Front) by number. It reads the game names,
    so renaming a ward in the app does not move it."""
    shipped = game_info()

    def key(n):
        info = shipped.get(n)
        words = str(info.get("name", "") if isinstance(info, dict) else "").lower().split()
        colour = next((COLOURS.index(w) for w in words if w in COLOURS), len(COLOURS))
        kind = next((KINDS.index(w) for w in words if w in KINDS), len(KINDS))
        return colour, kind, n

    return sorted(numbers, key=key)


def save_info(info):
    paths.ensure_folder(paths.USER_WARD_INFO)
    with open(paths.USER_WARD_INFO, "w", encoding="utf-8") as f:
        json.dump({str(k): info[k] for k in sorted(info)}, f, indent=2, ensure_ascii=False)


# ---------- the ward screen ----------

def selected_difficulty(screen):
    """The difficulty whose plate is lit on the ward screen."""
    v = cv2.cvtColor(screen[1136:1142], cv2.COLOR_BGR2HSV)[:, :, 2]
    return max(DIFFICULTY_X, key=lambda d: v[:, DIFFICULTY_X[d] - 68:DIFFICULTY_X[d] - 50].mean())


def ward_on_screen(screen, headers):
    """Which ward's screen this is, from its "Ward #NN" header."""
    return best_match(screen[310:375, 30:260], headers)


# ---------- the Incident list ----------

def details_rows(screen, details_tpl):
    """y centres of the Details buttons inside the list."""
    area = screen[LIST_TOP:LIST_BOTTOM]
    r = cv2.matchTemplate(area, details_tpl, cv2.TM_CCOEFF_NORMED)
    ys = []
    for y, x in sorted(zip(*np.where(r > 0.85))):
        if all(abs(y - a) > 40 for a in ys):
            ys.append(y)
    th = details_tpl.shape[0]
    return [LIST_TOP + int(y) + th // 2 for y in ys]


def visible_wards(screen, details_tpl, labels):
    """{ward number: (x, y) of its Details button} for rows on screen."""
    found = {}
    for dy in details_rows(screen, details_tpl):
        if dy - 80 < LIST_TOP or dy + 15 > LIST_BOTTOM:
            continue  # label cut off at the edge of the list
        ward = best_match(screen[dy - 80:dy + 10, 70:205], labels)
        if ward is not None:
            found[ward] = (795, dy)
    return found


def scroll_to_top(dev):
    for _ in range(4):
        dev.swipe(540, 700, 540, 1400, 300)
        time.sleep(0.4)
    time.sleep(1.2)


def find_ward(dev, ward, details_tpl, labels, max_steps=12):
    """On the Incident list, scroll until `ward` shows; return its Details
    button position, or None if it is not in the list."""
    scroll_to_top(dev)
    last = None
    for _ in range(max_steps):
        rows = visible_wards(dev.screenshot(), details_tpl, labels)
        if ward in rows:
            return rows[ward]
        if last is not None and set(rows) == last:
            return None  # reached the end of the list
        last = set(rows)
        dev.swipe(540, 1200, 540, 900, 1500)  # slow drag, about one row
        time.sleep(1.2)
    return None


# ---------- the queue ----------

def parse_queue(items, default_difficulty):
    """["14:30", "2:50:B"] -> [{"ward": 14, "runs": 30, "difficulty": "A"}, ...]"""
    queue = []
    for item in items or []:
        parts = item.split(":")
        if len(parts) not in (2, 3) or not parts[0].isdigit() or not parts[1].isdigit():
            raise SystemExit(f"--wards takes ward:runs or ward:runs:difficulty, e.g. 14:30 or 14:30:A (got {item!r})")
        diff = parts[2].upper() if len(parts) == 3 else default_difficulty
        if diff not in DIFFICULTY_X:
            raise SystemExit(f"Unknown difficulty {diff!r} in {item!r}; use C, B or A.")
        queue.append({"ward": int(parts[0]), "runs": int(parts[1]), "difficulty": diff})
    return queue


class Wards:
    """Handles the "ward_screen" and "open_ward" actions of modes/ward.json.

    Each returns how to change the rule's tap: {"tap_at", "label", "name"}
    or {"tap": False}; an empty dict keeps the rule as it is (Confirm).
    With no queue it just repeats the open ward on `difficulty`.
    """

    def __init__(self, templates, queue_items, difficulty):
        self.details_tpl = templates.get("incident_details")
        self.labels, self.headers = load_pictures()
        self.queue = parse_queue(queue_items, difficulty)
        self.difficulty = difficulty
        self.index = 0
        self.base = 0  # clears counted when the current ward started
        self.select_tries = 0
        self.skipped = []  # wards left out: no active incident
        self.names = {n: v.get("name", "") for n, v in load_info().items()}
        # What each ward should be: the game names, not the ones you gave them.
        self.shipped = {n: v.get("name", "") for n, v in game_info().items() if isinstance(v, dict)}
        self.titles = banner.load_titles()
        self.checked = set()  # wards whose banner was read this session
        self.changed = []     # wards left out: the game changed them
        self.finish = None    # the run ends once the bot is back on the Incident list

    def _title(self, ward):
        name = self.names.get(ward, "")
        return f"Ward #{ward} {name}".rstrip()

    @property
    def target(self):
        return self.queue[self.index]

    def announce(self):
        if self.queue:
            log("Ward queue: " + ", ".join(
                f"{self._title(q['ward'])} x{q['runs']} ({q['difficulty']})" for q in self.queue))

    def _advance(self, cleared):
        self.index += 1
        self.base = cleared
        self.select_tries = 0
        if self.index >= len(self.queue):
            if self.changed and cleared == 0:
                log("None of the queued wards was played: the game's wards seem to have changed.")
                raise Finished("wards_changed")
            if self.skipped and cleared == 0:
                log("None of the queued wards has an active incident: nothing was played.")
                raise Finished("no_wards")
            notes = []
            if self.skipped:
                notes.append(f"{len(self.skipped)} skipped, no active incident: "
                             + ", ".join(f"#{w}" for w in self.skipped))
            if self.changed:
                notes.append(f"{len(self.changed)} skipped, changed in the game: "
                             + ", ".join(f"#{w}" for w in self.changed))
            log("Every ward in the queue is done" + (f" ({'; '.join(notes)})" if notes else "") + ".")
            raise Finished("runs")
        log(f"Next: {self._title(self.target['ward'])} x{self.target['runs']}")

    def ward_changed(self, screen, ward):
        """(changed, what the banner looks like) for `ward`'s screen."""
        return banner.check(banner.crop(screen), banner.saved_banner(ward), self.shipped.get(ward, ""),
                            self.titles)

    def _skip_changed(self, screen, cleared, seen):
        """The ward on screen is not what it should be: never press Confirm on it."""
        ward = self.target["ward"]
        log(f"Ward #{ward} is no longer the {self.shipped.get(ward, 'ward it was')} (looks like {seen}): "
            "the game may have changed its wards. Skipping it.")
        save_unknown(screen)
        log("The screen is saved in unknown/.")
        self.changed.append(ward)
        try:
            self._advance(cleared)
        except Finished as done:
            self.finish = done  # stop once back on the Incident list
        label = f"skip_changed_ward_{ward}"
        return {"tap_at": BACK_BUTTON, "label": label, "name": label}

    def ward_screen(self, screen, cleared):
        if self.finish:
            raise self.finish
        want = self.difficulty
        if self.queue:
            done = cleared - self.base
            if done >= self.target["runs"]:
                runs = self.target["runs"]
                log(f"{self._title(self.target['ward'])}: finished ({runs} run{'' if runs == 1 else 's'}).")
                self._advance(cleared)
                return {"tap_at": BACK_BUTTON, "label": "leave_ward", "name": "leave_ward"}
            on = ward_on_screen(screen, self.headers)
            if on != self.target["ward"]:
                label = f"leave_ward_{on}"
                return {"tap_at": BACK_BUTTON, "label": label, "name": label}
            if on not in self.checked:
                self.checked.add(on)
                changed, seen = self.ward_changed(screen, on)
                if changed:
                    return self._skip_changed(screen, cleared, seen)
            want = self.target["difficulty"]

        if selected_difficulty(screen) != want:
            self.select_tries += 1
            if self.select_tries <= 3:
                label = f"select_difficulty_{want}"
                # its own name, so the rule's cooldown does not hold back Confirm
                return {"tap_at": (DIFFICULTY_X[want], DIFFICULTY_Y), "label": label, "name": label}
            log(f"Difficulty {want} will not select here (locked?); playing {selected_difficulty(screen)} instead.")
        else:
            self.select_tries = 0
        if self.queue:
            t = self.target
            log(f"{self._title(t['ward'])} ({selected_difficulty(screen)}): "
                f"starting run {cleared - self.base + 1}/{t['runs']}")
        return {}

    def cleared(self, count, runs):
        """Log line after a quest is cleared."""
        if self.queue:
            t = self.target
            total = sum(q["runs"] for q in self.queue)
            log(f"{self._title(t['ward'])}: {count - self.base}/{t['runs']} runs done "
                f"· {count}/{total} in total")
        else:
            log(f"Run {count}/{runs} done" if runs else f"Run {count} done")

    def open_ward(self, dev, cleared):
        if self.finish:
            raise self.finish
        if not self.queue:
            return {"tap": False}
        ward = self.target["ward"]
        pos = find_ward(dev, ward, self.details_tpl, self.labels)
        if pos:
            return {"tap_at": pos, "label": f"open_ward_{ward}"}
        log(f"Ward #{ward} is not in the Incident list (no active incident?). Skipping it.")
        self.skipped.append(ward)
        self._advance(cleared)
        return {"tap": False}

    def describe(self, screen, action):
        if action == "ward_screen":
            return (f"ward #{ward_on_screen(screen, self.headers)}, "
                    f"selected difficulty: {selected_difficulty(screen)}, "
                    f"wanted: {self.target['difficulty'] if self.queue else self.difficulty}")
        return f"wards visible in the list: {visible_wards(screen, self.details_tpl, self.labels)}"
