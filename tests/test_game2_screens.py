"""The game's version 2.0 screens are known by the same rules as before.

Version 2.0 restyled the buttons (the red ones pink, the dark ones white)
and the tab icons. Their new looks are saved next to the old pictures as
"<name>@2.png" (tgbot/vision.py), so every rule, "unless" and "requires"
matches either. The fixtures are strips of real 2.0 screens, placed where
the game shows them (no player data). Offline: nothing is tapped.
"""
import os
import tempfile
import unittest

import cv2
import numpy as np

from tgbot import bot, paths, raid, wards
from tgbot.vision import check, load_templates, looks

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()


def screen(name, top):
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, f"game2_{name}.png"))
    shown[top:top + part.shape[0], :part.shape[1]] = part
    return shown


# (fixture, where it starts, mode, the rule that should act on it)
SCREENS = [
    ("territory_buttons", 1560, "ward", "territory_map"),
    ("territory_buttons", 1560, "scan", "territory_map"),
    ("territory_buttons", 1560, "strike", "territory_strike"),
    ("territory_buttons", 1560, "raid", "territory_raid"),
    ("territory_buttons", 1560, "story", "go_to_story"),
    ("story_tabs", 1700, "ward", "go_to_territory"),
    ("story_tabs", 1700, "strike", "go_to_territory"),
    ("ward_screen", 1000, "ward", "ward_start"),
    ("ward_screen", 1000, "scan", "scan_ward"),
    ("team_autorepeat_off", 1480, "ward", "begin_battle"),
    ("team_autorepeat_on", 1480, "ward", "begin_battle"),
    ("battle_auto_off", 1780, "story", "auto_battle_on"),
    ("battle_auto_on", 1780, "story", "in_battle"),
    ("battle_auto_on", 1780, "ward", "in_battle"),
    ("results_title", 0, "story", "results_wait"),
    ("results_next", 1780, "story", "results_next"),
    ("results_next_centre", 1780, "ward", "results_next"),
    ("results_back", 1780, "strike", "results_back"),
    ("episode", 860, "story", "episode_finished"),
    ("chapter_map_tabs", 320, "story", "chapter_map"),
    ("commence_strike", 1580, "strike", "commence_strike"),
    ("yes", 1200, "strike", "skip_yes"),
    ("rc_cradle", 1400, "strike", "rc_cradle_rewards"),
    ("raid_team", 1580, "raid", "raid_team"),
    ("raid_list", 190, "raid", "raid_list"),
    ("ok", 1700, "raid", "ok_popup"),
    ("close", 1440, "story", "close_popup"),
    ("strike_ward", 1300, "strike", "strike_ward_soul_panel"),
    ("strike_ward_souls_0", 1300, "strike", "strike_ward_soul_panel"),
    ("confirm_soul_recovery", 640, "strike", "confirm_soul_recovery"),
    ("confirm_soul_recovery", 640, "raid", "confirm_soul_recovery"),
]


class ScreenTests(unittest.TestCase):
    def test_each_screen_is_acted_on_by_its_rule(self):
        for name, top, mode, want in SCREENS:
            with self.subTest(screen=name, mode=mode):
                cfg = bot.load_rules(paths.RULES, mode)
                found = bot.match_rule(screen(name, top), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found)
                self.assertEqual(found[1], want)

    def test_auto_reads_as_off_only_when_it_is(self):
        rule = next(r for r in bot.load_rules(paths.RULES, "story")["rules"] if r["name"] == "auto_battle_on")
        self.assertTrue(check(screen("battle_auto_off", 1780), TEMPLATES, rule, 0.9))
        self.assertFalse(check(screen("battle_auto_on", 1780), TEMPLATES, rule, 0.9))

    def test_the_autorepeat_button_reads_on_and_off(self):
        w = wards.Wards(TEMPLATES, ["10:20"], "A", autorepeat=True)
        self.assertEqual(w.autorepeat_state(screen("team_autorepeat_off", 1480)), "off")
        self.assertEqual(w.autorepeat_state(screen("team_autorepeat_on", 1480)), "on")

    def test_every_raid_targets_details_is_found(self):
        r = raid.Raid(TEMPLATES)
        self.assertEqual(len(r._details(screen("raid_list", 190))), 2)


class LooksTests(unittest.TestCase):
    """A picture saved as "<name>@<version>.png" is another look of <name>."""

    def load(self, files):
        with tempfile.TemporaryDirectory() as folder:
            for f, value in files.items():
                os.makedirs(os.path.join(folder, os.path.dirname(f)), exist_ok=True)
                cv2.imwrite(os.path.join(folder, f), np.full((10, 10, 3), value, np.uint8))
            return load_templates(folder)

    def test_the_newest_look_comes_first_and_the_plain_picture_stays_the_image(self):
        t = self.load({"a/x.png": 10, "b/x@2.png": 20, "b/x@2-white.png": 30, "y@2.png": 40})
        self.assertEqual(sorted(t), ["x", "y"])
        self.assertEqual(int(t["x"][0, 0, 0]), 10)
        self.assertEqual([int(i[0, 0, 0]) for i in looks(t, "x")], [20, 30, 10])
        self.assertEqual(int(t["y"][0, 0, 0]), 40)  # a name with only a new look

    def test_two_pictures_of_the_same_look_are_refused(self):
        with self.assertRaises(SystemExit):
            self.load({"a/x@2.png": 1, "b/x@2.png": 2})


if __name__ == "__main__":
    unittest.main()
