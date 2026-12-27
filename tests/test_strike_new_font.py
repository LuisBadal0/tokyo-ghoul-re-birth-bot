"""Strike plays through the game's new font.

The game came to draw its text in a new typeface (bolder titles, condensed
capitals on the results), and the bot stopped knowing the Strike list, the
team screen's Commence Strike, the opponent title, the Yes to face the
opponent, the battle's MENU, the results' RESULTS, NEXT and BACK, and
the RC Cradle rewards. The battle's AUTO button is also in the new font,
so the grey label of its off state is saved too: with it, the bot taps
Auto back on when a battle starts with it off. The new pictures are
saved as "<name>@2-font.png" next to the old ones (tgbot/vision.py), so
either font matches.

The fixtures are strips of the real screens, placed where the game shows them
(no player data). Offline: nothing is tapped.
"""
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, paths, strike
from tgbot.common import Finished
from tgbot.vision import load_templates

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()

LIST_TOP = 200     # where the Strike list strip starts
ROW_STEP = 233     # one row of the list to the next
ROW3_LINE = 995    # centre of the third row's bonus line (x1.1)
DETAILS_X = 822


def screen(name, top):
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, f"font2_{name}.png"))
    shown[top:top + part.shape[0], :part.shape[1]] = part
    return shown


# (fixture, where it starts, the Strike rule that should act on it)
SCREENS = [
    ("strike_list", LIST_TOP, "strike_list"),
    ("commence_strike", 1580, "commence_strike"),
    ("strike_opponent", 490, "strike_opponent_weak"),
    ("yes", 1200, "skip_yes"),
    ("battle", 1780, "in_battle"),
    ("results_title", 0, "results_wait"),
    ("results_next", 1790, "results_next"),
    ("rc_cradle", 1440, "rc_cradle_rewards"),
    ("results_back", 1790, "results_back"),
]


def list_with_unknown_bonus():
    """The list with the third row's x1.1 line also on the first row, its
    last digit wiped: a bonus whose number the bot has no picture of yet."""
    shown = screen("strike_list", LIST_TOP)
    row3 = ROW3_LINE - 25  # top of the third row's bonus band
    row1 = row3 - 2 * ROW_STEP
    shown[row1:row1 + 60] = shown[row3:row3 + 60].copy()
    band = shown[row1 + 8:row1 + 42, 250:450].reshape(-1, 3)
    shown[row1 + 8:row1 + 42, 970:990] = np.median(band, axis=0).astype(np.uint8)
    return shown


