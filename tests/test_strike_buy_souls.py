"""Buying souls with Kaku gems in Strike: only when turned on, only at
1 Kaku Gem, at most --max-refills times; in every other case the soul offer
is closed and nothing is bought, in every mode.

The fixtures are the three popups of a real purchase (no player data):
"Recover Souls?", "Confirm Soul Recovery" (1 Kaku Gem for 5 souls) and
"Soul Recovery Complete". Offline: a fake device plays back screens.
"""
import argparse
import os
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import bot, paths, strike
from tgbot.story import Story
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def screen_with(name, top):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, name))
    screen[top:top + part.shape[0], :part.shape[1]] = part
    return screen


def ward(souls):
    return screen_with(f"strike_souls_{souls}.png", 1300)


def popup(name):
    return screen_with(f"strike_{name}.png", 640)


def confirm_at_another_price():
    """"Confirm Soul Recovery" with the "1" of "1 Kaku Gem" painted over."""
    screen = popup("confirm_soul_recovery")
    screen[800:834, 560:582] = screen[800:834, 395:417].copy()  # plain background from the same line
    return screen


class FakeDevice:
    """Plays back screens and records taps. The last screen repeats, or with
    hang_up=True the device stops answering after it (the bot then stops)."""

    def __init__(self, screens, hang_up=False):
        self.screens, self.taps, self.hang_up = list(screens), [], hang_up

    def screenshot(self):
        if self.hang_up and not self.screens:
            raise RuntimeError("no more screens")
        return self.screens.pop(0) if len(self.screens) > 1 or self.hang_up else self.screens[0]

    def tap(self, x, y):
        self.taps.append((x, y))


class Clock:
    """time.time() that moves on only when the bot sleeps, so rule cooldowns
    pass without waiting."""

    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def play(screens, mode="strike", buy=False, max_refills=0, hang_up=False):
    """Run the bot loop on `screens`; (stop reason, taps, the Strike player)."""
    templates = load_templates()
    cfg = bot.load_rules(paths.RULES, mode)
    args = argparse.Namespace(test=False, runs=0, mode=mode)
    dev = FakeDevice(screens, hang_up)
    player = strike.Strike(templates, buy, max_refills)
    player.entered = True  # as if opened from the Strike list
    clock = Clock()
    with mock.patch.object(bot.time, "sleep", clock.sleep), mock.patch.object(bot.time, "time", clock.time), \
            mock.patch("builtins.print"):
        reason = bot._loop(args, cfg, dev, cfg["rules"], templates, Story(templates, cfg["threshold"]),
                           None, player, {})
    return reason, dev.taps, player


def near(tap, spot, slack=10):
    return abs(tap[0] - spot[0]) <= slack and abs(tap[1] - spot[1]) <= slack


def spent(taps):
    return sum(near(t, strike.CONFIRM_YES) for t in taps)


class SoulOfferRuleTests(unittest.TestCase):
    """The offer's two popups are answered by Strike's rules, ahead of the
    shared Yes and Close rules, in every mode."""

    def test_the_soul_popups_hit_their_own_rules_in_every_mode(self):
        templates = load_templates()
        for mode in bot.modes():
            cfg = bot.load_rules(paths.RULES, mode)
            for screen, want in ((popup("recover_souls"), "recover_souls"),
                                 (popup("confirm_soul_recovery"), "confirm_soul_recovery")):
                with self.subTest(mode=mode, want=want):
                    rule, name, _ = bot.match_rule(screen, cfg["rules"], templates, cfg["threshold"], {})
                    self.assertEqual(name, want)

    def test_with_buying_off_the_offer_is_closed_in_every_mode(self):
        for mode in bot.modes():
            with self.subTest(mode=mode):
                _, taps, _ = play([popup("recover_souls"), popup("confirm_soul_recovery")], mode, hang_up=True)
                self.assertTrue(near(taps[0], strike.RECOVER_CLOSE))
                self.assertTrue(near(taps[1], strike.CONFIRM_NO))
                self.assertEqual(spent(taps), 0)


