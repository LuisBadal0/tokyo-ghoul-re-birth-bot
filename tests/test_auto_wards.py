"""The bot updates the wards by itself: during a run when a queued ward's
banner changed, and in a scan of every ward (--mode scan), which also adds
wards it has never seen.

Offline: screens are built from the shipped pictures, the emulator is a fake
that only returns them, and everything is saved into throwaway folders laid
out as in the exe (shipped wards apart from yours).
"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import banner, paths, scan, wards
from tgbot.app import App
from tgbot.common import Finished
from tgbot.vision import load_numbered
from tests.test_capture_ward import (SHIPPED_WARDS, TEMPLATES, incident_screen, noise, shining, use_folders,
                                     ward_screen)

HEADERS = load_numbered(os.path.join(SHIPPED_WARDS, "headers"))
LABELS = load_numbered(os.path.join(SHIPPED_WARDS, "labels"))


def header_for(digits):
    """A "Ward #NN" header for any number whose digits the shipped headers show,
    put together cell by cell like the game draws it. "?" is a digit no saved
    header shows (a mirrored 4, as a stand-in for a first 5 or 6)."""
    cells = {}
    for n, image in HEADERS.items():
        for i, d in enumerate(str(n)):
            x = wards.DIGIT_X + wards.DIGIT_W * i
            cells.setdefault(d, image[:, x:x + wards.DIGIT_W])
    cells["?"] = cells["4"][:, ::-1]
    header = HEADERS[1].copy()
    header[:, wards.DIGIT_X:] = HEADERS[1][:, -1:]  # wipe the "1": background only
    for i, d in enumerate(digits):
        x = wards.DIGIT_X + wards.DIGIT_W * i
        header[:, x:x + wards.DIGIT_W] = cells[d]
    return header


class ExeFolders(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.shipped = os.path.join(folder, "bundle", "wards")
        shutil.copytree(SHIPPED_WARDS, self.shipped)
        self.mine = os.path.join(folder, "data", "wards")
        use_folders(self, self.shipped, self.mine, folder)
        self.logged = []
        for target in ("tgbot.wards.log", "tgbot.scan.log"):
            patch = mock.patch(target, self.logged.append)
            patch.start()
            self.addCleanup(patch.stop)
        for target in ("tgbot.wards.save_unknown", "tgbot.scan.save_unknown", "time.sleep"):
            patch = mock.patch(target)
            patch.start()
            self.addCleanup(patch.stop)

    def mine_json(self):
        with open(paths.USER_WARD_CAPTURED, encoding="utf-8") as f:
            return json.load(f)

    def saved(self):
        """The wards added or updated, without the ones marked gone: a test
        list shows only the rows it is about, so a scan removes the rest."""
        if not os.path.exists(paths.USER_WARD_CAPTURED):
            return {}
        return {k: v for k, v in self.mine_json().items() if not v.get("gone")}

    def picture(self, folder, ward):
        return load_numbered(os.path.join(self.mine, folder)).get(ward)


class EveryDigitTests(unittest.TestCase):
    """The shipped headers hold every digit (#5's 5 and #16's 6 were the last),
    so any ward number is read, and no digit is taken for another."""

    def test_the_saved_headers_hold_every_digit(self):
        self.assertEqual(sorted(wards.digit_library(HEADERS)), list("0123456789"))

    def test_any_number_is_read(self):
        for n in (6, 10, 15, 16, 19, 24, 25, 26, 36, 47, 50, 56, 60, 61, 66, 69, 90, 96, 105, 106, 169):
            with self.subTest(ward=n):
                self.assertEqual(wards.read_number(header_for(str(n)), HEADERS), n)

    def test_no_digit_is_taken_for_another(self):
        library = wards.digit_library(HEADERS)
        for digit, cells in library.items():
            for other, pictures in library.items():
                if other != digit:
                    with self.subTest(digit=digit, other=other):
                        best = max(float(cv2.matchTemplate(c, wards._glyph(p), cv2.TM_CCOEFF_NORMED).max())
                                   for c in cells for p in pictures)
                        self.assertLess(best, wards.SAME_DIGIT)

    def test_a_digit_a_pixel_off_still_reads(self):
        header = header_for("16")
        header[1:, :] = header[:-1, :].copy()  # the whole header drawn a pixel lower
        self.assertEqual(wards.read_number(header, HEADERS), 16)


class NumberTests(unittest.TestCase):
    def test_every_saved_header_reads_as_its_number(self):
        for n, header in HEADERS.items():
            with self.subTest(ward=n):
                self.assertEqual(wards.read_number(header, HEADERS), n)

    def test_numbers_never_saved_are_read_from_the_digits_seen(self):
        for digits in ("24", "12", "31", "48", "99", "107"):
            with self.subTest(number=digits):
                self.assertEqual(wards.read_number(header_for(digits), HEADERS), int(digits))

    def test_a_digit_no_saved_header_shows_is_not_guessed(self):
        # #20 is the only saved ward with a 0, #9 the only one with a 9.
        without = {n: h for n, h in HEADERS.items() if n not in (20, 9)}
        self.assertIsNone(wards.read_number(HEADERS[20], without))
        self.assertIsNone(wards.read_number(HEADERS[9], without))
        self.assertIsNone(wards.read_number(header_for("2?"), HEADERS))
        self.assertIsNone(wards.read_number(header_for("?"), HEADERS))


class NameTests(unittest.TestCase):
    def test_each_shipped_banner_names_its_ward(self):
        titles = banner.load_titles()
        for n, info in wards._read(os.path.join(SHIPPED_WARDS, "wards.json")).items():
            with self.subTest(ward=n):
                image = banner.saved_banner(n)
                self.assertEqual(banner.name_for(banner.colour(image), banner.kind(image, titles)), info["name"])
                self.assertEqual(wards.reward_of(info["name"]), info["reward"])

    def test_a_banner_without_a_ward_title_has_no_name(self):
        self.assertIsNone(banner.name_for("red", None))   # "One Who Devours"
        self.assertIsNone(banner.name_for(None, "kagune"))


class ListReadingTests(unittest.TestCase):
    """A row is a known ward only when its label is that ward's own: the real
    "#5" (cut from the game's Incident list) scores 0.90 against the saved
    "#8", and was taken for #8, so a scan skipped ward #5 as seen."""

    LABEL_5 = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "ward_label_5.png"))
    WITHOUT_5 = {n: label for n, label in LABELS.items() if n != 5}  # #5 not saved (yet)

    def test_a_ward_with_no_saved_label_is_not_taken_for_a_look_alike(self):
        screen = incident_screen([LABELS[8], self.LABEL_5, LABELS[3]])
        rows = wards.list_rows(screen, TEMPLATES["incident_details"], self.WITHOUT_5)
        self.assertEqual([ward for _, ward, _ in rows], [8, None, 3])

    def test_a_run_never_opens_it_for_the_look_alike(self):
        screen = incident_screen([self.LABEL_5])
        self.assertEqual(wards.visible_wards(screen, TEMPLATES["incident_details"], self.WITHOUT_5), {})

    def test_every_saved_label_still_reads_as_its_ward(self):
        screen_rows = sorted(LABELS)
        for start in range(0, len(screen_rows), 5):
            numbers = screen_rows[start:start + 5]
            rows = wards.list_rows(incident_screen([LABELS[n] for n in numbers]), TEMPLATES["incident_details"],
                                   LABELS)
            self.assertEqual([ward for _, ward, _ in rows], numbers)


