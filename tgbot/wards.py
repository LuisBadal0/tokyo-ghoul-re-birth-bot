"""Territory wards: the ward queue, the ward screen and the Incident list.

The Incident list (Territory > Incident) has one row per ward with an active
incident, sorted by capture rate, so the order changes. Each row shows its
ward's number on the left and a Details button on the right. Since the
game's version 2.0 the bot reads that number, and the "Ward #NN" on a ward's
screen, glyph by glyph (tgbot/glyphs.py). Before 2.0 a row's ward was
whichever label in data/wards/labels (or one the bot saved) matched it best,
by its text, whether the row showed it white on grey or yellow on red; the
labels are still used for a row drawn as before 2.0 (its Details button has
the old look), and the headers when a ward screen's number cannot be read. Every
label must stay there (even for wards hidden in the app) so look-alikes such
as #3 and #8 are told apart.

data/wards/wards.json holds what each ward is ("Purple Kagune Ward", ...);
the app lists only the wards in it: colour wards by the colour in that name,
then Gold Ward, Common Front and Growth Ward, then any other (by_colour).
Wards the bot updated from the game (a scan, tgbot/scan.py, or a run, below)
are added to it, and their pictures win over the shipped ones.

The game can change what a ward is. Before playing a queued ward, the bot
reads its banner once (tgbot/banner.py); if the ward is no longer what its
name says, it goes back without pressing Confirm and updates every ward, as
the app's "Update wards" does (tgbot/scan.py). Then it plays each queued ward
by its name, wherever that ward is now: a queued "Ward #10 Blue Quinque Ward"
the game moved to #12 is played as #12. A queued ward no ward is any more is
skipped. The update runs once a session. After it, a queued ward that still
shows another ward's banner, or an event's, is skipped; one with a banner new
to the bot that reads the same on two screenshots is saved under its new name
and played.
"""
import json
import time

import cv2
import numpy as np

from . import banner, glyphs, paths
from .common import Finished, log
from .vision import best_match, find, find_any, load_numbered, looks, save_unknown

