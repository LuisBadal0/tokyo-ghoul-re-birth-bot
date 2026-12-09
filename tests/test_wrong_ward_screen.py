"""A queued ward whose screen never reads as that ward (its "Ward #NN" header
no longer looks like the saved one, as after the game restyles it): the bot
stops, instead of going between the Incident list and that screen for ever.

Offline: the screens are built from the shipped pictures, the game is a fake
that opens a ward's screen on Details and goes back on Back, and the bot's
own loop plays it. Nothing is confirmed.
"""
import argparse
import itertools
import unittest
from unittest import mock

from tgbot import banner, bot, paths, wards
from tgbot.common import Finished
from tgbot.story import Story
from tgbot.strike import Strike
from tests.test_auto_wards import HEADERS, LABELS, ExeFolders, GameDevice
from tests.test_capture_ward import TEMPLATES, incident_screen, noise, ward_screen

CONFIRM = (540, 1607)  # the ward screen's Confirm (modes/ward.json)


class PatientGame(GameDevice):
    """Gives up after 200 taps, so a bot that never stops fails the test
    instead of hanging it."""

    def tap(self, x, y):
        if len(self.taps) >= 200:
            raise RuntimeError("the bot was still going after 200 taps")
        super().tap(x, y)


class WrongWardScreenTests(ExeFolders):
    def setUp(self):
        super().setUp()
        self.saved_screens = []
        for target, value in (("tgbot.wards.save_unknown", self.saved_screens.append),
                              ("tgbot.bot.save_unknown", self.saved_screens.append),
                              ("tgbot.wards.time.sleep", None)):
            patch = mock.patch(target, value) if value else mock.patch(target)
            patch.start()
            self.addCleanup(patch.stop)

    def play(self, dev, items):
        cfg = bot.load_rules(paths.RULES, "ward")
        args = argparse.Namespace(test=False, runs=0, mode="ward")
        clock = itertools.count(0, 1.0)  # each look at the clock is a second later: cooldowns pass
        with mock.patch.object(bot.time, "time", lambda: next(clock)), mock.patch.object(bot.time, "sleep"), \
                mock.patch("builtins.print"):
            return bot._loop(args, cfg, dev, cfg["rules"], TEMPLATES, Story(TEMPLATES, cfg["threshold"]),
                             wards.Wards(TEMPLATES, items, "A"), Strike(TEMPLATES), {})

    def test_the_bot_stops_when_the_queued_wards_screen_never_reads_as_it(self):
        y20 = wards.LIST_TOP + 120  # the list's first row, as incident_screen draws it
        restyled = ward_screen(noise(45, 195, 7), banner.saved_banner(20))  # a header no saved one matches
        dev = PatientGame(incident_screen([LABELS[20]]), {y20: restyled})
        self.assertEqual(self.play(dev, ["20:5"]), "stuck")
        self.assertIn("Opened Ward #20 3 times, but its screen reads as no saved ward: the game may show "
                      "the ward's number differently now. Stopping.", self.logged)
        self.assertTrue(self.saved_screens)
        self.assertNotIn(CONFIRM, dev.taps)
        self.assertLessEqual(len(dev.taps), 8)

    def test_another_wards_screen_on_the_way_does_not_stop_the_run(self):
        w = wards.Wards(TEMPLATES, ["20:1"], "A")
        for _ in range(3):  # e.g. a ward screen that was open when the bot started
            self.assertEqual(w.ward_screen(ward_screen(HEADERS[3], banner.saved_banner(3)), 0)["name"],
                             "leave_ward_3")
            played = w.ward_screen(ward_screen(HEADERS[20], banner.saved_banner(20)), 0)
            self.assertNotEqual(played.get("tap_at"), wards.BACK_BUTTON)  # the queued ward: played

    def test_a_ward_that_never_reads_right_stops_the_run(self):
        w = wards.Wards(TEMPLATES, ["20:1"], "A")
        other = ward_screen(HEADERS[23], banner.saved_banner(20))
        w.ward_screen(other, 0)
        w.ward_screen(other, 0)
        with self.assertRaises(Finished) as done:
            w.ward_screen(other, 0)
        self.assertEqual(done.exception.reason, "stuck")
        self.assertIn("Opened Ward #20 3 times, but its screen reads as Ward #23: the game may show the ward's "
                      "number differently now. Stopping.", self.logged)


if __name__ == "__main__":
    unittest.main()
