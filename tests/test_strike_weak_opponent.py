"""Strike fights the Weak opponent.

"Select Strike Opponent" lists three cards, top to bottom: Weak, Equal and
Strong. The boxes below were measured on a 1080x1920 screenshot of that
screen; the rule taps a fixed point, so it must fall in the Weak card, with
room for the tap spread (up to 15 pixels), and outside the other two.
"""
import unittest

from tgbot import bot, paths

WEAK = (147, 593, 933, 880)     # left, top, right, bottom
EQUAL = (147, 910, 933, 1197)
STRONG = (147, 1226, 933, 1515)
SPREAD = 15


def inside(point, box, margin=0):
    x, y = point
    left, top, right, bottom = box
    return left + margin <= x <= right - margin and top + margin <= y <= bottom - margin


class StrikeOpponentTests(unittest.TestCase):
    def setUp(self):
        rules = bot.load_rules(paths.RULES, "strike")["rules"]
        self.rule = next(r for r in rules if r["template"] == "strike_opponent_title")

    def test_taps_the_weak_card(self):
        self.assertTrue(inside(self.rule["tap_at"], WEAK, SPREAD), self.rule["tap_at"])

    def test_never_taps_equal_or_strong(self):
        for box in (EQUAL, STRONG):
            self.assertFalse(inside(self.rule["tap_at"], box), self.rule["tap_at"])

    def test_the_log_names_the_weak_opponent(self):
        self.assertEqual(self.rule["name"], "strike_opponent_weak")


if __name__ == "__main__":
    unittest.main()