class LabelSeenAnotherWayTests(ExeFolders):
    """A row's "#NN" is white on grey, or yellow on red (with a cyan dot) for
    a while. Update wards once found #17 yellow on red, did not recognise it,
    and saved that "#17". It took the place of the shipped label, so once the
    row was white on grey again, a run no longer found #17 in the list."""

    RED_17 = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "ward_label_17_red.png"))

    def test_a_yellow_on_red_row_is_its_ward_with_only_the_usual_label_saved(self):
        screen = incident_screen([LABELS[3], self.RED_17, LABELS[20]])
        rows = wards.list_rows(screen, TEMPLATES["incident_details"], LABELS)
        self.assertEqual([ward for _, ward, _ in rows], [3, 17, 20])
        self.assertEqual(sorted(wards.visible_wards(screen, TEMPLATES["incident_details"], LABELS)), [3, 17, 20])

    def test_a_yellow_on_red_row_is_no_other_ward(self):
        without_17 = {n: label for n, label in LABELS.items() if n != 17}
        screen = incident_screen([self.RED_17])
        self.assertEqual(wards.visible_wards(screen, TEMPLATES["incident_details"], without_17), {})

    def test_a_ward_is_found_whichever_of_its_labels_the_row_shows(self):
        from tgbot.capture_ward import record
        other_look = noise(50, 115, 7)
        record(17, label=other_look)
        w = wards.Wards(TEMPLATES, ["17:1"], "A")
        for row in (LABELS[17], other_look):
            with self.subTest(row="shipped" if row is LABELS[17] else "saved by a scan"):
                screen = incident_screen([LABELS[3], row])
                self.assertEqual(sorted(wards.visible_wards(screen, TEMPLATES["incident_details"], w.labels)),
                                 [3, 17])
                rows = wards.list_rows(screen, TEMPLATES["incident_details"], w.labels)
                self.assertEqual([ward for _, ward, _ in rows], [3, 17])


