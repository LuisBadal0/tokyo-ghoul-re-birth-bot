"""In battle, the bot turns Auto on when it is off, and leaves it alone when on.

The fixtures are the bottom-left buttons of a real battle screen (no player
data): grey "AUTO" when Auto is off, red with "SKILLS ON" above when it is on.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, paths
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def battle_screen(buttons):
    """A 1080x1920 battle screen: the given button strip and the MENU button."""
    templates = load_templates()
    screen = np.zeros((1920, 1080, 3), np.uint8)
    strip = cv2.imread(os.path.join(FIXTURES, buttons))
    screen[1740:1740 + strip.shape[0], 0:strip.shape[1]] = strip
    menu = templates["battle_menu"]
    screen[1840:1840 + menu.shape[0], 890:890 + menu.shape[1]] = menu
    return screen, templates


def first_rule(screen, templates, mode):
    cfg = bot.load_rules(paths.RULES, mode)
    return bot.match_rule(screen, cfg["rules"], templates, cfg["threshold"], {})


class AutoBattleTests(unittest.TestCase):
    def test_auto_off_is_tapped_on_in_every_mode(self):
        screen, templates = battle_screen("battle_buttons_auto_off.png")
        for mode in bot.modes():
            with self.subTest(mode=mode):
                rule, name, (score, x, y) = first_rule(screen, templates, mode)
                self.assertEqual(name, "auto_battle_on")
                self.assertTrue(rule.get("tap", True))
                # The AUTO button is at about (96, 1867).
                self.assertLess(abs(x - 96), 20)
                self.assertLess(abs(y - 1867), 20)

    def test_auto_on_is_left_alone(self):
        screen, templates = battle_screen("battle_buttons_auto_on.png")
        for mode in bot.modes():
            with self.subTest(mode=mode):
                rule, name, _ = first_rule(screen, templates, mode)
                self.assertEqual(name, "in_battle")
                self.assertFalse(rule.get("tap", True))

    def test_auto_on_is_left_alone_while_its_text_shows(self):
        # The red AUTO button blinks its text. With the text showing it looks
        # enough like the grey one (score 0.925) that the bot used to tap it,
        # which turned Auto off for a few seconds several times a battle.
        screen, templates = battle_screen("battle_buttons_auto_on_text.png")
        for mode in bot.modes():
            with self.subTest(mode=mode):
                rule, name, _ = first_rule(screen, templates, mode)
                self.assertEqual(name, "in_battle")
                self.assertFalse(rule.get("tap", True))

    def test_auto_button_outside_a_battle_is_not_tapped(self):
        screen, templates = battle_screen("battle_buttons_auto_off.png")
        screen[1800:, 860:] = 0  # no MENU button: not a battle screen
        for mode in bot.modes():
            with self.subTest(mode=mode):
                self.assertIsNone(first_rule(screen, templates, mode))


if __name__ == "__main__":
    unittest.main()