LIST_TOP, LIST_BOTTOM = 440, 1480  # where the Incident list's Details buttons are looked for
VIEW_TOP = 355  # the list's top edge in 2.0: a row scrolled above it is hidden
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
    game. The shipped wards, with the ones the bot updated from the game added
    or put in their place, and the ones a scan found gone left out."""
    info = _read(paths.WARD_INFO)
    if not paths.same(paths.USER_WARDS, paths.WARDS):  # from source, wards.json itself is updated
        for n, captured in _read(paths.USER_WARD_CAPTURED).items():
            if isinstance(captured, dict) and captured.get("gone"):
                info.pop(n, None)  # a scan found it is no longer in the game
            elif isinstance(captured, dict) and captured.get("name"):
                info[n] = dict(info.get(n, {}), **captured)
    return info


def load_pictures():
    """(labels, headers). labels: {ward number: [images]}, the shipped "#NN"
    and yours, both kept: a scan can save a row that looked different for a
    while (highlighted), and the row is still that ward when it looks as usual
    again. headers: {ward number: image}, yours over the shipped ones."""
    labels = {}
    folders = [paths.WARD_LABELS]
    if not paths.same(paths.USER_WARD_LABELS, paths.WARD_LABELS):
        folders.append(paths.USER_WARD_LABELS)
    for folder in folders:
        for n, image in load_numbered(folder).items():
            if image is not None:
                labels.setdefault(n, []).append(image)
    return labels, load_numbered(paths.WARD_HEADERS, paths.USER_WARD_HEADERS)


def load_info():
    """{ward number: {"name": ..., "reward": ...}}: the wards the app lists,
    named as they are in the game (game_info)."""
    return game_info()


COLOURS = ("red", "yellow", "green", "blue", "purple")
KINDS = ("kagune", "quinque")


SPECIAL = ("Gold Ward", "Common Front", "Growth Ward")  # listed after the colour wards, in this order


def by_colour(numbers):
    """Ward numbers in the order the app lists them: the colour wards (red,
    yellow, green, blue, purple; Kagune before Quinque), then Gold Ward,
    Common Front and Growth Ward, then every other ward (events, new kinds)
    by number."""
    shipped = game_info()

    def key(n):
        info = shipped.get(n)
        name = str(info.get("name", "") if isinstance(info, dict) else "")
        words = name.lower().split()
        colour = next((COLOURS.index(w) for w in words if w in COLOURS), None)
        kind = next((KINDS.index(w) for w in words if w in KINDS), None)
        if colour is not None and kind is not None:
            return 0, colour, kind, n
        if name in SPECIAL:
            return 1, SPECIAL.index(name), 0, n
        return 2, 0, 0, n

    return sorted(numbers, key=key)



# ---------- the ward screen ----------

def selected_difficulty(screen):
    """The difficulty whose plate is lit on the ward screen."""
    v = cv2.cvtColor(screen[1136:1142], cv2.COLOR_BGR2HSV)[:, :, 2]
    return max(DIFFICULTY_X, key=lambda d: v[:, DIFFICULTY_X[d] - 68:DIFFICULTY_X[d] - 50].mean())


_digits = None
_counter_digits = None


def digits():
    """The saved glyphs of "#" and 0-9 (tgbot/glyphs.py), loaded once."""
    global _digits
    if _digits is None:
        _digits = glyphs.load_library(paths.WARD_DIGITS)
    return _digits


def counter_digits():
    """The saved glyphs of the Auto-repeat counter ("/" and 0-9), loaded once."""
    global _counter_digits
    if _counter_digits is None:
        _counter_digits = glyphs.load_library(paths.COUNTER_DIGITS)
    return _counter_digits


HEADER_TEXT = (30, 305, 330, 380)  # where "Ward #NN" is read on a ward's screen in 2.0 (x1, y1, x2, y2)


def header_number(screen):
    """The number in a ward screen's "Ward #NN", as the game's 2.0 draws it, or None."""
    x1, y1, x2, y2 = HEADER_TEXT
    return glyphs.read_number(screen[y1:y2, x1:x2], digits(), clear=True)


def ward_on_screen(screen, headers):
    """Which ward's screen this is, from its "Ward #NN" header: read, or
    else the saved header that matches it best (before 2.0)."""
    number = header_number(screen)
    return number if number is not None else best_match(screen[310:375, 30:260], headers)


HEADER_BOX = (45, 320, 240, 365)  # where a saved "Ward #NN" header is cut from (x1, y1, x2, y2)


def header_of(screen):
    x1, y1, x2, y2 = HEADER_BOX
    return screen[y1:y2, x1:x2].copy()


# Reading the number in "Ward #NN": the digits sit in fixed cells after "#",
# in the same place whatever the number. Each cell is compared with the
# digits of the saved headers: a digit seen before matches exactly (1.0),
# any other scores under 0.8.
#
# The saved headers show every digit, 0 to 9 (#16 brought the 6, #5 the 5),
# so any ward number can be read. A digit may sit a pixel off in its cell, so
# it is compared sliding up to 2 pixels: the right digit still scores 1.0, two
# different ones 0.82 at most.
DIGIT_X, DIGIT_W, DIGIT_H = 120, 21, 36  # first cell inside the header; cell size
SAME_DIGIT = 0.93


def _cells(header):
    """The digit cells of a header, text white on black, until an empty one."""
    cells = []
    for i in range(3):
        x = DIGIT_X + DIGIT_W * i
        cell = header[:DIGIT_H, x:x + DIGIT_W]
        if cell.shape[1] < DIGIT_W:
            break
        text = ((cell.min(axis=2) > 195) * 255).astype(np.uint8)
        if np.count_nonzero(text) < 15:
            break
        cells.append(cv2.GaussianBlur(text, (3, 3), 0))
    return cells


def digit_library(headers):
    """{digit: [cell images]} from saved headers {ward number: image}."""
    library = {}
    for n, image in headers.items():
        cells = _cells(image)
        if len(cells) == len(str(n)):
            for digit, cell in zip(str(n), cells):
                library.setdefault(digit, []).append(cell)
    return library


def _glyph(cell, pad=2):
    """The digit's own outline in its cell, with `pad` pixels around it: compared
    against a cell it may slide that much, so a digit drawn a pixel off still fits."""
    ys, xs = np.nonzero(cell > 32)
    if not ys.size:
        return cell
    return cell[max(0, ys.min() - pad):ys.max() + 1 + pad, max(0, xs.min() - pad):xs.max() + 1 + pad]


def read_number(header, headers):
    """The ward number in a "Ward #NN" header, or None when a cell is not
    clearly one of the saved digits."""
    library = {d: [_glyph(c) for c in pictures] for d, pictures in digit_library(headers).items()}
    cells = _cells(header)
    if not cells or not library:
        return None
    digits = ""
    for cell in cells:
        scores = {d: max(float(cv2.matchTemplate(cell, c, cv2.TM_CCOEFF_NORMED).max()) for c in pictures)
                  for d, pictures in library.items()}
        best = max(scores, key=scores.get)
        if scores[best] < SAME_DIGIT:
            return None
        digits += best
    return int(digits) if digits[0] != "0" else None


def read_header(screen, headers):
    """The number in a ward screen's "Ward #NN": read as 2.0 draws it, or
    else from the saved headers' digits (before 2.0); None when neither reads it."""
    number = header_number(screen)
    return number if number is not None else read_number(header_of(screen), headers)


