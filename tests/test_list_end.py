"""The end of the Incident list, told by its scrollbar.

Scrolling down, the scan and the ward queue took the list to have ended once
two drags in a row left the same rows on screen. When the game lets two drags
go by (busy, or the list still settling), that is not the end: an update of
every ward then removed ward #15, the last row, without ever seeing it.

The game's version 2.0 list has a scrollbar: its thumb reaches the bottom of
its track only at the list's end. The fixtures are the 2.0 list one drag
before its end (#1, #20, #18, #11) and at its end (#20, #18, #11, #15), full
width, scrollbar included, no player data. Offline: nothing is tapped.
"""
import unittest
from unittest import mock

import numpy as np

from tgbot import scan, wards
from tgbot.common import Finished
from tests.test_auto_wards import ExeFolders
from tests.test_game2_wards import DETAILS, TEMPLATES, fixture, list_screen


def shown(name):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = fixture(f"incident_list_{name}")
    screen[340:340 + part.shape[0], :part.shape[1]] = part
    return screen


NEAR_END, BOTTOM = shown("near_end"), shown("bottom")


class SlowList:
    """The list one drag before its end. The game lets the first `ignored`
    drags down go by; the next one reaches the end."""

    def __init__(self, ignored):
        self.ignored, self.drags = ignored, 0

    def screenshot(self):
        return BOTTOM if self.drags > self.ignored else NEAR_END

    def swipe(self, x1, y1, x2, y2, *args):
        if y2 < y1:  # a drag down the list (scrolling back to the top is left out here)
            self.drags += 1


class ScrollbarTests(unittest.TestCase):
    def test_the_scrollbar_tells_the_end(self):
        self.assertIs(wards.list_at_end(BOTTOM), True)
        self.assertIs(wards.list_at_end(NEAR_END), False)
        self.assertIsNone(wards.list_at_end(list_screen("top")))  # no scrollbar in that strip: not known


class ScanTests(ExeFolders):
    def scan(self):
        s = scan.Scan(TEMPLATES)
        s.seen = {1, 20, 18, 11}
        return s

    def test_drags_the_game_let_go_by_do_not_end_the_list(self):
        s = self.scan()
        tap = s.scan_list(SlowList(ignored=3))
        self.assertEqual(tap, {"tap_at": (scan.DETAILS_X, 1376), "label": "scan_open_ward_15"})

    def test_a_list_that_never_moves_on_removes_no_ward(self):
        s = self.scan()
        with self.assertRaises(Finished):
            s.scan_list(SlowList(ignored=99))
        self.assertFalse(any(line.startswith("Removed ward") for line in self.logged), self.logged)
        self.assertTrue(any(line.startswith("The end of the Incident list was not reached") for line in self.logged))

    def test_at_the_end_the_wards_not_listed_are_removed(self):
        s = self.scan()
        s.seen.add(15)
        with self.assertRaises(Finished):
            s.scan_list(SlowList(ignored=0))
        self.assertIn("Removed ward #2 (Gold Ward): it is no longer in the Incident list.", self.logged)


class QueueTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch("time.sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_queued_ward_below_drags_the_game_let_go_by_is_found(self):
        self.assertEqual(wards.find_ward(SlowList(ignored=3), 15, DETAILS, {}), (795, 1376))

    def test_a_ward_not_in_the_list_is_not_found_at_its_end(self):
        self.assertIsNone(wards.find_ward(SlowList(ignored=0), 5, DETAILS, {}))


if __name__ == "__main__":
    unittest.main()
