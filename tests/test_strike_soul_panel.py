"""Strike's soul panel, as the game shows it now: a red flame and the souls
left ("x7"; at "x0" also the time until they refill), and no Soul Bonus
flames. Each run uses 5 souls. The bot presses Rematch and lets the game
check the souls: with fewer than 5 it opens "Recover Souls?". With buying on
the bot buys 5 for 1 Kaku Gem and carries on; with it off (or the limit
reached) it answers Close and stops. A ward screen open when the bot starts
is played as it is, keeping its Win Streak.

The fixtures are that part of real screens (no player data): the panel at x0
with its refill timer and at x7, with Win Streak and Rematch. Offline: a fake
device plays back screens and records taps.
"""
import unittest

from tgbot import bot, paths, strike
from tgbot.common import Finished
from tgbot.vision import load_templates

from tests.test_strike_buy_souls import near, play, popup, spent, ward

TEMPLATES = load_templates()


def panel(souls):
    return ward({0: "0_timer", 7: "7_panel"}[souls])


def closes(taps):
    return sum(near(t, strike.RECOVER_CLOSE) for t in taps)


class ScreenTests(unittest.TestCase):
    def test_the_soul_panel_is_the_strike_ward_at_any_count(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        for souls in (0, 7):
            with self.subTest(souls=souls):
                rule, _, _ = bot.match_rule(panel(souls), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertEqual(rule.get("action"), "strike_ward")

    def test_with_souls_it_presses_rematch(self):
        for buy in (False, True):
            with self.subTest(buy=buy):
                self.assertEqual(strike.Strike(TEMPLATES, buy_souls=buy).strike_ward(panel(7))["tap_at"],
                                 strike.REMATCH)

    def test_a_ward_screen_open_at_start_is_played_on(self):
        self.assertEqual(strike.Strike(TEMPLATES).strike_ward(ward(5))["tap_at"], strike.REMATCH)


class LoopTests(unittest.TestCase):
    def test_with_souls_it_plays(self):
        reason, taps, _ = play([panel(7)], hang_up=True)
        self.assertTrue(near(taps[0], strike.REMATCH))
        self.assertEqual(spent(taps), 0)

    def test_buying_off_closes_the_offer_and_stops(self):
        reason, taps, player = play([panel(0), popup("recover_souls"), panel(0)])
        self.assertEqual(reason, "no_souls")
        self.assertEqual(closes(taps), 1)
        self.assertEqual(spent(taps), 0)
        self.assertEqual(player.refills, 0)

    def test_buying_on_buys_5_souls_then_plays_them(self):
        screens = [panel(0), popup("recover_souls"), popup("confirm_soul_recovery"),
                   popup("soul_recovery_complete"), panel(7)]
        reason, taps, player = play(screens, buy=True, max_refills=1, hang_up=True)
        self.assertEqual(spent(taps), 1)
        self.assertEqual(player.refills, 1)
        self.assertTrue(near(taps[-1], strike.REMATCH))  # on with the souls bought

    def test_at_the_limit_it_closes_the_offer_and_stops(self):
        screens = [panel(0), popup("recover_souls"), popup("confirm_soul_recovery"),
                   popup("soul_recovery_complete"), panel(7), panel(0), popup("recover_souls"), panel(0)]
        reason, taps, player = play(screens, buy=True, max_refills=1)
        self.assertEqual(reason, "no_souls")
        self.assertEqual(spent(taps), 1)
        self.assertEqual(closes(taps), 1)


if __name__ == "__main__":
    unittest.main()