# ---------- the Incident list ----------

def _details(screen, details_tpl):
    """[(y centre, index of the look)] of the Details buttons inside the
    list, top to bottom. `details_tpl` is the button's picture, or a list of
    its looks, newest first (looks()); each button is the look it matches best."""
    area = screen[LIST_TOP:LIST_BOTTOM]
    found = []  # [(y centre, score, look)]
    for i, tpl in enumerate(details_tpl if isinstance(details_tpl, list) else [details_tpl]):
        r = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)
        for y, x in sorted(zip(*np.where(r > 0.85))):
            centre, score = LIST_TOP + int(y) + tpl.shape[0] // 2, float(r[y, x])
            near = [f for f in found if abs(f[0] - centre) <= 40]
            if not near:
                found.append((centre, score, i))
            elif score > near[0][1] and near[0][2] != i:  # another look fits this button better
                found[found.index(near[0])] = (near[0][0], score, i)
    return [(y, i) for y, _, i in sorted(found)]


def details_rows(screen, details_tpl):
    """y centres of the Details buttons inside the list."""
    return [y for y, _ in _details(screen, details_tpl)]


LABEL_W, LABEL_H = 115, 50  # a saved "#NN" label
# A row is a ward only when its own label matches: on the game's list that
# scores 0.995 or more, while a ward with no saved label scores up to 0.93
# against a look-alike ("#5" against "#8": 0.90, "#8" against "#3": 0.93).
SAME_LABEL = 0.97


def _label_text(image):
    """A "#NN" label as its text alone. The game draws it white on grey, or
    yellow on red with a cyan dot for a while: the darker of red and green
    keeps white and yellow text bright and turns grey, red and cyan dark, so
    both looks of a label compare as the same (0.976 for #17), while different
    wards still score as before (0.94 at most)."""
    return np.ascontiguousarray(image[:, :, 1:].min(axis=2))


def match_label(area, labels):
    """(ward, (x, y) of its label inside `area`) for the saved label that
    matches best, or (None, None) when none is the row's own. `labels` maps a
    ward to one image or a list of them (every look saved for it)."""
    found, best, where = None, SAME_LABEL, None
    area = _label_text(area)
    for n, pictures in labels.items():
        for image in (pictures if isinstance(pictures, list) else [pictures]):
            _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(area, _label_text(image), cv2.TM_CCOEFF_NORMED))
            if score > best:
                found, best, where = n, score, at
    return found, where


# Where a 2.0 row's number is read, around its Details button at y `dy`:
# the small "#NN" in the picture's corner sits about 130 above it, the big
# one ("Ward" over "#NN") level with it.
NUMBER_ABOVE, NUMBER_BELOW, NUMBER_X = 150, 10, (40, 215)


def row_number(screen, dy):
    """The ward number a 2.0 row shows, or None (not read, or hidden above
    the list's edge: a glyph cut by the edge is left out). The small "#NN"
    can touch the row's top border, which is taken out first."""
    x1, x2 = NUMBER_X
    area = screen[max(VIEW_TOP, dy - NUMBER_ABOVE):dy + NUMBER_BELOW, x1:x2]
    return glyphs.read_number(area, digits(), glyphs.without_borders(glyphs.text_mask(area)))