class NewFontScreenTests(unittest.TestCase):
    def test_each_screen_is_acted_on_by_its_rule(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        for name, top, want in SCREENS:
            with self.subTest(screen=name):
                found = bot.match_rule(screen(name, top), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found, f"{name}: no rule acts")
                self.assertEqual(found[1], want)


class NewFontBonusTests(unittest.TestCase):
    def test_the_x11_ward_is_opened_from_the_list(self):
        change = strike.Strike(TEMPLATES).strike_list(screen("strike_list", LIST_TOP))
        self.assertIn("x1.1", change["label"])
        x, y = change["tap_at"]
        self.assertEqual(x, DETAILS_X)
        self.assertAlmostEqual(y, ROW3_LINE + strike.DETAILS_BELOW_BONUS, delta=6)

    def test_a_bonus_with_a_number_not_yet_seen_beats_x11(self):
        change = strike.Strike(TEMPLATES).strike_list(list_with_unknown_bonus())
        _, y = change["tap_at"]
        self.assertAlmostEqual(y, ROW3_LINE - 2 * ROW_STEP + strike.DETAILS_BELOW_BONUS, delta=6)

    def test_the_x14_ward_is_opened_from_the_list(self):
        change = strike.Strike(TEMPLATES).strike_list(screen("strike_list_x14", LIST_TOP))
        self.assertIn("x1.4", change["label"])
        _, y = change["tap_at"]
        self.assertAlmostEqual(y, ROW3_LINE - 2 * ROW_STEP + strike.DETAILS_BELOW_BONUS, delta=6)

    def test_x14_beats_a_number_not_yet_seen_and_x11(self):
        """The first row shows the unread number, the second x1.4, the third x1.1."""
        shown = list_with_unknown_bonus()
        x14 = screen("strike_list_x14", LIST_TOP)
        row1 = ROW3_LINE - 25 - 2 * ROW_STEP
        shown[row1 + ROW_STEP:row1 + ROW_STEP + 60] = x14[row1:row1 + 60]
        self.assertEqual([m for m, _ in sorted(strike.bonus_lines(shown, TEMPLATES), key=lambda line: line[1])],
                         ["1.3", "1.4", "1.1"])
        _, y = strike.Strike(TEMPLATES).strike_list(shown)["tap_at"]
        self.assertAlmostEqual(y, ROW3_LINE - ROW_STEP + strike.DETAILS_BELOW_BONUS, delta=6)


class TealRowsTests(unittest.TestCase):
    """The game redrew the Strike rows in a lighter teal with a pattern behind
    the bonus line. The list shows x1.2 on rows 2 and 4; the event's header
    covers row 1's line."""

    ROW2_LINE, ROW4_LINE = 762, 1229

    def lines(self, shown):
        return sorted(strike.bonus_lines(shown, TEMPLATES), key=lambda line: line[1])

    def list_with(self, name, source_line):
        """The teal list with row 4's line text replaced by the one of the list
        `name`: its yellow pixels on the teal row, as the game would draw it."""
        shown = screen("strike_list_x12_teal", LIST_TOP)
        source = screen(name, LIST_TOP)[source_line - 17:source_line + 17, 440:990].astype(float)
        plain = screen("strike_list_x12_teal", LIST_TOP)[
            self.ROW4_LINE - ROW_STEP - 17:self.ROW4_LINE - ROW_STEP + 17, 440:990].astype(float)
        ink = np.clip(source[:, :, 2:] / 210, 0, 1)  # the dark row has no red, the text a lot
        text = np.array([20, 235, 225], float)
        shown[self.ROW4_LINE - 17:self.ROW4_LINE + 17, 440:990] = (plain * (1 - ink) + text * ink).astype(np.uint8)
        return shown

    def test_both_x12_lines_are_read(self):
        lines = self.lines(screen("strike_list_x12_teal", LIST_TOP))
        self.assertEqual([m for m, _ in lines], ["1.2", "1.2"])
        self.assertAlmostEqual(lines[0][1], self.ROW2_LINE, delta=6)
        self.assertAlmostEqual(lines[1][1], self.ROW4_LINE, delta=6)

    def test_an_x12_ward_is_opened(self):
        change = strike.Strike(TEMPLATES).strike_list(screen("strike_list_x12_teal", LIST_TOP))
        self.assertIn("x1.2", change["label"])
        self.assertEqual(change["tap_at"][0], DETAILS_X)
        self.assertAlmostEqual(change["tap_at"][1], self.ROW2_LINE + strike.DETAILS_BELOW_BONUS, delta=6)

    def test_x14_and_x11_are_read_on_the_teal_rows(self):
        for name, line, want in (("strike_list_x14", ROW3_LINE - 2 * ROW_STEP, "1.4"),
                                 ("strike_list", ROW3_LINE, "1.1")):
            with self.subTest(want=want):
                self.assertEqual([m for m, _ in self.lines(self.list_with(name, line))], ["1.2", want])

    def test_a_3_is_not_read_as_x12(self):
        """No x1.3 line has been seen: this draws the game's own 3 (from row
        4's "53%") over row 2's last digit, wherever it could sit."""
        plain = screen("strike_list_x12_teal", LIST_TOP)
        three = plain[1319:1343, 607:625].astype(float)
        ink = np.clip((235 - three[:, :, 2:]) / 200, 0, 1)  # black on white
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                with self.subTest(dx=dx, dy=dy):
                    shown = plain.copy()
                    shown[745:780, 969:990] = plain[745 + ROW_STEP:780 + ROW_STEP, 969:990]
                    top, left = 750 + dy, 969 + dx
                    spot = shown[top:top + 24, left:left + 18]
                    spot[:] = (spot * (1 - ink) + np.array([20, 235, 225], float) * ink).astype(np.uint8)
                    self.assertEqual([m for m, _ in self.lines(shown)], ["1.3", "1.2"])

    def test_x14_is_read_when_its_letters_sit_a_little_differently(self):
        """Only the last digit comes from the real x1.4 line: the letters
        before it are the x1.2 line's, placed a fraction of a pixel off."""
        for dx in (0, 1):
            with self.subTest(dx=dx):
                shown = screen("strike_list_x12_teal", LIST_TOP)
                row1 = ROW3_LINE - 2 * ROW_STEP
                four = screen("strike_list_x14", LIST_TOP)[row1 - 17:row1 + 17, 969:991].astype(float)
                ink = np.clip(four[:, :, 2:] / 210, 0, 1)
                spot = shown[self.ROW2_LINE - 17:self.ROW2_LINE + 17, 969 + dx:991 + dx]
                plain = shown[self.ROW2_LINE + ROW_STEP - 17:self.ROW2_LINE + ROW_STEP + 17, 969 + dx:991 + dx]
                spot[:] = (plain * (1 - ink) + np.array([20, 235, 225], float) * ink).astype(np.uint8)
                self.assertEqual([m for m, _ in self.lines(shown)], ["1.4", "1.2"])

    def test_teal_rows_with_no_bonus_stop(self):
        shown = screen("strike_list_x12_teal", LIST_TOP)
        for line in (self.ROW2_LINE, self.ROW4_LINE):
            row3 = self.ROW2_LINE + ROW_STEP
            shown[line - 25:line + 25] = shown[row3 - 25:row3 + 25].copy()
        with self.assertRaises(Finished) as done:
            strike.Strike(TEMPLATES).strike_list(shown)
        self.assertEqual(done.exception.reason, "no_strike_ward")


def soul_offer():
    """"Confirm Soul Recovery" in the new font: its title, its price line and
    its No / Yes buttons, where the game shows them over the ward's screen."""
    shown = np.zeros((1920, 1080, 3), np.uint8)
    for name, top in (("soul_offer_title", 680), ("soul_offer_cost", 795), ("soul_offer_buttons", 1165)):
        part = cv2.imread(os.path.join(FIXTURES, f"font2_{name}.png"))
        shown[top:top + part.shape[0], :part.shape[1]] = part
    return shown


class NewFontAutoOffTests(unittest.TestCase):
    """The battle bar's AUTO button is also in the new font. The button itself
    is the same in every battle, but the battle field shows around its rounded
    edges, so its picture is the inside of the button only: with the edges in
    it, it would match in one arena and not in another."""

    def test_auto_off_in_battle_is_turned_back_on(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        for fixture in ("battle_auto_off", "battle_auto_off2"):
            with self.subTest(fixture=fixture):
                found = bot.match_rule(screen(fixture, 1780), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found)
                self.assertEqual(found[1], "auto_battle_on")
                x, y = found[2][1], found[2][2]
                self.assertLess(x, 220)      # the AUTO button's corner
                self.assertGreater(y, 1800)
                self.assertLess(y, 1910)

    def test_auto_off_is_seen_in_any_arena(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        for floor in (0, 40, 128, 255):
            with self.subTest(floor=floor):
                shown = screen("battle_auto_off", 1780)
                button = shown[1840:1891, 4:186].copy()
                shown[1780:1920, :380] = floor
                shown[1840:1891, 4:186] = button
                found = bot.match_rule(shown, cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found)
                self.assertEqual(found[1], "auto_battle_on")

    def test_auto_on_is_left_alone(self):
        cfg = bot.load_rules(paths.RULES, "strike")
        found = bot.match_rule(screen("battle_auto_on", 1780), cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "in_battle")


class NewFontSoulOfferTests(unittest.TestCase):
    """The soul offer spends a Kaku Gem on Yes. Only its own rule may answer
    it, with the buy-souls setting, the refill limit and the price check:
    never the shared Yes, whose new look matches its Yes button too."""

    def test_the_offer_is_answered_by_its_own_rule(self):
        for mode in ("strike", "raid", "ward", "story"):
            with self.subTest(mode=mode):
                cfg = bot.load_rules(paths.RULES, mode)
                found = bot.match_rule(soul_offer(), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found)
                self.assertEqual(found[1], "confirm_soul_recovery")

    def test_the_shared_yes_never_answers_an_offer_it_cannot_name(self):
        shown = soul_offer()
        shown[680:750] = 0  # a title the bot has no picture of
        for mode in ("strike", "raid", "ward", "story"):
            with self.subTest(mode=mode):
                cfg = bot.load_rules(paths.RULES, mode)
                found = bot.match_rule(shown, cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertNotEqual(found and found[1], "skip_yes")

    def test_the_price_reads_as_one_gem(self):
        self.assertTrue(strike.costs_one_gem(soul_offer(), strike.looks(TEMPLATES, "soul_cost_1_gem")))

    def test_buying_off_answers_no(self):
        s = strike.Strike(TEMPLATES, buy_souls=False)
        s.rematched = True
        self.assertEqual(s.confirm_soul_recovery(soul_offer())["tap_at"], strike.CONFIRM_NO)

    def test_buying_on_answers_yes_once_the_price_is_read(self):
        s = strike.Strike(TEMPLATES, buy_souls=True, max_refills=1)
        s.buying = s.rematched = True
        self.assertEqual(s.confirm_soul_recovery(soul_offer())["tap_at"], strike.CONFIRM_YES)
        self.assertEqual(s.refills, 1)


if __name__ == "__main__":
    unittest.main()
