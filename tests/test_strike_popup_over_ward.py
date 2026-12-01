"""While a popup covers the Strike ward's screen (or is still fading in),
the bot waits for it instead of reading the dimmed soul panel.

The dimmed panel reads as "not x5 souls", which used to stop the run (or,
with buying on, press Rematch again under the popup) right after souls were
bought. The fixture is the soul panel dimmed by the "Soul Recovery Complete"
popup in a real game (no player data). Offline: nothing is tapped.
"""
import os
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import strike
from tgbot.common import Finished
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def ward_screen(name):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, name))
    screen[1300:1300 + part.shape[0], :part.shape[1]] = part
    return screen


class PopupOverWardTests(unittest.TestCase):
    def setUp(self):
        self.strike = strike.Strike(load_templates())
        self.strike.entered = True

    def test_a_dimmed_ward_screen_is_waited_on_not_read(self):
        change = self.strike.strike_ward(ward_screen("strike_souls_5_dimmed.png"))  # must not stop the run
        self.assertIs(change.get("tap"), False)

    def test_a_popup_that_never_goes_away_stops_the_bot_as_stuck(self):
        screen = ward_screen("strike_souls_5_dimmed.png")
        with mock.patch.object(strike, "save_unknown") as saved, mock.patch("builtins.print"):
            for _ in range(strike.MAX_WAITS):
                self.strike.strike_ward(screen)
            with self.assertRaises(Finished) as done:
                self.strike.strike_ward(screen)
        self.assertEqual(done.exception.reason, "stuck")
        saved.assert_called_once()

    def test_the_wait_count_starts_over_once_the_popup_is_gone(self):
        dim, clear = ward_screen("strike_souls_5_dimmed.png"), ward_screen("strike_souls_5.png")
        for _ in range(3):
            for _ in range(strike.MAX_WAITS):
                self.strike.strike_ward(dim)
            self.strike.strike_ward(clear)  # no Finished: each popup gets its own minute

    def test_the_same_screen_undimmed_still_plays(self):
        self.assertEqual(self.strike.strike_ward(ward_screen("strike_souls_5.png"))["tap_at"], strike.REMATCH)


if __name__ == "__main__":
    unittest.main()
