"""Raid plays with the game's new font.

The game came to draw its text in a new typeface, and Raid's labels are in
it: the list's title, the targets' Details buttons, the target screen's
"Select Difficulty" and the team screen's "Commence Raid". The bot knew only
the Raid button in the bottom row, so it tapped Raid again and again and
never opened the list. The victory report ("Raid Target Defeated") is in the
new font too, with a grey Close of its own. The new pictures are saved as
"<name>@2-font.png" next to the old ones (tgbot/vision.py), so either font
matches.

The fixtures are strips of the real screens, placed where the game shows them
(no player data). Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, paths, raid
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()

# (fixture, where it starts on the 1080x1920 screen, the Raid rule that should act)
SCREENS = [
    ("raid_list", 180, "raid_list"),
    ("raid_target", 1080, "raid_target"),
    ("raid_team", 1540, "raid_team"),
]


def screen(name, top):
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, f"font2_{name}.png"))
    shown[top:top + part.shape[0], :part.shape[1]] = part
    return shown


def rule_for(shown):
    cfg = bot.load_rules(paths.RULES, "raid")
    found = bot.match_rule(shown, cfg["rules"], TEMPLATES, cfg["threshold"], {})
    return None if found is None else found[1]


class NewFontRaidScreenTests(unittest.TestCase):
    def test_each_screen_is_acted_on_by_its_own_rule(self):
        for name, top, want in SCREENS:
            with self.subTest(screen=name):
                self.assertEqual(rule_for(screen(name, top)), want)


class NewFontRaidListTests(unittest.TestCase):
    def test_a_targets_details_is_found_and_opened(self):
        change = raid.Raid(TEMPLATES, pick=lambda buttons: buttons[0]).raid_list(screen("raid_list", 180))
        x, y = change["tap_at"]
        self.assertGreater(x, 40)      # inside the list
        self.assertLess(x, 1040)
        self.assertGreater(y, 440)
        self.assertLess(y, 1480)

    def test_the_strike_list_is_not_taken_for_the_raid_list(self):
        strike_screen = screen("strike_list", 200)
        self.assertNotEqual(rule_for(strike_screen), "raid_list")


class NewFontRaidTargetTests(unittest.TestCase):
    def test_c_reads_as_selected_and_commence_raid_is_pressed(self):
        shown = screen("raid_target", 1080)
        self.assertTrue(raid.selected(shown, "C"))
        change = raid.Raid(TEMPLATES, difficulty="C").raid_target(shown)
        self.assertEqual(tuple(change["tap_at"]), raid.COMMENCE)


class NewFontRaidTeamTests(unittest.TestCase):
    def test_commence_raid_is_tapped_where_it_is(self):
        cfg = bot.load_rules(paths.RULES, "raid")
        found = bot.match_rule(screen("raid_team", 1540), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertIsNotNone(found)
        rule, name, (score, x, y) = found
        self.assertEqual(name, "raid_team")
        self.assertTrue(rule.get("tap", True))
        self.assertGreater(x, 300)     # the pink button
        self.assertLess(x, 780)
        self.assertGreater(y, 1560)
        self.assertLess(y, 1700)


class NewFontRaidDefeatTests(unittest.TestCase):
    """When a raid brings the target's HP to 0 the game reports it with a
    grey Close that is no look of close_popup: without its own rule the bot
    kept tapping the dimmed RESULTS under it and stopped."""

    def test_the_defeat_report_is_closed(self):
        cfg = bot.load_rules(paths.RULES, "raid")
        found = bot.match_rule(screen("raid_defeat", 180), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertIsNotNone(found)
        rule, name, _ = found
        self.assertEqual(name, "raid_defeated")
        self.assertEqual(tuple(rule["tap_at"]), (540, 1615))

    def test_it_does_not_fire_on_the_raid_list(self):
        cfg = bot.load_rules(paths.RULES, "raid")
        found = bot.match_rule(screen("raid_list", 180), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertEqual(found[1], "raid_list")


if __name__ == "__main__":
    unittest.main()