class DuringARunTests(ExeFolders):
    def queue(self, *items):
        return wards.Wards(TEMPLATES, list(items), "A")

    def test_a_ward_that_became_another_kind_is_updated_and_played(self):
        w = self.queue("20:2")
        w.scanned = True  # every ward was already updated this session (tests/test_moved_wards.py)
        screen = ward_screen(HEADERS[20], shining(banner.saved_banner(3)))  # now Blue Quinque
        first = w.ward_screen(screen, cleared=0)
        self.assertEqual(first, {"tap": False, "label": "read_ward_20_again", "name": "read_ward_20_again"})
        self.assertFalse(os.path.exists(paths.USER_WARD_CAPTURED))  # nothing saved on one reading
        played = w.ward_screen(screen, cleared=0)
        self.assertNotEqual(played.get("tap_at"), wards.BACK_BUTTON)  # played, not skipped
        self.assertIn("Updated ward #20: it is now the Blue Quinque Ward (was the Red Kagune Ward).", self.logged)
        self.assertEqual(self.mine_json(), {"20": {"name": "Blue Quinque Ward", "reward": "weapon mods"}})
        np.testing.assert_array_equal(self.picture("banners", 20), banner.crop(screen))
        self.assertEqual(w.changed, [])
        self.assertEqual(w.names[20], "Blue Quinque Ward")  # the log names it as it is now

    def test_one_odd_reading_changes_nothing(self):
        w = self.queue("20:2")
        w.ward_screen(ward_screen(HEADERS[20], shining(banner.saved_banner(3))), cleared=0)
        played = w.ward_screen(ward_screen(HEADERS[20], banner.saved_banner(20)), cleared=0)
        self.assertNotEqual(played.get("tap_at"), wards.BACK_BUTTON)
        self.assertFalse(os.path.exists(paths.USER_WARD_CAPTURED))
        self.assertFalse(any(line.startswith("Updated ward") for line in self.logged))

    def test_an_event_banner_is_still_skipped(self):
        w = self.queue("14:1", "3:1")
        w.scanned = True  # every ward was already updated this session (tests/test_moved_wards.py)
        change = w.ward_screen(ward_screen(HEADERS[14], banner.saved_banner(11)), cleared=0)
        self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.assertEqual(w.changed, [14])
        self.assertFalse(os.path.exists(paths.USER_WARD_CAPTURED))


class FakeDevice:
    """The emulator, showing one Incident list: it only returns screenshots."""

    def __init__(self, screen):
        self.screen = screen

    def screenshot(self):
        return self.screen

    def swipe(self, *args):
        pass


