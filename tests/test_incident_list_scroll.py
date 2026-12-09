"""Scrolling the Incident list: a scroll that does not move it (adb busy for
a moment: the swipe is lost without an error) is not the end of the list.

Offline: the list is built from the shipped labels and the emulator is a fake
that scrolls it one row per swipe, except the swipes it is told to lose.
"""
import os
import unittest
from unittest import mock

from tgbot import scan, wards
from tgbot.common import Finished
from tgbot.vision import load_numbered
from tests.test_auto_wards import ExeFolders
from tests.test_capture_ward import SHIPPED_WARDS, TEMPLATES, incident_screen

LABELS = load_numbered(os.path.join(SHIPPED_WARDS, "labels"))
ON_SCREEN = 5  # rows the list shows at once


class ScrollingList:
    """The Incident list of `order` (ward numbers), ON_SCREEN rows at a time.
    A swipe up moves it one row on, except the swipes in `lost` (counted
    from 1); a swipe down (to the top) brings it back to the first row."""

    def __init__(self, order, lost=()):
        self.order, self.lost = order, set(lost)
        self.top = self.swipes = 0

    def screenshot(self):
        return incident_screen([LABELS[n] for n in self.order[self.top:self.top + ON_SCREEN]])

    def swipe(self, x1, y1, x2, y2, ms=600):
        if y2 > y1:
            self.top = 0
            return
        self.swipes += 1
        if self.swipes not in self.lost:
            self.top = min(self.top + 1, max(0, len(self.order) - ON_SCREEN))


class LostScrollTests(ExeFolders):
    def setUp(self):
        super().setUp()
        for module in (scan, wards):
            patch = mock.patch.object(module.time, "sleep")
            patch.start()
            self.addCleanup(patch.stop)
        self.order = sorted(wards.load_info())  # every ward has an active incident
        self.assertGreater(len(self.order), ON_SCREEN + 2)

    def test_a_scan_carries_on_down_the_list_after_a_lost_scroll(self):
        s = scan.Scan(TEMPLATES)
        s.seen.update(self.order[:ON_SCREEN])  # the first screen's wards are read
        dev = ScrollingList(self.order, lost={1})
        tap = s.scan_list(dev)  # no Finished: the list goes on
        self.assertEqual(tap["label"], f"scan_open_ward_{self.order[ON_SCREEN]}")
        self.assertFalse(any(line.startswith("Removed ward") for line in self.logged))
        self.assertEqual(wards.load_info().keys(), set(self.order))

    def test_the_real_end_of_the_list_still_ends_the_scan(self):
        s = scan.Scan(TEMPLATES)
        s.seen.update(self.order[:-1])
        listed = self.order[:-1]  # the last ward is no longer in the list
        name = wards.load_info()[self.order[-1]]["name"]
        with self.assertRaises(Finished):
            s.scan_list(ScrollingList(listed, lost={1}))
        self.assertIn(f"Removed ward #{self.order[-1]} ({name}): it is no longer in the Incident list.", self.logged)
        self.assertNotIn(self.order[-1], wards.load_info())

    def test_a_queued_ward_further_down_is_found_after_a_lost_scroll(self):
        target = self.order[ON_SCREEN + 1]
        labels, _ = wards.load_pictures()
        found = wards.find_ward(ScrollingList(self.order, lost={1}), target, TEMPLATES["incident_details"], labels)
        self.assertIsNotNone(found, f"ward #{target} was taken as not in the list")

    def test_a_ward_not_in_the_list_is_still_not_found(self):
        labels, _ = wards.load_pictures()
        listed = [n for n in self.order if n != self.order[-1]]
        self.assertIsNone(wards.find_ward(ScrollingList(listed), self.order[-1], TEMPLATES["incident_details"],
                                          labels))


if __name__ == "__main__":
    unittest.main()
