"""Scan wards (--mode scan, the app's "Scan wards"): open every ward in
Territory > Incident, read what it is, and update the wards the game changed
or added.

For each row of the Incident list it taps Details, and on the ward's screen:

- reads the ward number from the "Ward #NN" header (wards.read_header);
- reads the banner: its colour and title give the ward's name ("Blue Quinque
  Ward", banner.name_for). A known ward whose banner changed is updated; a
  number the bot has never seen is added, with its header and banner (and,
  before the game's version 2.0, the "#NN" label cut from the list row it
  came from; 2.0 rows are read by their number, so they need no label);
- goes back to the list for the next row.

When the game reshuffles its wards, each shows a banner another ward had:
the scan follows them. An event's banner (no ward title) makes the ward that
event's ("One Who Devours: Toka", from data/wards/events, or "Event Ward").
It waits while a banner is still loading (the game shows a spinner first), and
while the number does not read as the opened row's (snow can fall over it). It
leaves a ward alone when its banner cannot be read or never loads, and when the
number stays unread (it is never guessed). Such wards are named in the summary. Every change is made only
when two screenshots in a row agree.

Once the list has been read to its end, the wards it no longer shows are
removed from the app's list (capture_ward.forget). Their pictures stay, so
they are still told apart, and a ward that comes back is added again by the
next scan. A scan that never reached the end of the list removes nothing, and
neither does one that could not read a row's number: that row may be the ward.
"""
import time

from . import banner
from .common import Finished, log
from .vision import best_match, looks, save_unknown
from .wards import (BACK_BUTTON, MAX_BANNER_WAITS, MAX_HEADER_WAITS, TwoReads, changed_to, cut_label, game_info, learn,
                    list_ended, list_rows, load_pictures, number_shown, read_header, scroll_to_top)

DETAILS_X = 795  # the Details buttons' x in the Incident list
ROW_READS = 3  # screenshots of the same rows before one counts as not readable
MAX_SCROLLS = 16  # one more than before LIST_END_AFTER, so the scan still reaches as far down