class ScanTests(ExeFolders):
    def scan_through(self, list_screen, ward_screens):
        """Run the scan: list, ward, list, ... until it finishes. `ward_screens`
        maps the Details y tapped to the ward screen it opens."""
        s = scan.Scan(TEMPLATES)
        dev = FakeDevice(list_screen)
        for _ in range(30):
            try:
                tap = s.scan_list(dev)
            except Finished as done:
                return done.reason
            y = tap["tap_at"][1]
            screen = ward_screens[min(ward_screens, key=lambda row: abs(row - y))]  # the row tapped
            change = s.scan_ward(screen)
            while change.get("tap") is False:  # reads the banner again
                change = s.scan_ward(screen)
            self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.fail("the scan never finished")

    @staticmethod
    def rows(n):
        return [wards.LIST_TOP + 120 + i * 180 for i in range(n)]

    def test_a_scan_updates_changed_wards_adds_new_ones_and_follows_events(self):
        new_label = noise(50, 115, 2)
        list_screen = incident_screen([LABELS[3], LABELS[20], new_label, LABELS[14]])
        y3, y20, y24, y14 = self.rows(4)
        screens = {
            y3: ward_screen(HEADERS[3], banner.saved_banner(3)),                # unchanged
            y20: ward_screen(HEADERS[20], shining(banner.saved_banner(3))),     # now Blue Quinque
            y24: ward_screen(header_for("24"), shining(banner.saved_banner(22))),  # new: Red Quinque
            y14: ward_screen(HEADERS[14], banner.saved_banner(11)),             # the "One Who Devours: Toka" event
        }
        self.assertEqual(self.scan_through(list_screen, screens), "scan_done")

        self.assertEqual(self.saved(), {"14": {"name": "One Who Devours: Toka", "reward": ""},
                                            "20": {"name": "Blue Quinque Ward", "reward": "weapon mods"},
                                            "24": {"name": "Red Quinque Ward", "reward": "weapon mods"}})
        np.testing.assert_array_equal(self.picture("labels", 24), new_label)
        np.testing.assert_array_equal(self.picture("headers", 24), header_for("24"))
        np.testing.assert_array_equal(self.picture("banners", 14), banner.crop(screens[y14]))
        self.assertIn("Updated ward #20: it is now the Blue Quinque Ward (was the Red Kagune Ward).", self.logged)
        self.assertIn("Updated ward #14: it is now the One Who Devours: Toka (was the Yellow Kagune Ward).",
                      self.logged)
        self.assertIn("Added ward #24: the Red Quinque Ward.", self.logged)
        summary = next(line for line in self.logged if line.startswith("Scan done: "))
        self.assertEqual(summary, "Scan done: 4 wards looked at; updated: #20 (Blue Quinque Ward), "
                                  "#14 (One Who Devours: Toka); added: #24 (Red Quinque Ward); "
                                  "removed: 10 wards no longer in the list.")  # the list showed only these 4
        self.assertIn("Removed ward #1 (Growth Ward): it is no longer in the Incident list.", self.logged)
        self.assertNotIn(1, wards.load_info())

        # The bot now knows ward #24: a run finds it in the list and plays it.
        w = wards.Wards(TEMPLATES, ["24:1"], "A")
        self.assertIn(24, wards.visible_wards(list_screen, TEMPLATES["incident_details"], w.labels))
        self.assertEqual(wards.ward_on_screen(screens[y24], w.headers), 24)
        self.assertFalse(w.ward_changed(screens[y24], 24)[0])
        self.assertIn(24, wards.load_info())

    def test_a_scan_follows_wards_the_game_reshuffled(self):
        # The game moved the wards around: each shows what another ward was
        # (#3 got #23's Yellow Quinque banner, #23 got #7's Green Kagune, ...),
        # #8 (hidden, not in wards.json) became the Common Front, and #14
        # carries the "One Who Devours" event banner.
        list_screen = incident_screen([LABELS[3], LABELS[23], LABELS[8], LABELS[14]])
        y3, y23, y8, y14 = self.rows(4)
        screens = {
            y3: ward_screen(HEADERS[3], banner.saved_banner(23)),
            y23: ward_screen(HEADERS[23], banner.saved_banner(7)),
            y8: ward_screen(HEADERS[8], banner.saved_banner(18)),
            y14: ward_screen(HEADERS[14], banner.saved_banner(11)),
        }
        self.assertEqual(self.scan_through(list_screen, screens), "scan_done")
        self.assertEqual(self.saved(), {"3": {"name": "Yellow Quinque Ward", "reward": "weapon mods"},
                                            "8": {"name": "Common Front", "reward": ""},
                                            "14": {"name": "One Who Devours: Toka", "reward": ""},
                                            "23": {"name": "Green Kagune Ward", "reward": "weapon mods"}})
        np.testing.assert_array_equal(self.picture("banners", 3),  # #23's old banner, as shipped
                                      load_numbered(os.path.join(SHIPPED_WARDS, "banners"))[23])
        self.assertIn(8, wards.load_info())  # the app lists it now
        summary = next(line for line in self.logged if line.startswith("Scan done: "))
        self.assertNotIn("left as they are", summary)

    def test_an_event_the_bot_has_no_picture_of_is_an_event_ward(self):
        # A new event's banner: no ward title, and not one in data/wards/events.
        new_event = shining(banner.saved_banner(11))
        self.assertIsNone(banner.event_name(new_event, banner.load_events()))
        list_screen = incident_screen([LABELS[14]])
        (y14,) = self.rows(1)
        self.scan_through(list_screen, {y14: ward_screen(HEADERS[14], new_event)})
        self.assertEqual(self.saved(), {"14": {"name": "Event Ward", "reward": ""}})
        np.testing.assert_array_equal(self.picture("banners", 14), new_event)  # the card shows it

    def test_when_the_event_ends_the_next_scan_finds_the_ward_again(self):
        list_screen = incident_screen([LABELS[14]])
        (y14,) = self.rows(1)
        self.scan_through(list_screen, {y14: ward_screen(HEADERS[14], banner.saved_banner(11))})
        self.assertEqual(wards.game_info()[14]["name"], "One Who Devours: Toka")
        # A scan while the event goes on changes nothing.
        self.logged.clear()
        self.scan_through(list_screen, {y14: ward_screen(HEADERS[14], shining(banner.saved_banner(11)))})
        self.assertFalse(any(line.startswith("Updated ward") for line in self.logged))
        # The event is over: #14 is a Yellow Kagune ward again.
        yellow = load_numbered(os.path.join(SHIPPED_WARDS, "banners"))[14]
        self.scan_through(list_screen, {y14: ward_screen(HEADERS[14], yellow)})
        self.assertEqual(wards.game_info()[14], {"name": "Yellow Kagune Ward", "reward": "weapon mods"})
        self.assertIn("Updated ward #14: it is now the Yellow Kagune Ward (was the One Who Devours: Toka).",
                      self.logged)

    def test_a_new_ward_with_an_unknown_digit_is_left_and_not_opened_again(self):
        header = header_for("2?")
        list_screen = incident_screen([LABELS[3], noise(50, 115, 2)])
        y3, y_new = self.rows(2)
        screens = {y3: ward_screen(HEADERS[3], banner.saved_banner(3)),
                   y_new: ward_screen(header, shining(banner.saved_banner(22)))}
        self.assertEqual(self.scan_through(list_screen, screens), "scan_done")
        self.assertEqual(self.saved(), {})  # nothing added or updated
        self.assertTrue(any("number could not be read" in line for line in self.logged))
        summary = next(line for line in self.logged if line.startswith("Scan done: "))
        self.assertIn("left as they are: a ward whose number has a new digit", summary)
        self.assertNotIn("added", summary)  # nothing added; the 12 wards not in this short list are removed

    def test_wards_no_longer_in_the_list_are_removed(self):
        list_screen = incident_screen([LABELS[3], LABELS[20]])
        y3, y20 = self.rows(2)
        screens = {y3: ward_screen(HEADERS[3], banner.saved_banner(3)),
                   y20: ward_screen(HEADERS[20], banner.saved_banner(20))}
        self.assertEqual(self.scan_through(list_screen, screens), "scan_done")
        self.assertEqual(sorted(wards.load_info()), [3, 20])
        gone = sorted(set(wards._read(paths.WARD_INFO)) - {3, 20})
        self.assertEqual(self.mine_json(), {str(n): {"gone": True} for n in gone})
        self.assertIn("Removed ward #22 (Red Quinque Ward): it is no longer in the Incident list.", self.logged)
        summary = next(line for line in self.logged if line.startswith("Scan done: "))
        self.assertIn(f"removed: {len(gone)} wards no longer in the list", summary)
        # Their pictures stay: the bot can still tell those wards apart.
        self.assertIn(22, wards.load_pictures()[0])

    def test_a_removed_ward_found_again_comes_back(self):
        y3, y22 = self.rows(2)
        self.scan_through(incident_screen([LABELS[3]]), {y3: ward_screen(HEADERS[3], banner.saved_banner(3))})
        self.assertNotIn(22, wards.load_info())
        self.logged.clear()
        self.scan_through(incident_screen([LABELS[3], LABELS[22]]),
                          {y3: ward_screen(HEADERS[3], banner.saved_banner(3)),
                           y22: ward_screen(HEADERS[22], banner.saved_banner(22))})
        self.assertEqual(wards.load_info()[22], {"name": "Red Quinque Ward", "reward": "weapon mods"})
        self.assertIn("Added ward #22: the Red Quinque Ward.", self.logged)
        self.assertEqual(self.mine_json()["22"], {"name": "Red Quinque Ward", "reward": "weapon mods"})

    def test_a_scan_that_does_not_reach_the_end_of_the_list_removes_nothing(self):
        before = wards.load_info()
        (y3,) = self.rows(1)
        with mock.patch.object(scan, "MAX_SCROLLS", 1):  # it gives up scrolling before the list ends
            self.scan_through(incident_screen([LABELS[3]]), {y3: ward_screen(HEADERS[3], banner.saved_banner(3))})
        self.assertEqual(wards.load_info(), before)
        self.assertFalse(any(line.startswith("Removed ward") for line in self.logged))
        self.assertTrue(any(line.startswith("The end of the Incident list was not reached") for line in self.logged))

    def test_a_ward_screen_open_before_the_scan_is_left_for_the_list(self):
        s = scan.Scan(TEMPLATES)
        self.assertEqual(s.scan_ward(ward_screen(HEADERS[3], banner.saved_banner(3)))["tap_at"],
                         wards.BACK_BUTTON)
        self.assertEqual(s.seen, set())


