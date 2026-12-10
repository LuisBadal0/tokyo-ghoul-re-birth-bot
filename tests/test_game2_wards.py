"""The game's version 2.0 Incident list and ward screen.

Version 2.0 shows a ward's number as "#NN" in the corner of a row with the
incident's picture, or as "Ward" over a big "#NN" in a row without one, and
heads the ward screen with "Ward #NN" in a smaller font. The bot reads these
numbers (tgbot/glyphs.py), so the ward queue finds its wards and "Update
wards" opens every row.

The fixtures are strips of real 2.0 screens, placed where the game shows
them: the list (no player data) and the top of five ward screens (header
and banner). Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import scan, wards
from tgbot.common import Finished
from tgbot.vision import load_templates, looks
from tests.test_auto_wards import ExeFolders, FakeDevice

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()
DETAILS = looks(TEMPLATES, "incident_details")


def fixture(name):
    return cv2.imread(os.path.join(FIXTURES, f"game2_{name}.png"))


def list_screen(name):
    """The Incident list as the game showed it: at the top, partly scrolled
    (its first row's "#21" under the list's top edge) or at the end."""
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = fixture(f"incident_list_{name}")
    shown[340:340 + part.shape[0], :part.shape[1]] = part
    return shown


def ward_screen(ward):
    """Ward #`ward`'s screen: its "Ward #NN" header and banner where the game shows them."""
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = fixture(f"ward_{ward}")
    shown[300:300 + part.shape[0], :part.shape[1]] = part
    return shown


TOP = [(505, 10), (738, 23), (971, 22), (1205, 16), (1438, 8)]  # (Details y, ward) on the list's first screen


class ListTests(unittest.TestCase):
    def setUp(self):
        self.labels, self.headers = wards.load_pictures()

    def rows(self, name):
        return [(dy, ward) for dy, ward, _ in wards.list_rows(list_screen(name), DETAILS, self.labels)]

    def test_each_row_reads_as_its_ward_small_or_big(self):
        # #10 yellow on red (highlighted), #23 and #16 small, #22 and #8 big
        self.assertEqual(self.rows("top"), TOP)
        self.assertEqual(self.rows("end"), [(676, 20), (909, 18), (1143, 11), (1376, 15)])

    def test_a_row_whose_number_is_under_the_list_edge_is_no_ward(self):
        self.assertEqual(wards.visible_wards(list_screen("middle"), DETAILS, self.labels),
                         {13: (795, 701), 17: (795, 934), 6: (795, 1168), 1: (795, 1401)})

    def test_a_queued_ward_is_found_in_the_list(self):
        dev = FakeDevice(list_screen("top"))
        dev.swipe = lambda *a: None
        self.assertEqual(wards.find_ward(dev, 22, DETAILS, self.labels), (795, 971))

    def test_the_ward_screen_reads_as_its_ward(self):
        for ward in (6, 8, 10, 16, 17, 22, 23):
            with self.subTest(ward=ward):
                self.assertEqual(wards.ward_on_screen(ward_screen(ward), self.headers), ward)


class ScanTests(ExeFolders):
    def test_update_wards_opens_every_row_and_learns_what_each_ward_is_now(self):
        s = scan.Scan(TEMPLATES)
        dev = FakeDevice(list_screen("top"))
        screens = {dy: ward_screen(ward) for dy, ward in TOP}
        opened = []
        for _ in range(30):
            try:
                tap = s.scan_list(dev)
            except Finished as done:
                self.assertEqual(done.reason, "scan_done")
                break
            opened.append(tap["tap_at"])
            screen = screens[tap["tap_at"][1]]
            change = s.scan_ward(screen)
            while change.get("tap") is False:  # reads the banner again
                change = s.scan_ward(screen)
            self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        else:
            self.fail("the scan never finished")

        self.assertEqual(opened, [(scan.DETAILS_X, dy) for dy, _ in TOP])
        self.assertEqual(self.saved(), {"8": {"name": "Growth Ward", "reward": "character upgrades"},
                                        "10": {"name": "Purple Quinque Ward", "reward": "weapon mods"},
                                        "16": {"name": "Red Quinque Ward", "reward": "weapon mods"},
                                        "22": {"name": "Common Front", "reward": ""},
                                        "23": {"name": "Blue Quinque Ward", "reward": "weapon mods"}})
        self.assertIn("Added ward #10: the Purple Quinque Ward.", self.logged)
        self.assertIn("Updated ward #23: it is now the Blue Quinque Ward (was the Yellow Quinque Ward).",
                      self.logged)
        # The wards it added are found again by their number, in the list and on their screen.
        info = wards.load_info()
        self.assertEqual({n: info[n]["name"] for n in (8, 10, 16)},
                         {8: "Growth Ward", 10: "Purple Quinque Ward", 16: "Red Quinque Ward"})
        w = wards.Wards(TEMPLATES, ["16:1"], "C")
        self.assertEqual(wards.ward_on_screen(ward_screen(16), w.headers), 16)


if __name__ == "__main__":
    unittest.main()
