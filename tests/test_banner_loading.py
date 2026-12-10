"""A ward screen whose banner is still loading.

The game opens a ward's screen before its banner arrives and shows a loading
spinner on black in its place for a moment. The bot must not read that as
the ward's banner: an update of every ward once saved ward #7 as "Event
Ward" from it, as both screenshots showed the spinner.

The spinner is a real one cut from the game (tests/fixtures). Offline:
nothing is tapped.
"""
import os
import unittest
from unittest import mock

import cv2

from tgbot import banner, scan, wards
from tgbot.common import Finished
from tests.test_auto_wards import ExeFolders, FakeDevice
from tests.test_changed_wards import ward_screen as old_ward_screen
from tests.test_game2_wards import TEMPLATES, TOP, list_screen, ward_screen

SPINNER = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "game2_banner_loading.png"))


def loading(screen):
    """The same screen with the spinner where its banner goes."""
    shown = screen.copy()
    x1, y1, x2, y2 = banner.BOX
    shown[y1:y2, x1:x2] = SPINNER
    return shown


class SpinnerTests(unittest.TestCase):
    def test_the_spinner_is_loading_and_no_banner_is(self):
        self.assertTrue(banner.loading(SPINNER))
        for ward in (1, 2, 3, 4, 7, 8, 9, 11, 13, 14, 17, 18, 20, 21, 22, 23):
            with self.subTest(ward=ward):
                self.assertFalse(banner.loading(banner.saved_banner(ward)))
        for name, image in banner.load_events().items():
            with self.subTest(event=name):
                self.assertFalse(banner.loading(image))


class ScanTests(ExeFolders):
    def scan(self, screens):
        """Update every ward on the 2.0 list's first screen. `screens` maps each
        row's Details y to the screenshots its ward screen gives, one per look
        (the last one stays)."""
        s = scan.Scan(TEMPLATES)
        dev = FakeDevice(list_screen("top"))
        for _ in range(30):
            try:
                tap = s.scan_list(dev)
            except Finished as done:
                return done.reason
            shots = list(screens[tap["tap_at"][1]])
            change = s.scan_ward(shots.pop(0) if len(shots) > 1 else shots[0])
            while change.get("tap") is False:  # waits, or reads the banner again
                change = s.scan_ward(shots.pop(0) if len(shots) > 1 else shots[0])
            self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.fail("the scan never finished")

    def test_a_banner_still_loading_is_waited_for(self):
        screens = {dy: [ward_screen(ward)] for dy, ward in TOP}
        screens[738] = [loading(ward_screen(23))] * 3 + [ward_screen(23)]
        self.assertEqual(self.scan(screens), "scan_done")
        self.assertEqual(self.saved()["23"], {"name": "Blue Quinque Ward", "reward": "weapon mods"})
        self.assertFalse(any("Event Ward" in line for line in self.logged), self.logged)

    def test_a_banner_that_never_loads_leaves_the_ward_as_it_is(self):
        screens = {dy: [ward_screen(ward)] for dy, ward in TOP}
        screens[738] = [loading(ward_screen(23))]
        self.assertEqual(self.scan(screens), "scan_done")
        self.assertNotIn("23", self.saved())  # still the Yellow Quinque Ward it was
        self.assertIn("Ward #23's banner did not load: left as it is.", self.logged)
        summary = next(line for line in self.logged if line.startswith("Scan done: "))
        self.assertIn("left as they are: #23 (banner did not load)", summary)
        self.assertNotIn("Removed ward #23", " ".join(self.logged))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.logged = []
        for patch in (mock.patch.object(wards, "log", self.logged.append), mock.patch.object(wards, "save_unknown")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_queued_ward_waits_for_its_banner_then_plays(self):
        w = wards.Wards(TEMPLATES, ["20:1"], "A")
        for _ in range(3):
            self.assertEqual(w.ward_screen(loading(old_ward_screen(20, shows=20)), cleared=0),
                             {"tap": False, "label": "wait_for_ward_20_banner", "name": "wait_for_ward_20_banner"})
        played = w.ward_screen(old_ward_screen(20, shows=20), cleared=0)
        self.assertNotEqual(played.get("tap_at"), wards.BACK_BUTTON)
        self.assertNotIn("read", played.get("label", ""))
        self.assertIsNone(w.scan)
        self.assertEqual(w.changed, [])

    def test_a_banner_that_never_loads_is_played_and_checked_next_time(self):
        w = wards.Wards(TEMPLATES, ["20:2"], "A")
        screen = loading(old_ward_screen(20, shows=20))
        change = w.ward_screen(screen, cleared=0)
        while change.get("label") == "wait_for_ward_20_banner":
            change = w.ward_screen(screen, cleared=0)
        self.assertNotEqual(change.get("tap_at"), wards.BACK_BUTTON)
        self.assertNotIn("read", change.get("label", ""))
        self.assertIsNone(w.scan)
        self.assertIn("Ward #20's banner did not load: playing it as queued; it is checked on its next visit.",
                      self.logged)
        # The next run's screen shows another ward's banner: now it is noticed.
        w.ward_screen(old_ward_screen(20, shows=17), cleared=1)
        changed = w.ward_screen(old_ward_screen(20, shows=17), cleared=1)
        self.assertEqual(changed["tap_at"], wards.BACK_BUTTON)


if __name__ == "__main__":
    unittest.main()