class GameDevice:
    """The game, enough for a scan: the Incident list, and each row's ward
    screen once its Details is tapped; Back returns to the list."""

    def __init__(self, list_screen, ward_screens):
        self.list_screen, self.ward_screens = list_screen, ward_screens
        self.showing, self.taps = list_screen, []
        confirm = TEMPLATES["ward_confirm"]
        for screen in ward_screens.values():  # the ward screen's Confirm button, where the game has it
            screen[1580:1580 + confirm.shape[0], 440:440 + confirm.shape[1]] = confirm

    def screenshot(self):
        return self.showing

    def swipe(self, *args):
        pass

    def tap(self, x, y):
        self.taps.append((x, y))
        if self.showing is self.list_screen and abs(x - scan.DETAILS_X) < 20:
            row = min(self.ward_screens, key=lambda r: abs(r - y))
            if abs(row - y) < 30:
                self.showing = self.ward_screens[row]
        elif abs(x - wards.BACK_BUTTON[0]) < 20 and abs(y - wards.BACK_BUTTON[1]) < 20:
            self.showing = self.list_screen


class ScanLoopTests(ExeFolders):
    def test_the_bot_in_scan_mode_goes_through_the_list_and_stops(self):
        import argparse
        import itertools

        from tgbot import bot
        from tgbot.story import Story
        from tgbot.strike import Strike

        new_label = noise(50, 115, 2)
        list_screen = incident_screen([LABELS[3], new_label, LABELS[20]])
        y3, y24, y20 = ScanTests.rows(3)
        dev = GameDevice(list_screen, {
            y3: ward_screen(HEADERS[3], banner.saved_banner(3)),
            y24: ward_screen(header_for("24"), shining(banner.saved_banner(22))),
            y20: ward_screen(HEADERS[20], shining(banner.saved_banner(3))),
        })
        cfg = bot.load_rules(paths.RULES, "scan")
        args = argparse.Namespace(test=False, runs=0, mode="scan")
        clock = itertools.count(0, 1.0)  # each look at the clock is a second later: cooldowns pass
        with mock.patch.object(bot.time, "time", lambda: next(clock)), mock.patch("builtins.print"):
            reason = bot._loop(args, cfg, dev, cfg["rules"], TEMPLATES, Story(TEMPLATES, cfg["threshold"]),
                               wards.Wards(TEMPLATES, [], "A"), Strike(TEMPLATES), {}, scan.Scan(TEMPLATES))
        self.assertEqual(reason, "scan_done")
        self.assertEqual(sorted(self.saved()), ["20", "24"])
        self.assertIn("Added ward #24: the Red Quinque Ward.", self.logged)
        # Three wards opened, each left with Back, and nothing else tapped (never Confirm).
        back = [t for t in dev.taps if abs(t[0] - wards.BACK_BUTTON[0]) <= 10 and abs(t[1] - wards.BACK_BUTTON[1]) <= 10]
        details = [t for t in dev.taps if abs(t[0] - scan.DETAILS_X) <= 10]
        self.assertEqual((len(back), len(details), len(dev.taps)), (3, 3, 6))


