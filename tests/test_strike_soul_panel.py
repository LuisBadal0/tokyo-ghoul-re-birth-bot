"""Strike out of souls, as the game shows it now: with fewer than 5 souls the
ward's screen drops the Soul Bonus flames and shows a red flame, "x0" and the
time until the souls refill. The bot still knows it is the ward's screen:
with buying off it stops, with buying on it presses Rematch to open the soul
offer (1 Kaku Gem for 5 souls). A ward screen open when the bot starts is
played as it is, keeping its Win Streak.

The fixture is that part of a real screen (no player data): the soul panel
with its refill timer, Win Streak and Rematch. Offline: a fake device plays
back screens and records taps.
"""
import unittest

from tgbot import bot, paths, strike
from tgbot.common import Finished
from tgbot.vision import load_templates

from tests.test_strike_buy_souls import near, play, popup, spent, ward

TEMPLATES = load_templates()


def out_of_souls():
    return ward("0_timer")


class ScreenTests(unittest.TestCase):
    def test_the_out_of_souls_screen_is_the_strike_ward(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        rule, name, _ = bot.match_rule(out_of_souls(), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertEqual(rule.get("action"), "strike_ward")

    def test_with_buying_off_it_stops_without_pressing_rematch(self):
        player = strike.Strike(TEMPLATES)
        with self.assertRaises(Finished) as done:
            player.strike_ward(out_of_souls())
        self.assertEqual(done.exception.reason, "no_souls")

    def test_with_buying_on_rematch_opens_the_soul_offer(self):
        player = strike.Strike(TEMPLATES, buy_souls=True)
        self.assertEqual(player.strike_ward(out_of_souls())["tap_at"], strike.REMATCH)
        self.assertTrue(player.buying)

    def test_a_ward_screen_open_at_start_is_played_on(self):
        player = strike.Strike(TEMPLATES)
        self.assertEqual(player.strike_ward(ward(5))["tap_at"], strike.REMATCH)


class LoopTests(unittest.TestCase):
    def test_buying_off_stops_and_never_taps_rematch(self):
        reason, taps, _ = play([out_of_souls()])
        self.assertEqual(reason, "no_souls")
        self.assertFalse(any(near(t, strike.REMATCH, 60) for t in taps))

    def test_buying_on_buys_5_souls_then_plays_them(self):
        screens = [out_of_souls(), popup("recover_souls"), popup("confirm_soul_recovery"),
                   popup("soul_recovery_complete"), ward(5), out_of_souls()]
        reason, taps, player = play(screens, buy=True, max_refills=1)
        self.assertEqual(spent(taps), 1)
        self.assertEqual(player.refills, 1)
        self.assertEqual(reason, "no_souls")  # the one refill is used up
        self.assertTrue(any(near(t, strike.REMATCH) for t in taps[-2:]))


if __name__ == "__main__":
    unittest.main()