class BuyingTests(unittest.TestCase):
    def test_buying_off_stops_before_rematch(self):
        reason, taps, _ = play([ward(0)])
        self.assertEqual(reason, "no_souls")
        self.assertEqual(taps, [])

    def test_buying_on_buys_once_then_plays_then_stops_at_the_limit(self):
        screens = [ward(0), popup("recover_souls"), popup("confirm_soul_recovery"),
                   popup("soul_recovery_complete"), ward(5), ward(0)]
        reason, taps, player = play(screens, buy=True, max_refills=1)
        self.assertEqual(reason, "no_souls")
        self.assertEqual(player.refills, 1)
        self.assertEqual(spent(taps), 1)
        self.assertTrue(near(taps[0], strike.REMATCH))       # opens the offer
        self.assertTrue(near(taps[1], strike.RECOVER_YES))
        self.assertTrue(near(taps[2], strike.CONFIRM_YES))   # 1 Kaku Gem spent
        self.assertTrue(near(taps[4], strike.REMATCH))       # plays with the 5 souls bought
        self.assertEqual(len(taps), 5)                      # and stops at the limit

    def test_after_buying_it_waits_for_the_popup_then_plays_the_souls_bought(self):
        # Live, "Soul Recovery Complete" fades in over the ward: for a moment
        # the dimmed soul panel shows with no Close button yet. That frame
        # used to read as "fewer than 5 souls" and stop the run unplayed.
        fading_in = screen_with("strike_souls_5_dimmed.png", 1300)
        screens = [ward(0), popup("recover_souls"), popup("confirm_soul_recovery"), fading_in,
                   popup("soul_recovery_complete"), ward(5), ward(0)]
        reason, taps, player = play(screens, buy=True, max_refills=1)
        self.assertEqual(spent(taps), 1)
        rematches = [t for t in taps if near(t, strike.REMATCH)]
        self.assertEqual(len(rematches), 2)   # one to open the offer, one to play
        self.assertTrue(near(taps[-1], strike.REMATCH))
        self.assertEqual(reason, "no_souls")  # then out of souls at the limit

    def test_no_limit_keeps_buying(self):
        cycle = [ward(0), popup("recover_souls"), popup("confirm_soul_recovery"), popup("soul_recovery_complete")]
        # After three refills, make the fourth offer read another price, so the run ends.
        screens = cycle * 3 + [ward(0), popup("recover_souls"),
                               *[confirm_at_another_price()] * strike.PRICE_LOOKS, ward(0)]
        reason, taps, player = play(screens, buy=True, max_refills=0)
        self.assertEqual(player.refills, 3)
        self.assertEqual(spent(taps), 3)
        self.assertEqual(reason, "no_souls")

    def test_another_price_is_refused_and_stops(self):
        reason, taps, player = play([ward(0), popup("recover_souls"),
                                     *[confirm_at_another_price()] * strike.PRICE_LOOKS, ward(0)],
                                    buy=True, max_refills=5)
        self.assertEqual(reason, "no_souls")
        self.assertEqual(player.refills, 0)
        self.assertEqual(spent(taps), 0)
        self.assertTrue(near(taps[-1], strike.CONFIRM_NO))

    def test_an_offer_the_bot_did_not_open_is_closed_even_with_buying_on(self):
        # e.g. Rematch tapped by hand: only Rematch pressed by the bot to buy counts.
        _, taps, player = play([popup("recover_souls"), popup("confirm_soul_recovery"), ward(5)],
                               buy=True, max_refills=5, hang_up=True)
        self.assertTrue(near(taps[0], strike.RECOVER_CLOSE))
        self.assertTrue(near(taps[1], strike.CONFIRM_NO))
        self.assertEqual(spent(taps), 0)
        self.assertEqual(player.refills, 0)

    def test_the_price_line_reads_one_gem_only_on_the_real_popup(self):
        templates = load_templates()
        self.assertTrue(strike.costs_one_gem(popup("confirm_soul_recovery"), templates["soul_cost_1_gem"]))
        self.assertFalse(strike.costs_one_gem(confirm_at_another_price(), templates["soul_cost_1_gem"]))


if __name__ == "__main__":
    unittest.main()