def number_shown(dy):
    """Whether a 2.0 row with its Details button at `dy` is far enough down
    the list for its number to show, small or big."""
    return dy - NUMBER_ABOVE >= VIEW_TOP


def list_rows(screen, details_tpl, labels):
    """The whole rows of the Incident list on screen, top to bottom:
    [(y of its Details button, ward or None, (x, y) of the matching label
    inside the area read, or None)]. A row whose Details button has the
    game's 2.0 look (any look of `details_tpl` but the last, the picture from
    before 2.0) is read by its number; any other row is the ward whose saved
    label matches it, or None."""
    looks_given = len(details_tpl) if isinstance(details_tpl, list) else 1
    rows = []
    for dy, look in _details(screen, details_tpl):
        if look < looks_given - 1:
            rows.append((dy, row_number(screen, dy), None))
            continue
        if dy - 80 < LIST_TOP or dy + 15 > LIST_BOTTOM:
            continue  # label cut off at the edge of the list
        ward, where = match_label(screen[dy - 80:dy + 10, 70:205], labels)
        rows.append((dy, ward, where))
    return rows


def cut_label(screen, dy, where):
    """The "#NN" label of the row at `dy`, cut where a known label sits
    inside the area read (`where`, from list_rows)."""
    x, y = 70 + where[0], dy - 80 + where[1]
    return screen[y:y + LABEL_H, x:x + LABEL_W].copy()


def visible_wards(screen, details_tpl, labels):
    """{ward number: (x, y) of its Details button} for rows on screen."""
    return {ward: (795, dy) for dy, ward, _ in list_rows(screen, details_tpl, labels) if ward is not None}


def scroll_to_top(dev):
    for _ in range(4):
        dev.swipe(540, 700, 540, 1400, 300)
        time.sleep(0.4)
    time.sleep(1.2)


# The list is at its end when this many scrolls in a row leave the same rows
# on screen. One is not enough: a swipe adb drops for a moment (the emulator
# busy) also leaves them, and then wards further down would be taken as gone.
# The game's 2.0 list says it itself, with its scrollbar (list_at_end): then
# unchanged rows below a thumb not at the bottom are drags the game let go by.
LIST_END_AFTER = 2

# The 2.0 list's scrollbar, right of the rows: a cyan thumb on a grey track
# that runs from y 407 to 1437. The thumb's bottom is at 1434 at the list's
# end, and at most 1368 anywhere else.
SCROLLBAR_X = (1012, 1020)
SCROLLBAR_TRACK = (350, 1500)
THUMB_AT_END = 20  # the thumb's bottom is this close to the track's: the end


