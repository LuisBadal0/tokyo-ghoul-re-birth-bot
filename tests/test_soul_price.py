"""The soul offer's price in the smaller text the game came to draw.

"Confirm Soul Recovery" now shows "It will cost 1 Kaku Gem" about 3% smaller,
so the bot took it for another price, answered No and stopped, in Raid and in
Strike. The popup also fades in: its title is known a moment before its price
can be read, so an unread price is looked at again before the answer is No.

The fixtures are strips of the real popup, settled and fading in, placed where
the game shows them (no player data). Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tests.test_raid import target
from tests.test_strike_buy_souls import confirm_at_another_price, near, play, popup, spent, ward
from tests.test_strike_new_font import soul_offer
from tgbot import raid, strike
from tgbot.common import Finished
from tgbot.vision import find, load_templates, looks

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()
PRICES = looks(TEMPLATES, "soul_cost_1_gem")

DIGIT = (538, 548)      # x of the "1" on the settled popup, and its line
LINE = (806, 834)


def screen(*strips):
    shown = np.zeros((1920, 1080, 3), np.uint8)
    for name, top in strips:
        part = cv2.imread(os.path.join(FIXTURES, f"font2_soul_offer_{name}.png"))
        shown[top:top + part.shape[0]] = part
    return shown


def offer():
    return screen(("small_title", 680), ("small_cost", 795), ("buttons", 1165))


def fading():
    return screen(("fading", 680))


def offer_at(price):
    """The popup with its "1" replaced by `price`, the words moved apart to fit."""
    shown = offer()
    top, bottom = LINE
    paper = shown[top:bottom, 300:301].copy()
    before = shown[top:bottom, 384:DIGIT[0]].copy()
    after = shown[top:bottom, DIGIT[1]:700].copy()
    (width, _), _ = cv2.getTextSize(price, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
    number = np.repeat(paper, width + 2, axis=1)
    cv2.putText(number, price, (1, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (35, 35, 35), 2, cv2.LINE_AA)
    line = np.hstack([before, number, after])
    x = 540 - line.shape[1] // 2
    shown[top:bottom, 300:780] = paper
    shown[top:bottom, x:x + line.shape[1]] = line
    return shown


def raider(**options):
    player = raid.Raid(TEMPLATES, buy_souls=True, max_refills=2, **options)
    player.commenced = True  # the bot's own Commence Raid opened the offer
    return player


def striker():
    player = strike.Strike(TEMPLATES, buy_souls=True, max_refills=2)
    player.buying = player.rematched = True
    return player


class SmallerPriceTests(unittest.TestCase):
    def test_it_reads_as_one_gem(self):
        self.assertTrue(strike.costs_one_gem(offer(), PRICES))

    def test_no_other_price_reads_as_one_gem(self):
        for price in [str(n) for n in range(2, 31)] + ["50", "100", "111"]:
            with self.subTest(price=price):
                self.assertFalse(strike.costs_one_gem(offer_at(price), PRICES))

    def test_another_number_in_the_same_place_is_refused(self):
        # The words do not move here: only the number tells the price.
        offers = {"smaller": offer(), "new font": soul_offer(), "old font": popup("confirm_soul_recovery")}
        for name, shown in offers.items():
            self.assertTrue(strike.costs_one_gem(shown, PRICES), name)
            _, x, y = max(filter(None, (find(shown, p, 0.95, strike.COST_REGION) for p in PRICES)))
            x1, x2 = (x - 160 + edge for edge in strike.COST_NUMBER)
            paper = shown[y - 17:y + 15, x1:x1 + 1].copy()
            for digit in ["", *"023456789"]:
                with self.subTest(popup=name, digit=digit):
                    other = shown.copy()
                    number = np.repeat(paper, x2 - x1, axis=1)
                    cv2.putText(number, digit, (6, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (35, 35, 35), 2, cv2.LINE_AA)
                    other[y - 17:y + 15, x1:x2] = number
                    self.assertFalse(strike.costs_one_gem(other, PRICES))

    def test_both_modes_buy(self):
        for player in (raider(), striker()):
            with self.subTest(player=type(player).__name__):
                self.assertEqual(player.confirm_soul_recovery(offer())["tap_at"], strike.CONFIRM_YES)
                self.assertEqual(player.refills, 1)


class FadingInTests(unittest.TestCase):
    def test_a_popup_still_fading_in_is_looked_at_again_then_bought(self):
        for player in (raider(), striker()):
            with self.subTest(player=type(player).__name__):
                self.assertIs(player.confirm_soul_recovery(fading())["tap"], False)
                self.assertEqual(player.refills, 0)
                self.assertEqual(player.confirm_soul_recovery(offer())["tap_at"], strike.CONFIRM_YES)
                self.assertEqual(player.refills, 1)

    def test_another_price_gets_no_after_a_few_looks_and_stops(self):
        for player in (raider(), striker()):
            with self.subTest(player=type(player).__name__):
                answers = [player.confirm_soul_recovery(offer_at("2")) for _ in range(strike.PRICE_LOOKS)]
                self.assertTrue(all(a.get("tap") is False for a in answers[:-1]))
                self.assertEqual(answers[-1]["tap_at"], strike.CONFIRM_NO)
                self.assertEqual(player.refills, 0)
                self.assertIsInstance(player.finish, Finished)

    def test_an_offer_closed_by_hand_while_waiting_is_forgotten(self):
        # Back on the target's screen without buying: a later offer the bot
        # did not open must not be paid for.
        player = raider(difficulty="A")
        player.confirm_soul_recovery(fading())
        player.raid_target(target("c"))  # selects A: no Commence Raid yet
        self.assertEqual(player.confirm_soul_recovery(offer())["tap_at"], strike.CONFIRM_NO)

    def test_the_dimmed_target_screen_does_not_end_the_purchase(self):
        # Between "Recover Souls?" and "Confirm Soul Recovery" the target's
        # screen can show dimmed for a moment.
        player = raider(difficulty="C")
        player.recover_souls()
        player.raid_target((target("c") * 0.4).astype(np.uint8))
        self.assertEqual(player.confirm_soul_recovery(offer())["tap_at"], strike.CONFIRM_YES)

    def test_the_whole_run_waits_buys_and_plays(self):
        # The fade-in frame first, as the live game shows it.
        reason, taps, player = play([ward(0), fading(), offer(), ward(5), ward(0)], buy=True, max_refills=1)
        self.assertEqual(player.refills, 1)
        self.assertEqual(spent(taps), 1)
        self.assertEqual(reason, "no_souls")

    def test_the_whole_run_never_pays_another_price(self):
        reason, taps, _ = play([ward(0)] + [confirm_at_another_price()] * strike.PRICE_LOOKS + [ward(0)],
                               buy=True, max_refills=5)
        self.assertEqual(spent(taps), 0)
        self.assertTrue(near(taps[-1], strike.CONFIRM_NO))
        self.assertEqual(reason, "no_souls")


if __name__ == "__main__":
    unittest.main()