class RemovedFromSourceTests(unittest.TestCase):
    """Run from source, a ward no longer in the game leaves wards.json itself."""

    def test_a_gone_ward_is_taken_out_of_wards_json(self):
        from tgbot import capture_ward
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        shipped = os.path.join(folder, "wards")
        shutil.copytree(SHIPPED_WARDS, shipped)
        use_folders(self, shipped, shipped, folder)
        capture_ward.forget(22)
        with open(paths.WARD_INFO, encoding="utf-8") as f:
            self.assertNotIn("22", json.load(f))
        self.assertNotIn(22, wards.load_info())
        self.assertFalse(os.path.exists(os.path.join(shipped, "captured.json")))


class Label:
    def configure(self, **kw):
        self.text = kw.get("text", getattr(self, "text", ""))


class FollowingApp:
    _track = App._track

    def __init__(self):
        self.now_lbl, self.pill, self.run_queue, self.mode = Label(), mock.Mock(), [], mock.Mock()
        for name in ("reload_wards", "_refresh_subtitle", "_ward_changed", "update_summary"):
            setattr(self, name, mock.Mock())


class AppTests(unittest.TestCase):
    def test_the_cards_follow_what_the_bot_saved(self):
        app = FollowingApp()
        app._track("[12:00:00] Updated ward #20: it is now the Blue Quinque Ward (was the Red Kagune Ward).")
        app._track("[12:00:05] Added ward #24: the Red Quinque Ward.")
        app._track("[12:00:09] Removed ward #18 (Common Front): it is no longer in the Incident list.")
        self.assertEqual([c.args for c in app.reload_wards.call_args_list], [(20,), (24,), (18,)])

    def test_scan_wards_starts_the_bot_in_scan_mode(self):
        app = mock.Mock(running=False, now_lbl=Label())
        app.program.return_value = ["TokyoGhoulBot.exe"]
        App.scan_wards(app)
        app._launch.assert_called_once_with(["TokyoGhoulBot.exe", "--bot", "--control", "--mode", "scan"])
        self.assertEqual((app.run_queue, app.total, app.run_shutdown), ([], 0, False))
        self.assertEqual(app.now_lbl.text, "Scanning the wards")


if __name__ == "__main__":
    unittest.main()