class Scan:
    """Handles the "scan_list" and "scan_ward" actions of modes/scan.json."""

    def __init__(self, templates):
        self.details_tpl = looks(templates, "incident_details")
        self.titles = banner.load_titles()
        self.seen = set()     # ward numbers looked at
        self.given_up = {}    # {i: label} rows that could not be read, not to open again
        self.opened = None    # the row just tapped: {"ward": number or None, "label": its "#NN" or None}
        self.where = None     # where a known label sits in a row, to cut a new one the same way
        self.reads = TwoReads()
        self.header_waits = 0   # screenshots of the open ward with its number not read
        self.banner_waits = {}  # {ward: screenshots of its screen with the banner still loading}
        self.updated, self.added, self.left = [], [], []
        self.listed = set()   # every ward recognised in the list, opened or not
        self.removed = 0
        self._reload()

    def _reload(self):
        self.labels, self.headers = load_pictures()
        self.info = game_info()

    def announce(self):
        log("Scanning the wards: opening each ward in Territory > Incident to read what it is.")

    # ---------- the Incident list ----------
    def scan_list(self, dev):
        """Tap the Details of the first row not looked at yet; when every row
        has been, end the scan."""
        scroll_to_top(dev)
        last, still = None, 0
        unread = None  # the list with a row whose number did not read
        for _ in range(MAX_SCROLLS):
            screen = dev.screenshot()
            rows = list_rows(screen, self.details_tpl, self.labels)
            for _ in range(ROW_READS - 1):
                if not self._unread(rows):
                    break
                time.sleep(0.5)  # something may cover the number for a moment
                screen = dev.screenshot()
                rows = list_rows(screen, self.details_tpl, self.labels)
            self.listed.update(ward for _, ward, _ in rows if ward is not None)
            self.where = next((where for _, ward, where in rows if ward is not None), self.where)
            if unread is None and self._unread(rows):
                unread = screen
            for dy, ward, _ in rows:
                if ward is not None and ward not in self.seen:
                    self.opened = {"ward": ward, "label": None}
                    return {"tap_at": (DETAILS_X, dy), "label": f"scan_open_ward_{ward}"}
                if ward is None and self.where is not None:
                    label = cut_label(screen, dy, self.where)
                    if best_match(label, self.given_up) is None:
                        self.opened = {"ward": None, "label": label}
                        return {"tap_at": (DETAILS_X, dy), "label": "scan_open_new_ward"}
            shown = [ward for _, ward, _ in rows]
            still = still + 1 if shown == last else 0
            if list_ended(screen, still):
                self._finish(reached_end=True, unread=unread)  # the end of the list
            last = shown
            dev.swipe(540, 1200, 540, 900, 1500)  # slow drag, about one row
            time.sleep(1.2)
        self._finish(reached_end=False)

    @staticmethod
    def _unread(rows):
        """Whether a row's number shows but does not read."""
        return any(ward is None and number_shown(dy) for dy, ward, _ in rows)

    def _finish(self, reached_end, unread=None):
        # Wards the list no longer shows are gone from the game. Only after
        # reading every row of the list to its end: a scan cut short, or a row
        # that did not read, proves nothing.
        missing = sorted(set(self.info) - self.seen - self.listed)
        if missing and reached_end and unread is None:
            for n in missing:
                forget(n)
                log(f"Removed ward #{n} ({self.info[n].get('name', 'unnamed')}): "
                    "it is no longer in the Incident list.")
            self.removed = len(missing)
        notes = [f"{len(self.seen)} ward{'' if len(self.seen) == 1 else 's'} looked at"]
        if self.updated:
            notes.append("updated: " + ", ".join(self.updated))
        if self.added:
            notes.append("added: " + ", ".join(self.added))
        if self.left:
            notes.append("left as they are: " + ", ".join(self.left))
        if self.removed:
            notes.append(f"removed: {self.removed} ward{'' if self.removed == 1 else 's'} no longer in the list")
        if not self.updated and not self.added and not self.removed:
            notes.append("nothing changed")
        log("Scan done: " + "; ".join(notes) + ".")
        if missing and not reached_end:
            log("The end of the Incident list was not reached, so no ward is removed. Not seen: "
                + ", ".join(f"#{n}" for n in missing) + ".")
        elif unread is not None:
            save_unknown(unread)
            log("Some rows of the Incident list could not be read, so no ward is removed; "
                "the list is saved in unknown/."
                + (" Not seen: " + ", ".join(f"#{n}" for n in missing) + "." if missing else ""))
        raise Finished("scan_done")

    # ---------- a ward's screen ----------
    def scan_ward(self, screen):
        opened = self.opened
        if opened is None:  # open before the scan began, or a stray tap: back to the list
            return self._back()
        number = read_header(screen, self.headers)
        misread = number is None or (opened["ward"] is not None and number != opened["ward"])
        if misread and self.header_waits < MAX_HEADER_WAITS:  # something may cover it, such as falling snow
            self.header_waits += 1
            label = "scan_wait_for_ward_number"
            return {"tap": False, "label": label, "name": label}
        if number is None:
            row = "A ward" if opened["ward"] is None else f"Ward #{opened['ward']}"
            log(f"{row}'s number could not be read on its screen. "
                "It is left as it is; its screen is saved in unknown/.")
            save_unknown(screen)
            return self._give_up(opened, "a ward whose number could not be read" if opened["ward"] is None
                                 else f"#{opened['ward']} (number not read)")
        if misread:
            log(f"Ward #{opened['ward']}'s screen reads as Ward #{number}. It is left as it is.")
            self.left.append(f"#{opened['ward']} (its screen reads as #{number})")
            self.seen.add(opened["ward"])
            return self._back()
        picture = banner.crop(screen)
        if banner.loading(picture):  # the game shows a spinner until the banner arrives
            waits = self.banner_waits[number] = self.banner_waits.get(number, 0) + 1
            if waits <= MAX_BANNER_WAITS:
                label = f"scan_wait_for_ward_{number}_banner"
                return {"tap": False, "label": label, "name": label}
            log(f"Ward #{number}'s banner did not load: left as it is.")
            self.left.append(f"#{number} (banner did not load)")
            return self._done(number)
        known = self.info.get(number)
        if known:
            name = known.get("name", "")
            changed, seen = banner.check(picture, banner.saved_banner(number), name, self.titles)
            now = changed_to(picture, number, self.titles, swaps=True) if changed else None
            if changed and now is None:
                log(f"Ward #{number} shows {seen}, not the {name}, and its banner could not be read. "
                    "Left as it is.")
                self.left.append(f"#{number} ({seen})")
                return self._done(number)
            if changed:
                again = self._read_again(number, now)
                if again:
                    return again
                learn(screen, number, now, old=name, label=opened["label"])
                self.updated.append(f"#{number} ({now})")
            elif opened["label"] is not None and opened["ward"] is None:
                # Its "#NN" no longer matched the saved label: keep the one it shows now.
                learn_label(number, opened["label"])
            return self._done(number)
        now = changed_to(picture, number, self.titles, swaps=True)
        if opened["label"] is None and number not in self.labels and opened["ward"] != number:
            log(f"Ward #{number} is new, but its \"#{number}\" in the list could not be cut: not added.")
            return self._give_up(opened, f"#{number} (new, no label)", number)
        if now is None:
            log(f"Ward #{number} is new, but its banner could not be read: not added.")
            self.left.append(f"#{number} (new, {banner.describe(banner.colour(picture), banner.kind(picture, self.titles))})")
            return self._give_up(opened, None, number)
        again = self._read_again(number, now)
        if again:
            return again
        learn(screen, number, now, header=True, label=opened["label"])
        self.added.append(f"#{number} ({now})")
        return self._done(number)

    def _read_again(self, number, now):
        """None when two screenshots in a row agree on `now`; else the tap to wait for another."""
        if self.reads.agree(number, now):
            return None
        if self.reads.tries[number] <= 3:
            label = f"scan_read_ward_{number}_again"
            return {"tap": False, "label": label, "name": label}
        log(f"Ward #{number}'s banner keeps reading differently: left as it is.")
        self.left.append(f"#{number} (unclear banner)")
        return self._done(number)

    def _done(self, number):
        self.seen.add(number)
        self._reload()
        return self._back()

    def _give_up(self, opened, note, number=None):
        if opened["label"] is not None:
            self.given_up[len(self.given_up)] = opened["label"]
        if number is not None:
            self.seen.add(number)
        elif opened["ward"] is not None:
            self.seen.add(opened["ward"])
        if note:
            self.left.append(note)
        return self._back()

    def _back(self):
        self.opened = None
        self.header_waits = 0
        return {"tap_at": BACK_BUTTON, "label": "scan_back_to_list"}

    def describe(self, screen, action):
        if action == "scan_ward":
            return f"ward #{read_header(screen, self.headers)} (read from its header)"
        return f"rows in the list: {[ward for _, ward, _ in list_rows(screen, self.details_tpl, self.labels)]}"


def forget(number):
    from .capture_ward import forget as leave_out
    leave_out(number)


def learn_label(number, label):
    from .capture_ward import record
    record(number, label=label)
