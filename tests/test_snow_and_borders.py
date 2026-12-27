"""Ward numbers in the game's winter look.

The game moved a list row's small "#NN" up until it touches the row's bright
top border, so the bot read neither, and lets snow fall over a ward's screen,
where a flake on "Ward #NN" hides it for a moment. "Update wards" then passed
over most wards and removed them from the app.

The fixtures are strips of the real screens (no player data). Offline:
nothing is tapped.
"""
import contextlib
import io
import os
import unittest
from unittest import mock

import cv2

from tgbot import glyphs, scan, wards
from tgbot.common import Finished
from tests.test_auto_wards import ExeFolders, FakeDevice
from tests.test_ward_story_new_font import DETAILS, FIXTURES, TEMPLATES, screen

LIST = screen("incident_list_border", 340)  # at the list's end: #22 and #1 small, #15 and #10 big
ROWS = [(676, 22), (909, 1), (1143, 15), (1376, 10)]
SNOW = {ward: screen(f"ward_{ward}_snow", 300) for ward in (10, 15, 20)}
CLEAR_20 = screen("ward_20", 300)


def unreadable(shown, dy):
    """`shown` with the number of the row at `dy` painted over."""
    shown = shown.copy()
    shown[dy - 135:dy - 105, 150:206] = 0
    return shown


class ListTests(unittest.TestCase):
    def test_a_number_touching_the_rows_border_is_read(self):
        rows = [(dy, ward) for dy, ward, _ in wards.list_rows(LIST, DETAILS, {}) if dy > 505]
        self.assertEqual(rows, ROWS)

    def small_rows(self):
        """The number column of five real rows: #4, #20, #17, #14 and #13."""
        shown = LIST * 0
        shown[355:1480, 40:215] = cv2.imread(os.path.join(FIXTURES, "font2_small_ward_numbers.png"))
        return shown

    def test_faint_and_joined_digits_are_read(self):
        # The "0" of #20 looked much like a "3"; the "1" and "7" of #17 ran into each other at the border.
        shown = self.small_rows()
        self.assertEqual([wards.row_number(shown, y) for y in (505, 738, 971, 1204, 1438)], [4, 20, 17, 14, 13])

    def test_a_broken_last_digit_never_leaves_a_shorter_number(self):
        shown = self.small_rows()
        shown[1309:1311, 188:206] = 0  # the "3" of #13 cut in two, each part too low to be a digit
        self.assertIsNone(wards.row_number(shown, 1438))
        with mock.patch.object(glyphs, "_covered", return_value=False):
            self.assertEqual(wards.row_number(shown, 1438), 1)  # what the check is for

    def test_a_number_the_brightness_levels_disagree_on_is_not_read(self):
        for reads, want in (([20, None, None, None, None], 20), ([None, 26, None, None, None], None),
                            ([None, 20, 20, 26, None], None), ([None, None, 20, 20, None], 20)):
            with self.subTest(reads=reads), mock.patch.object(glyphs, "read_number", side_effect=reads):
                self.assertEqual(wards.row_number(LIST, 676), want)

    def test_every_small_number_touching_the_border_is_read(self):
        """"#1" to "#30" drawn with the game's font over the real "#1" row, in
        another weight, size and place than the saved digits."""
        drawn = cv2.imread(os.path.join(FIXTURES, "font2_small_numbers_drawn.png"), cv2.IMREAD_GRAYSCALE)
        row = LIST.copy()
        row[774:795, 175:206] = row[774:795, 160:161]  # the real number wiped
        for n in range(1, 31):
            with self.subTest(ward=n):
                text = drawn[30 * (n - 1):30 * n, :, None] / 255
                shown = row.copy()
                shown[769:799, 150:207] = (shown[769:799, 150:207] * (1 - text) + 255 * text).round()
                self.assertEqual(wards.row_number(shown, 909), n)


