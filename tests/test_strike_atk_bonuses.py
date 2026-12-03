"""Strike's ATK bonuses run from x1.1 to x1.4 ("Multiplies the ATK of ghoul
allies by 1.1"). The bot opens the ward with the highest. It knows the 1.1,
1.2 and 1.4 lines by their pictures; a bonus line ending in any other digit
is taken as x1.3, the one there is no picture of yet, between x1.4 and x1.2.

The fixture is the Strike list below the header (no player data), with the
x1.1 line on ward #5, the third row. Offline: screens are built from it.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import strike
from tgbot.vision import load_templates

from tests.test_strike import LIST_TOP, ROW_STEP, strike_list

TEMPLATES = load_templates()
FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def list_with_x11():
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, "strike_list_x1_1.png"))
    screen[LIST_TOP:LIST_TOP + part.shape[0]] = part
    return screen


def unknown_digit(screen, row_top):
    """Mirror the last digit of the bonus line in the row starting at
    `row_top`: a digit the bot has no picture of, as a 1.3 line would be."""
    y = row_top + 16  # the line's last digit is at about x 972-990
    screen[y:y + 34, 972:990] = screen[y:y + 34, 972:990][:, ::-1].copy()
    return screen


def row(n):
    """Top of row n (1-4) of the Strike list."""
    return LIST_TOP + 1100 - (4 - n) * ROW_STEP


class AtkBonusTests(unittest.TestCase):
    def test_the_x11_ward_is_opened_when_nothing_is_higher(self):
        change = strike.Strike(TEMPLATES).strike_list(list_with_x11())
        x, y = change["tap_at"]
        # Ward #5's Details button, the third row, is at about (822, 1187).
        self.assertEqual(x, strike.DETAILS_X)
        self.assertLess(abs(y - 1187), 15)
        self.assertIn("x1.1", change["label"])

    def test_a_higher_bonus_still_wins(self):
        # A list with x1.2 on row 2 (and no x1.4), and the x1.1 row as row 1.
        screen = strike_list(fourth_row=3)
        screen[row(1):row(1) + 220] = list_with_x11()[row(3):row(3) + 220]
        self.assertIsNotNone(strike.find(screen, TEMPLATES["strike_atk_1_1"], 0.95, strike.LIST_REGION))
        self.assertIn("x1.2", strike.Strike(TEMPLATES).strike_list(screen)["label"])

    def test_the_x11_picture_matches_only_its_own_line(self):
        self.assertIsNotNone(strike.find(list_with_x11(), TEMPLATES["strike_atk_1_1"], 0.95, strike.LIST_REGION))
        self.assertIsNone(strike.find(strike_list(), TEMPLATES["strike_atk_1_1"], 0.95, strike.LIST_REGION))

    def test_a_digit_with_no_picture_is_x13_and_beats_x12(self):
        screen = strike_list(fourth_row=3)          # x1.2 on row 2, no x1.4
        screen[row(1):row(1) + 220] = screen[row(2):row(2) + 220].copy()
        unknown_digit(screen, row(1))               # row 1: "1.2" with its digit changed
        change = strike.Strike(TEMPLATES).strike_list(screen)
        self.assertIn("x1.3", change["label"])
        self.assertLess(abs(change["tap_at"][1] - (row(1) + 140)), 25)

    def test_x14_beats_a_digit_with_no_picture(self):
        screen = strike_list()                      # x1.2 on row 2, x1.4 on row 4
        unknown_digit(screen, row(2))
        self.assertIn("x1.4", strike.Strike(TEMPLATES).strike_list(screen)["label"])


if __name__ == "__main__":
    unittest.main()
