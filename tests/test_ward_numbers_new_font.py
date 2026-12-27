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
        """The rows where the game shows them, read as the ward queue does."""
        shown = np.zeros((1920, 1080, 3), np.uint8)
        column = cv2.imread(os.path.join(FIXTURES, "font2_big_ward_numbers.png"))
        shown[560:560 + column.shape[0], 85:85 + column.shape[1]] = column
        self.assertEqual([wards.row_number(shown, y) for y in (636, 869, 1102, 1336)], [5, 21, 3, 6])

    def test_every_ward_number_reads_at_every_size(self):
        for size in ("big", "header", "small"):
            for n in range(1, 31):
                with self.subTest(size=size, n=n):
                    self.assertEqual(glyphs.read_number(number(str(n), size), wards.digits()), n)

    def test_a_digit_drawn_a_little_differently_is_never_another(self):
        """A pixel wider, narrower, taller or shorter, or a little softer: it
        may go unread, but it never reads as another digit."""
        for size in ("big", "header", "small"):
            for char in "0123456789":
                saved = glyph(f"{char}-{size}-font")
                h, w = saved.shape
                for dw, dh, blur in ((0, 0, 3), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (1, 1, 3), (-1, -1, 3)):
                    with self.subTest(size=size, char=char, dw=dw, dh=dh, blur=blur):
                        changed = cv2.resize(saved, (w + dw, h + dh), interpolation=cv2.INTER_LINEAR)
                        if blur:
                            changed = cv2.GaussianBlur(changed, (blur, blur), 0)
                        changed = ((changed > 127) * 255).astype(np.uint8)
                        self.assertIn(glyphs.classify(changed, wards.digits()), (char, None))


if __name__ == "__main__":
    unittest.main()
