"""The Territory map's buttons are found with their larger labels.

The game came to draw the Strike and Incident labels about 8% larger, over
the map, and the saved pictures stopped matching: Strike sat on the map
without tapping Strike, and the ward queue without tapping Incident. The
fixture is the map's bottom bar as the game shows it now (no player data).
Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, paths
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()
TOP = 1560  # where the strip starts on the 1080x1920 screen


def territory_map():
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, "game2_territory_buttons_large.png"))
    shown[TOP:TOP + part.shape[0], :part.shape[1]] = part
    return shown


class LargeLabelTests(unittest.TestCase):
    def act_on(self, mode):
        cfg = bot.load_rules(paths.RULES, mode)
        found = bot.match_rule(territory_map(), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertIsNotNone(found, f"{mode}: no rule acts on the Territory map")
        return found

    def test_strike_taps_the_strike_button(self):
        found = self.act_on("strike")
        self.assertEqual(found[1], "territory_strike")
        _, x, y = found[2]
        # The tap lands on the Strike button, not its neighbours.
        self.assertTrue(540 <= x <= 700 and 1580 <= y <= 1720, (x, y))

    def test_the_ward_queue_and_the_scan_open_incident(self):
        for mode in ("ward", "scan"):
            with self.subTest(mode=mode):
                self.assertEqual(self.act_on(mode)[1], "territory_map")


if __name__ == "__main__":
    unittest.main()
