"""Ward numbers in the game's new font read whatever their digits are.

The big "#NN" of a list row and the ward screen's "Ward #NN" are drawn in two
weights of the font, and a "5" and a "6" look alike in both. The fixture is the
number column of four real rows (no player data). Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import glyphs, paths, wards

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def glyph(name):
    return cv2.imread(os.path.join(paths.WARD_DIGITS, name + ".png"), cv2.IMREAD_GRAYSCALE)


def number(digits, size):
    """"#`digits`" put together from the saved new-font glyphs of one size."""
    shown = np.zeros((60, 160, 3), np.uint8)
    x = 10
    for char in ["hash", *digits]:
        part = glyph(f"{char}-{size}-font")
        shown[10:10 + part.shape[0], x:x + part.shape[1]] = part[:, :, None]
        x += part.shape[1] + 3
    return shown


class NewFontNumberTests(unittest.TestCase):
    def test_the_real_rows_read_as_their_wards(self):
        column = cv2.imread(os.path.join(FIXTURES, "font2_big_ward_numbers.png"))
        read = [glyphs.read_number(column[y:y + 75, 10:143], wards.digits()) for y in (0, 235, 470, 702)]
        self.assertEqual(read, [5, 21, 3, 6])

    def test_every_ward_number_reads_in_both_sizes(self):
        for size, digits in (("big", "0123456789"), ("header", "01235678")):
            for n in range(1, 30):
                if set(str(n)) <= set(digits):
                    with self.subTest(size=size, n=n):
                        self.assertEqual(glyphs.read_number(number(str(n), size), wards.digits()), n)

    def test_no_saved_glyph_reads_as_another_character(self):
        for name in sorted(os.listdir(paths.WARD_DIGITS)):
            if name.endswith(".png"):
                with self.subTest(glyph=name):
                    char = name.split("-")[0]
                    read = glyphs.classify(glyph(name[:-4]), wards.digits())
                    self.assertEqual(read, glyphs.NAMES.get(char, char))


if __name__ == "__main__":
    unittest.main()