def list_at_end(screen):
    """True at the end of the Incident list, False when more rows are below,
    None when the screen shows no scrollbar (before 2.0, or a short list)."""
    x1, x2 = SCROLLBAR_X
    y1, y2 = SCROLLBAR_TRACK
    hsv = cv2.cvtColor(screen[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    thumb = np.nonzero((((h > 80) & (h < 100) & (s > 150) & (v > 180)).mean(axis=1)) > 0.5)[0]
    track = np.nonzero((((s < 40) & (v > 50) & (v < 110)).mean(axis=1)) > 0.5)[0]
    if thumb.size < 50 or track.size < 50:
        return None
    return bool(max(track.max(), thumb.max()) - thumb.max() <= THUMB_AT_END)


def list_ended(screen, still):
    """Whether the list has been read to its end: the scrollbar says so, or,
    without one, `still` scrolls in a row left the same rows."""
    end = list_at_end(screen)
    return still >= LIST_END_AFTER if end is None else end


def find_ward(dev, ward, details_tpl, labels, max_steps=13):
    """On the Incident list, scroll until `ward` shows; return its Details
    button position, or None if it is not in the list."""
    scroll_to_top(dev)
    last, still = None, 0
    for _ in range(max_steps):
        screen = dev.screenshot()
        rows = visible_wards(screen, details_tpl, labels)
        if ward in rows:
            return rows[ward]
        still = still + 1 if set(rows) == last else 0
        if list_ended(screen, still):
            return None  # reached the end of the list
        last = set(rows)
        dev.swipe(540, 1200, 540, 900, 1500)  # slow drag, about one row
        time.sleep(1.2)
    return None


# ---------- the queue ----------

# ---------- a ward the game changed ----------

def changed_to(picture, ward, titles, swaps=False):
    """What `ward` is now, from its banner ("Blue Quinque Ward"), or None.

    When the game reshuffles its wards, each one shows a banner another ward
    had, and events take wards over for a while. A scan reads every ward, so
    it follows both (swaps=True): an event's banner (no ward title) names the
    ward after the event ("One Who Devours: Toka", from data/wards/events), or
    "Event Ward" for one the bot has no picture of. During a run only the
    queued ward is read, so a banner that is exactly another ward's, or an
    event's, is left alone there: the scan sorts the wards out."""
    seen_kind = banner.kind(picture, titles)
    if not swaps:
        banners = load_numbered(paths.WARD_BANNERS, paths.USER_WARD_BANNERS)
        if any(n != ward and banner.same_picture(picture, image) for n, image in banners.items()):
            return None
        return banner.name_for(banner.colour(picture), seen_kind)
    if seen_kind is None:
        return banner.event_name(picture, banner.load_events()) or banner.EVENT_WARD
    return banner.name_for(banner.colour(picture), seen_kind)


def reward_of(name):
    return banner.REWARDS.get(banner.expected(name)[1], "")


def learn(screen, ward, name, old="", header=False, label=None):
    """Save what `ward` is now: its banner (and its header and label for a
    new ward) and its name, in your wards folder. The app follows the log line."""
    from .capture_ward import record
    record(ward, name, reward_of(name), header=header_of(screen) if header else None,
           picture=banner.crop(screen), label=label)
    if old:
        log(f"Updated ward #{ward}: it is now the {name} (was the {old}).")
    else:
        log(f"Added ward #{ward}: the {name}.")


class TwoReads:
    """Acts on what a screen shows only when two screenshots in a row read
    the same: a banner's moving effects must not rename a ward."""

    def __init__(self):
        self.last, self.tries = {}, {}

    def agree(self, key, value):
        same = key in self.last and self.last[key] == value
        self.last[key] = value
        self.tries[key] = self.tries.get(key, 0) + 1
        return same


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


# Auto-repeat: on the team screen (Begin Battle) the game has an "AutoRepeat
# OFF / ON" button. With it on, Begin Battle plays the ward 10 times by itself:
# it goes through the results, the ward screen and the team screen on its own,
# showing "AutoRepeat n/10" at the top for a few seconds on each, and ends on
# an "AutoRepeat Summary" screen with a Next button.
AUTOREPEAT_RUNS = 10
AUTOREPEAT_BUTTON = (540, 1525)   # centre of the OFF / ON button
AUTOREPEAT_REGION = (380, 1480, 700, 1570)
AUTOREPEAT_TOAST_REGION = (300, 100, 780, 260)
# In each battle of a block the game shows "N/10 ON" above MENU. The numbers
# differ only in their first digits, so a reading must win by a margin.
COUNTER_REGION = (880, 1760, 1080, 1835)
COUNTER_THRESHOLD = 0.95
COUNTER_MARGIN = 0.03
# With the game's new font the counter is yellow, in two styles, and is read
# character by character (glyphs.read_counter), inside the button's frame.
COUNTER_TEXT = (905, 1771, 1070, 1822)

# Ward screens in a row that read as another ward than the queued one before
# the bot stops: the first can be a screen that was open when it started.
MAX_WRONG_SCREENS = 3
# A banner still loading is waited for this many screenshots (wait_for_banner).
MAX_BANNER_WAITS = 10
# A ward screen's "Ward #NN" that does not read is read again on this many
# screenshots: in winter the game lets snow fall over it, and a flake on the
# number is gone a moment later.
MAX_HEADER_WAITS = 20


class Wards:
    """Handles the "ward_screen" and "open_ward" actions of modes/ward.json,
    and Auto-repeat ("begin_battle" and "autorepeat_done" in data/rules.json).

    Each returns how to change the rule's tap: {"tap_at", "label", "name"}
    or {"tap": False}; an empty dict keeps the rule as it is (Confirm).
    With no queue it just repeats the open ward on `difficulty`.
    """

    def __init__(self, templates, queue_items, difficulty, autorepeat=False):
        self.templates = templates
        self.autorepeat = autorepeat and bool(queue_items)
        self.block = None        # quests cleared when the Auto-repeat block in play began
        self.block_run = None    # the block's run last read in battle ("N/10")
        self.toggle_tries = 0    # taps on the button that did not change it
        self.details_tpl = looks(templates, "incident_details")
        self.labels, self.headers = load_pictures()
        self.queue = parse_queue(queue_items, difficulty)
        self.difficulty = difficulty
        self.index = 0
        self.base = 0  # clears counted when the current ward started
        self.select_tries = 0
        self.wrong_screens = 0  # ward screens in a row that were not the queued ward's
        self.skipped = []  # wards left out: no active incident
        self.names = {n: v.get("name", "") for n, v in load_info().items()}
        # What each ward should be (the same names; kept apart for the log).
        self.shipped = {n: v.get("name", "") for n, v in game_info().items() if isinstance(v, dict)}
        self.titles = banner.load_titles()
        self.checked = set()  # wards whose banner was read this session
        self.reads = TwoReads()  # a changed ward is updated only when two screenshots agree
        self.changed = []     # wards left out: the game changed them
        self.finish = None    # the run ends once the bot is back on the Incident list
        for q in self.queue:  # what each queued ward is, to find it again if the game moves it
            q["name"] = self.names.get(q["ward"], "")
        self.scan = None      # the update of every ward, while it runs (tgbot/scan.py)
        self.header_waits = 0  # screenshots of this ward screen with its number not read
        self.banner_waits = 0  # screenshots of this ward screen with its banner still loading
        self.scanned = False  # once a session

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
        self.wrong_screens = 0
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

    def _update_wards(self, ward, seen):
        """The queued ward changed: go back and update every ward, then play
        the queued wards by their names (open_ward, _after_update)."""
        from .scan import Scan  # scan imports this module
        name = self.target["name"]
        log(f"Ward #{ward} changed in the game (it looks like {seen} now): updating every ward "
            f"to find the {name}.")
        self.scan, self.scanned = Scan(self.templates), True
        label = f"leave_changed_ward_{ward}"
        return {"tap_at": BACK_BUTTON, "label": label, "name": label}

    def _after_update(self):
        """Every ward is updated: each queued ward still to play is played
        where its name is now, or skipped when no ward has its name."""
        there = self.scan.seen | self.scan.listed  # a ward the update did not see may be gone
        self.scan = None
        self.labels, self.headers = load_pictures()
        self.names = {n: v.get("name", "") for n, v in load_info().items()}
        self.shipped = {n: v.get("name", "") for n, v in game_info().items() if isinstance(v, dict)}
        for q in self.queue[self.index:]:
            name, old = q["name"], q["ward"]
            if not name:
                continue
            found = sorted((n for n, now in self.names.items() if now == name),
                           key=lambda n: (n not in there, n != old, n))
            if found and found[0] == old:
                continue
            if found:
                q["ward"] = found[0]
                log(f"The {name} is now Ward #{found[0]} (it was Ward #{old}): playing it there.")
            else:
                q["gone"] = True
                log(f"Ward #{old} is no longer the {name}, and no ward is the {name} now. "
                    "Skipping it.")

    def _leave_other_ward(self, screen, on):
        """A ward screen that is not the queued ward's: back to the list. When
        the queued ward's own row keeps opening a screen that reads as another
        ward (or none), its "Ward #NN" no longer looks like the saved one: stop,
        rather than go between the list and that screen for ever (the taps
        alternate, so the repeated-tap limit never sees it)."""
        self.wrong_screens += 1
        if self.wrong_screens >= MAX_WRONG_SCREENS:
            ward = self.target["ward"]
            seen = f"Ward #{on}" if on is not None else "no saved ward"
            log(f"Opened Ward #{ward} {self.wrong_screens} times, but its screen reads as {seen}: "
                "the game may show the ward's number differently now. Stopping.")
            save_unknown(screen)
            log("The screen is saved in unknown/.")
            raise Finished("stuck")
        label = f"leave_ward_{on}"
        return {"tap_at": BACK_BUTTON, "label": label, "name": label}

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

    # ---------- Auto-repeat ----------
    @property
    def in_block(self):
        """An Auto-repeat block the bot started is being played by the game."""
        return self.block is not None

    def _seen(self, screen, name, region, threshold=0.9):
        return find_any(screen, looks(self.templates, name), threshold, region) is not None

    def autorepeat_state(self, screen):
        """ "on", "off", or None when the team screen has no Auto-repeat button."""
        if self._seen(screen, "autorepeat_on", AUTOREPEAT_REGION):
            return "on"
        if self._seen(screen, "autorepeat_off", AUTOREPEAT_REGION):
            return "off"
        return None

    def runs_left(self, cleared):
        return self.target["runs"] - (cleared - self.base)

    def begin_battle(self, screen, cleared):
        """The team screen: set the Auto-repeat button for the runs left, then
        Begin Battle ({}). A block of 10 is played when 10 or more runs are
        left; fewer are played one by one. While a block is in play the game
        presses the buttons itself, and the bot never touches the button."""
        if not self.autorepeat or not self.queue or self.finish or self.index >= len(self.queue):
            return {}
        state = self.autorepeat_state(screen)
        if state is None or self.in_block:
            return {}
        if self._seen(screen, "autorepeat_toast", AUTOREPEAT_TOAST_REGION):
            return {}  # a block someone else started: leave it to the game
        want = "on" if self.runs_left(cleared) >= AUTOREPEAT_RUNS else "off"
        if state != want:
            self.toggle_tries += 1
            if self.toggle_tries <= 3:
                label = f"autorepeat_{want}"
                # its own name, so the rule's cooldown does not hold back Begin Battle
                return {"tap_at": AUTOREPEAT_BUTTON, "label": label, "name": label}
            if want == "on":
                log("The AutoRepeat button will not turn on: playing the runs one by one.")
                self.autorepeat = False
            return {}
        self.toggle_tries = 0
        if want == "on":
            self.block = cleared
            log(f"{self._title(self.target['ward'])}: Auto-repeat, {AUTOREPEAT_RUNS} runs "
                f"({self.runs_left(cleared) - AUTOREPEAT_RUNS} left after it)")
        return {}

    def battle_count(self, screen):
        """N of the "N/10 ON" counter in a block's battle, or None."""
        scores = []
        for n in range(1, AUTOREPEAT_RUNS + 1):
            hit = find(screen, self.templates.get(f"autorepeat_count_{n}"), 0.0, COUNTER_REGION)
            if hit is not None:
                scores.append((hit[0], n))
        scores.sort(reverse=True)
        if scores:
            best, n = scores[0]
            runner_up = scores[1][0] if len(scores) > 1 else 0.0
            if best >= COUNTER_THRESHOLD and best - runner_up >= COUNTER_MARGIN:
                return n
        x1, y1, x2, y2 = COUNTER_TEXT
        return glyphs.read_counter(screen[y1:y2, x1:x2], counter_digits(), AUTOREPEAT_RUNS)

    def autorepeat_battle(self, screen, cleared):
        """A battle during a block: the runs before the one on the counter
        are done. Returns the quests cleared (never fewer than before)."""
        if not self.in_block:
            return cleared
        n = self.battle_count(screen)
        if n is None:
            return cleared
        if n != self.block_run:
            self.block_run = n
            t = self.target
            blocks = t["runs"] // AUTOREPEAT_RUNS
            number = (self.block - self.base) // AUTOREPEAT_RUNS + 1
            log(f"{self._title(t['ward'])}: Auto-repeat run {n}/{AUTOREPEAT_RUNS} · block {number}/{blocks}")
        return max(cleared, self.block + n - 1)

    def may_count(self, cleared):
        """False once a block has counted its 10 runs: more results before
        the Summary are not new runs."""
        return not self.in_block or cleared < self.block + AUTOREPEAT_RUNS

    def autorepeat_done(self, cleared):
        """The "AutoRepeat Summary" screen: the block's 10 runs are done.
        Returns the quests cleared, counting the whole block (the bot may
        miss a run's results while the game goes through them by itself)."""
        if not self.in_block:
            return cleared
        cleared = max(cleared, self.block + AUTOREPEAT_RUNS)
        self.block = self.block_run = None
        log(f"{self._title(self.target['ward'])}: Auto-repeat block done.")
        return cleared

    def ward_screen(self, screen, cleared):
        if self.finish:
            raise self.finish
        if self.scan:
            return self.scan.scan_ward(screen)
        if self.in_block:
            return {}  # the game plays the block: Confirm, as it does
        want = self.difficulty
        if self.queue:
            done = cleared - self.base
            if done >= self.target["runs"]:
                runs = self.target["runs"]
                log(f"{self._title(self.target['ward'])}: finished ({runs} run{'' if runs == 1 else 's'}).")
                self._advance(cleared)
                return {"tap_at": BACK_BUTTON, "label": "leave_ward", "name": "leave_ward"}
            on = ward_on_screen(screen, self.headers)
            if on is None and self.header_waits < MAX_HEADER_WAITS:
                self.header_waits += 1
                label = "wait_for_ward_number"
                return {"tap": False, "label": label, "name": label}
            self.header_waits = 0
            if on != self.target["ward"]:
                return self._leave_other_ward(screen, on)
            self.wrong_screens = 0
            check = on not in self.checked
            if check and banner.loading(banner.crop(screen)):
                self.banner_waits += 1
                if self.banner_waits <= MAX_BANNER_WAITS:
                    label = f"wait_for_ward_{on}_banner"
                    return {"tap": False, "label": label, "name": label}
                log(f"Ward #{on}'s banner did not load: playing it as queued; it is checked on its next visit.")
                check = False
            self.banner_waits = 0
            if check:
                changed, seen = self.ward_changed(screen, on)
                if changed:
                    # Once a session, a changed ward with a name sends the bot
                    # to update every ward and find that name again.
                    update = bool(self.target["name"]) and not self.scanned
                    now = changed_to(banner.crop(screen), on, self.titles)
                    if now is None and not update:  # an event's banner, or not a ward's: leave it alone
                        self.checked.add(on)
                        return self._skip_changed(screen, cleared, seen)
                    if not self.reads.agree(on, now or seen):
                        if self.reads.tries[on] <= 3:  # read it again on the next screenshot
                            label = f"read_ward_{on}_again"
                            return {"tap": False, "label": label, "name": label}
                        self.checked.add(on)  # it keeps reading differently: not sure enough
                        return self._skip_changed(screen, cleared, seen)
                    if update:  # two screenshots agree: the ward did change
                        return self._update_wards(on, seen)
                    learn(screen, on, now, self.shipped.get(on, ""))
                    self.names[on] = self.shipped[on] = now
                self.checked.add(on)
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

    def planned(self):
        """The quests the queue plays in all, as far as is known now: what the
        wards before this one played (a skipped ward counts only the runs it
        played) and the runs of this ward and the next ones still in the game."""
        return self.base + sum(q["runs"] for q in self.queue[self.index:] if not q.get("gone"))

    def cleared(self, count, runs):
        """Log line after a quest is cleared."""
        if self.queue:
            t = self.target
            log(f"{self._title(t['ward'])}: {count - self.base}/{t['runs']} runs done "
                f"· {count}/{self.planned()} in total")
        else:
            log(f"Run {count}/{runs} done" if runs else f"Run {count} done")

    def open_ward(self, dev, cleared):
        if self.finish:
            raise self.finish
        if not self.queue:
            return {"tap": False}
        if self.scan:
            try:
                return self.scan.scan_list(dev)
            except Finished:  # every ward is updated: back to the queue
                self._after_update()
        while self.target.get("gone"):
            self.changed.append(self.target["ward"])
            self._advance(cleared)
        ward = self.target["ward"]
        pos = find_ward(dev, ward, self.details_tpl, self.labels)
        if pos:
            return {"tap_at": pos, "label": f"open_ward_{ward}"}
        log(f"Ward #{ward} is not in the Incident list (no active incident?). Skipping it.")
        self.skipped.append(ward)
        self._advance(cleared)
        return {"tap": False}

    def describe(self, screen, action):
        if self.scan:
            return self.scan.describe(screen, "scan_ward" if action == "ward_screen" else "scan_list")
        if action == "ward_screen":
            return (f"ward #{ward_on_screen(screen, self.headers)}, "
                    f"selected difficulty: {selected_difficulty(screen)}, "
                    f"wanted: {self.target['difficulty'] if self.queue else self.difficulty}")
        return f"wards visible in the list: {visible_wards(screen, self.details_tpl, self.labels)}"
