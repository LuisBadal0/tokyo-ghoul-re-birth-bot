"""When a Strike run fills the Rc Cradle, the results show an "Rc Cradle
Rewards" popup. The bot closes it, instead of tapping the results' empty
spot under it until it gives up as stuck.

The fixture is that popup from a real run (the items won, no player data).
Offline: screens are built from it, nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, paths
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
CLOSE = (540, 1604)  # the popup's Close button


def rewards_screen(fixture="strike_rc_cradle_rewards.png"):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    popup = cv2.imread(os.path.join(FIXTURES, fixture))
    screen[230:230 + popup.shape[0], :popup.shape[1]] = popup
    return screen


class RcCradleRewardsTests(unittest.TestCase):
    def test_the_rewards_popup_is_closed_in_every_mode(self):
        # The popup comes with an "Rc Cradle Rewards" title after a run, and
        # without one when the ward's screen opens with more rewards waiting.
        templates = load_templates()
        for fixture in ("strike_rc_cradle_rewards.png", "strike_rc_cradle_rewards_untitled.png"):
          screen = rewards_screen(fixture)
          for mode in bot.modes():
            with self.subTest(mode=mode, popup=fixture):
                cfg = bot.load_rules(paths.RULES, mode)
                matched = bot.match_rule(screen, cfg["rules"], templates, cfg["threshold"], {})
                self.assertIsNotNone(matched, "no rule knows the Rc Cradle Rewards popup")
                rule, name, _ = matched
                self.assertEqual(name, "rc_cradle_rewards")
                self.assertEqual(tuple(rule["tap_at"]), CLOSE)


if __name__ == "__main__":
    unittest.main()
