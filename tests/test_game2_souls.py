"""Strike and Raid on the game's version 2.0 screens.

Version 2.0 draws the Strike ward's soul panel black (it was grey), and
Rematch or Commence Raid with too few souls opens "Confirm Soul Recovery"
straight away, without "Recover Souls?" first. The fixtures are strips of
real 2.0 screens (no player data; the Kaku Gem balance is painted over).
Offline: a fake device plays back screens.
"""
import argparse
import itertools
import unittest
from unittest import mock

from tgbot import bot, paths, raid, strike
from tgbot.common import Finished
from tgbot.story import Story
from tgbot.vision import load_templates
from tests.test_raid import target
from tests.test_strike_buy_souls import near, play, screen_with, spent

TEMPLATES = load_templates()


def ward(name="game2_strike_ward"):
    return screen_with(name + ".png", 1300)


def souls_0():
    return ward("game2_strike_ward_souls_0")


def confirm():
    return screen_with("game2_confirm_soul_recovery.png", 640)


class SoulPanelTests(unittest.TestCase):
    def setUp(self):
        self.strike = strike.Strike(TEMPLATES)
        self.strike.entered = True

    def test_the_ward_screen_is_played_not_waited_on(self):
        self.assertFalse(strike.dimmed(ward()))
        self.assertEqual(self.strike.strike_ward(ward())["tap_at"], strike.REMATCH)

    def test_a_popup_over_the_ward_screen_is_waited_on(self):
        self.assertTrue(strike.dimmed(ward("game2_strike_ward_dimmed")))
        self.assertIs(self.strike.strike_ward(ward("game2_strike_ward_dimmed")).get("tap"), False)

    def test_the_confirm_popup_is_read_as_1_kaku_gem(self):
        self.assertTrue(strike.costs_one_gem(confirm(), TEMPLATES["soul_cost_1_gem"]))


class StrikeListTests(unittest.TestCase):
    def test_the_highest_bonus_is_opened_even_in_the_top_row(self):
        # Version 2.0 shows the list higher: the first row's bonus line is at y 530.
        best = strike.bonus_row(screen_with("game2_strike_list.png", 380), TEMPLATES)
        self.assertIsNotNone(best)
        multiplier, y = best
        self.assertEqual(multiplier, "1.4")
        self.assertLess(abs(y - 636), 15)  # Ward #19's Details button


class StrikeOfferTests(unittest.TestCase):
    def test_with_buying_off_rematch_into_confirm_says_no_and_stops(self):
        reason, taps, _ = play([souls_0(), confirm(), souls_0()])
        self.assertEqual(reason, "no_souls")
        self.assertEqual(spent(taps), 0)
        self.assertEqual(len(taps), 2, taps)
        self.assertTrue(near(taps[0], strike.REMATCH))
        self.assertTrue(near(taps[1], strike.CONFIRM_NO))

    def test_with_buying_on_rematch_into_confirm_buys_then_stops_at_the_limit(self):
        game = Game()
        reason, player = play_game(game, buy=True, max_refills=1)
        self.assertEqual(reason, "no_souls")
        self.assertEqual(player.refills, 1)
        self.assertEqual(game.bought, 1)
        self.assertEqual(game.battles, 1)  # the 5 souls bought are played

    def test_with_buying_off_the_game_is_stopped_at_the_first_offer(self):
        game = Game()
        reason, player = play_game(game)
        self.assertEqual(reason, "no_souls")
        self.assertEqual((game.bought, game.battles), (0, 0))


class Game:
    """The Strike ward's screen at 0 souls. Rematch opens "Confirm Soul
    Recovery" (as since version 2.0); Yes buys 5 souls, No closes it. With 5
    souls Rematch plays one battle, which uses them."""

    def __init__(self):
        self.souls, self.bought, self.battles, self.taps = 0, 0, 0, []
        self.showing = souls_0()

    def screenshot(self):
        return self.showing

    def tap(self, x, y):
        self.taps.append((x, y))
        if self.showing is self._confirm:
            if near((x, y), strike.CONFIRM_YES):
                self.bought += 1
                self.souls += 5
            self.showing = ward() if self.souls >= 5 else souls_0()
        elif near((x, y), strike.REMATCH):
            if self.souls >= 5:
                self.battles += 1
                self.souls -= 5
                self.showing = souls_0()
            else:
                self.showing = self._confirm = confirm()

    _confirm = None


def play_game(game, buy=False, max_refills=0):
    """Run the bot loop on `game` in Strike mode; (stop reason, the Strike player)."""
    cfg = bot.load_rules(paths.RULES, "strike")
    args = argparse.Namespace(test=False, runs=0, mode="strike", tap_spread=0)
    player = strike.Strike(TEMPLATES, buy, max_refills)
    player.entered = True
    clock = itertools.count(0, 1.0)  # each look at the clock is a second later: cooldowns pass
    with mock.patch.object(bot.time, "time", lambda: next(clock)), mock.patch.object(bot.time, "sleep"), \
            mock.patch("builtins.print"):
        reason = bot._loop(args, cfg, game, cfg["rules"], TEMPLATES, Story(TEMPLATES, cfg["threshold"]),
                           None, player, {})
    return reason, player


class RaidOfferTests(unittest.TestCase):
    def test_with_buying_off_commence_into_confirm_says_no_and_stops(self):
        r = raid.Raid(TEMPLATES)
        self.assertEqual(r.raid_target(target("c"))["tap_at"], raid.COMMENCE)
        self.assertEqual(r.confirm_soul_recovery(confirm())["tap_at"], strike.CONFIRM_NO)
        with self.assertRaises(Finished) as done:
            r.raid_target(target("c"))
        self.assertEqual(done.exception.reason, "no_raid_souls")

    def test_with_buying_on_commence_into_confirm_buys(self):
        r = raid.Raid(TEMPLATES, buy_souls=True, max_refills=1)
        r.raid_target(target("c"))
        self.assertEqual(r.confirm_soul_recovery(confirm())["tap_at"], strike.CONFIRM_YES)
        self.assertEqual(r.refills, 1)

    def test_a_confirm_the_bot_did_not_open_is_never_accepted(self):
        r = raid.Raid(TEMPLATES, buy_souls=True, max_refills=1)
        self.assertEqual(r.confirm_soul_recovery(confirm())["tap_at"], strike.CONFIRM_NO)
        self.assertEqual(r.refills, 0)


if __name__ == "__main__":
    unittest.main()