class ScanTests(ExeFolders):
    def opened(self, ward):
        s = scan.Scan(TEMPLATES)
        s.opened = {"ward": ward, "label": None}
        return s

    def test_a_number_under_snow_is_read_once_the_flake_is_gone(self):
        s = self.opened(20)
        for _ in range(3):
            self.assertIs(s.scan_ward(SNOW[20]).get("tap"), False)
        change = s.scan_ward(CLEAR_20)
        while change.get("tap") is False:  # reads the banner again
            change = s.scan_ward(CLEAR_20)
        self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.assertEqual((s.seen, s.left), ({20}, []))

    def test_a_number_that_stays_covered_leaves_the_ward_as_it_is(self):
        for ward, shown in SNOW.items():
            with self.subTest(ward=ward):
                s = self.opened(ward)
                for _ in range(wards.MAX_HEADER_WAITS):
                    self.assertIs(s.scan_ward(shown).get("tap"), False)
                self.assertEqual(s.scan_ward(shown)["tap_at"], wards.BACK_BUTTON)
                self.assertEqual(s.left, [f"#{ward} (number not read)"])
        self.assertEqual(self.saved(), {})

    def test_a_number_that_reads_as_another_row_is_read_again(self):
        s = self.opened(2)
        self.assertIs(s.scan_ward(CLEAR_20).get("tap"), False)

    def test_a_screen_that_stays_another_wards_is_left_and_not_opened_again(self):
        s = self.opened(2)
        for _ in range(wards.MAX_HEADER_WAITS):
            s.scan_ward(CLEAR_20)
        self.assertEqual(s.scan_ward(CLEAR_20)["tap_at"], wards.BACK_BUTTON)
        self.assertEqual((s.seen, s.left), ({2}, ["#2 (its screen reads as #20)"]))
        self.assertEqual(self.saved(), {})

    def finish(self, shown):
        s = scan.Scan(TEMPLATES)
        s.seen = {22, 1, 15, 10}
        with self.assertRaises(Finished):
            s.scan_list(FakeDevice(shown))
        return [line for line in self.logged if line.startswith("Removed ward")]

    def test_a_row_that_does_not_read_keeps_every_ward(self):
        self.assertEqual(self.finish(unreadable(LIST, 676)), [])
        self.assertTrue(any(line.startswith("Some rows of the Incident list could not be read")
                            for line in self.logged), self.logged)

    def test_a_row_covered_for_a_moment_does_not_keep_gone_wards(self):
        s = scan.Scan(TEMPLATES)
        s.seen = {22, 1, 15, 10}
        dev = FakeDevice(LIST)
        shots = [unreadable(LIST, 676)]
        dev.screenshot = lambda: shots.pop() if shots else LIST
        with self.assertRaises(Finished):
            s.scan_list(dev)
        self.assertTrue(s.removed)

    def test_wards_gone_from_a_list_read_whole_are_removed(self):
        self.assertTrue(self.finish(LIST))


class HeaderTests(unittest.TestCase):
    def test_a_flake_over_a_digit_never_leaves_a_shorter_number(self):
        for ward in (16, 20):
            clear = screen(f"ward_{ward}", 300)
            for x in range(160, 215, 3):  # from the "#" to past the last digit
                for top in (300, 325, 340):  # reaching the panel's top, or on the number only
                    with self.subTest(ward=ward, x=x, top=top):
                        shown = clear.copy()
                        shown[top:352, x:x + 12] = 255
                        self.assertIn(wards.header_number(shown), (ward, None))


class QueueTests(ExeFolders):
    def test_a_number_that_stays_covered_stops_the_run(self):
        w = wards.Wards(TEMPLATES, ["20:1"], "C")
        left = 0
        with self.assertRaises(Finished) as done:
            for _ in range(5 * wards.MAX_HEADER_WAITS):
                left += w.ward_screen(SNOW[20], 0).get("tap_at") == wards.BACK_BUTTON
        self.assertEqual((done.exception.reason, left), ("stuck", wards.MAX_WRONG_SCREENS - 1))

    def test_after_an_update_a_ward_it_saw_is_played_over_one_it_did_not(self):
        w = wards.Wards(TEMPLATES, ["17:1"], "C")
        w.queue[0]["name"] = "Green Kagune Ward"
        w.scan = scan.Scan(TEMPLATES)
        w.scan.seen = {23}
        names = {17: {"name": "Green Kagune Ward"}, 23: {"name": "Green Kagune Ward"}}
        with mock.patch.object(wards, "game_info", return_value=names):
            w._after_update()
        self.assertEqual(w.queue[0]["ward"], 23)

    def test_a_queued_ward_under_snow_is_waited_for(self):
        with contextlib.redirect_stdout(io.StringIO()):
            w = wards.Wards(TEMPLATES, ["20:1"], "C")
            for _ in range(3):
                self.assertEqual(w.ward_screen(SNOW[20], 0),
                                 {"tap": False, "label": "wait_for_ward_number", "name": "wait_for_ward_number"})
            w.ward_screen(CLEAR_20, 0)
        self.assertEqual((w.wrong_screens, w.header_waits), (0, 0))


if __name__ == "__main__":
    unittest.main()
