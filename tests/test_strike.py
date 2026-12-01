"""Strike mode opens the x1.4 ATK ward, plays it with the x5 Soul Bonus, and
stops before Rematch when fewer than 5 souls are left, so it never opens the
offer to buy souls with Kaku gems.

The fixtures are parts of real Strike screens with no player data: the
Strike list (title and the four ward rows) and the Soul Bonus panel with its
Rematch button, at x5 souls, at x0 souls, and with only three flames lit.
Offline: a fake device plays back screens and records taps.
"""
import argparse
import os
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import bot, paths, strike
from tgbot.story import Story
from tgbot.common import Finished
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
LIST_TOP, PANEL_TOP = 180, 1300  # where each fixture sits on the 1080x1920 screen
ROW_STEP = 233                   # height of one row in the Strike list


def fixture(name):
    return cv2.imread(os.path.join(FIXTURES, name))


def screen_with(name, top):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = fixture(name)
    screen[top:top + part.shape[0], :part.shape[1]] = part
    return screen


def strike_list(with_x14=True):
    """The Strike list. Without x1.4, the fourth row shows the second row (x1.2)."""
    screen = screen_with("strike_list.png", LIST_TOP)
    if not with_x14:
        y = LIST_TOP + 1100
        screen[y:y + 220] = screen[y - 2 * ROW_STEP:y - 2 * ROW_STEP + 220].copy()
    return screen


def ward_screen(souls="strike_souls_5.png"):
    return screen_with(souls, PANEL_TOP)


class StrikeScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = load_templates()

    def setUp(self):
        self.strike = strike.Strike(self.templates)

    def test_the_x14_ward_is_opened_from_the_list(self):
        change = self.strike.strike_list(strike_list())
        x, y = change["tap_at"]
        # Ward #19's Details button, the fourth row, is at about (822, 1418).
        self.assertEqual(x, strike.DETAILS_X)
        self.assertLess(abs(y - 1418), 15)

    def test_a_list_without_x14_stops_instead_of_opening_the_x12_ward(self):
        with self.assertRaises(Finished) as done:
            self.strike.strike_list(strike_list(with_x14=False))
        self.assertEqual(done.exception.reason, "no_strike_ward")

    def test_with_five_souls_it_presses_rematch(self):
        self.strike.entered = True
        self.assertEqual(self.strike.strike_ward(ward_screen())["tap_at"], strike.REMATCH)

    def test_with_no_souls_it_stops_without_pressing_rematch(self):
        self.strike.entered = True
        screen = ward_screen("strike_souls_0.png")
        self.assertEqual(strike.lit_flames(screen), 5)  # the bonus still shows x5
        with self.assertRaises(Finished) as done:
            self.strike.strike_ward(screen)
        self.assertEqual(done.exception.reason, "no_souls")

    def test_a_lower_bonus_is_raised_to_five_flames(self):
        self.strike.entered = True
        screen = ward_screen("strike_souls_5_bonus_3.png")
        self.assertEqual(strike.lit_flames(screen), 3)
        self.assertEqual(self.strike.strike_ward(screen)["tap_at"], strike.SOUL_RIGHT)

    def test_a_ward_screen_open_at_start_goes_back_to_the_list(self):
        # Only a ward opened from the list is known to be the x1.4 one.
        self.assertEqual(self.strike.strike_ward(ward_screen())["tap_at"], strike.BACK_BUTTON)

    def test_each_screen_hits_its_strike_rule(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        for screen, want in ((strike_list(), "strike_list"), (ward_screen(), "strike_ward")):
            with self.subTest(want=want):
                rule, name, _ = bot.match_rule(screen, cfg["rules"], self.templates, cfg["threshold"], {})
                self.assertEqual(name, want)


class FakeDevice:
    """Plays back screens and records taps; the last screen repeats."""

    def __init__(self, screens):
        self.screens, self.taps = list(screens), []

    def screenshot(self):
        return self.screens.pop(0) if len(self.screens) > 1 else self.screens[0]

    def tap(self, x, y):
        self.taps.append((x, y))


def play(screens):
    """Run the bot loop in Strike mode on `screens`; (stop reason, taps)."""
    templates = load_templates()
    cfg = bot.load_rules(paths.RULES, "strike")
    args = argparse.Namespace(test=False, runs=0, mode="strike")
    dev = FakeDevice(screens)
    with mock.patch.object(bot.time, "sleep"), mock.patch("builtins.print"):
        reason = bot._loop(args, cfg, dev, cfg["rules"], templates,
                           Story(templates, cfg["threshold"]), None, strike.Strike(templates), {})
    return reason, dev.taps


def near(tap, spot, slack=10):
    return abs(tap[0] - spot[0]) <= slack and abs(tap[1] - spot[1]) <= slack


class StrikeLoopTests(unittest.TestCase):
    def test_from_the_list_it_opens_the_ward_and_presses_rematch(self):
        reason, taps = play([strike_list(), ward_screen(), ward_screen("strike_souls_0.png")])
        self.assertEqual(reason, "no_souls")
        self.assertEqual(len(taps), 2)
        self.assertTrue(near(taps[0], (strike.DETAILS_X, 1418), 20))
        self.assertTrue(near(taps[1], strike.REMATCH))

    def test_out_of_souls_never_taps_rematch(self):
        reason, taps = play([strike_list(), ward_screen("strike_souls_0.png")])
        self.assertEqual(reason, "no_souls")
        self.assertFalse(any(near(t, strike.REMATCH, 60) for t in taps))


if __name__ == "__main__":
    unittest.main()
