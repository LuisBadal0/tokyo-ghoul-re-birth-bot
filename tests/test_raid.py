"""Raid mode opens a raid target picked at random in Territory > Raid,
plays it on the difficulty chosen (C, B or A; default C), and when the souls run out stops, or, with buying
on, buys 5 for 1 Kaku Gem (only at that price) and carries on.

The fixtures are parts of real Raid screens with no player data: the Raid
list below the header (targets in wards #18 and #9), the target's screen
from Select Difficulty down with C, B or A selected, and the team
screen's Commence Raid button; the soul offer's popups are Strike's, the
same in a raid. Offline: a fake device plays back screens and
records taps.
"""
import argparse
import itertools
import os
import random
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import bot, paths, raid, strike
from tgbot.common import Finished
from tgbot.story import Story
from tgbot.vision import load_templates

TEMPLATES = load_templates()
FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
LIST_TOP, TARGET_TOP, TEAM_TOP = 180, 1100, 1560  # where each fixture sits on the 1080x1920 screen


def screen_with(name, top):
    screen = np.zeros((1920, 1080, 3), np.uint8)
    part = cv2.imread(os.path.join(FIXTURES, name))
    screen[top:top + part.shape[0], :part.shape[1]] = part
    return screen


def raid_list():
    return screen_with("raid_list.png", LIST_TOP)


def target(difficulty="c"):
    return screen_with(f"raid_target_{difficulty}.png", TARGET_TOP)


def team():
    return screen_with("raid_team.png", TEAM_TOP)


def near(tap, point, within=15):
    return abs(tap[0] - point[0]) <= within and abs(tap[1] - point[1]) <= within


def rule_for(screen, mode="raid"):
    cfg = bot.load_rules(paths.RULES, mode)
    with mock.patch.object(bot.time, "time", lambda: 1e9):
        found = bot.match_rule(screen, cfg["rules"], TEMPLATES, cfg["threshold"], {})
    return found[1] if found else None


class RaidScreenTests(unittest.TestCase):
    def test_each_raid_screen_is_known_by_its_own_rule(self):
        self.assertEqual(rule_for(raid_list()), "raid_list")
        self.assertEqual(rule_for(target("c")), "raid_target")
        self.assertEqual(rule_for(target("b")), "raid_target")
        self.assertEqual(rule_for(target("a")), "raid_target")
        self.assertEqual(rule_for(team()), "raid_team")

    def test_the_strike_list_is_not_taken_for_the_raid_list(self):
        from tests.test_strike import strike_list
        self.assertNotEqual(rule_for(strike_list()), "raid_list")

    def test_every_targets_details_on_screen_is_found(self):
        # Ward #18's Details, the first row, is at about (574, 836); ward #9's at (574, 1295).
        buttons = raid.all_details(raid_list(), TEMPLATES["raid_details"])
        self.assertEqual(len(buttons), 2, buttons)
        self.assertTrue(near(buttons[0], (574, 836)) and near(buttons[1], (574, 1295)), buttons)

    def test_the_target_is_picked_at_random_among_those_on_screen(self):
        opened = set()
        for seed in range(20):
            pick = random.Random(seed).choice
            opened.add(raid.Raid(TEMPLATES, pick=pick).raid_list(raid_list())["tap_at"][1] // 100)
        self.assertEqual(opened, {8, 12})  # both rows, y about 836 and 1295

    def test_the_list_is_scrolled_a_random_distance_once_a_visit(self):
        dev = mock.Mock(adb_input=True)
        r = raid.Raid(TEMPLATES, pick=lambda options: options[-1])  # the longest scroll, the last row
        first = r.raid_list(raid_list(), dev)
        self.assertIs(first["tap"], False)
        dev.swipe.assert_called_once_with(540, 1300, 540, 1300 - raid.MAX_SCROLL, 600)
        self.assertIn("tap_at", r.raid_list(raid_list(), dev))  # then opens a target, no second scroll
        self.assertEqual(dev.swipe.call_count, 1)
        r.raid_target(target("c"))  # a target's screen: the next visit scrolls again
        self.assertIs(r.raid_list(raid_list(), dev)["tap"], False)

    def test_with_mouse_taps_the_list_is_not_scrolled(self):
        dev = mock.Mock(adb_input=False)
        self.assertIn("tap_at", raid.Raid(TEMPLATES).raid_list(raid_list(), dev))
        dev.swipe.assert_not_called()

    def test_an_empty_list_stops(self):
        empty = raid_list()
        empty[LIST_TOP + 250:] = 0  # no rows, only the title and the sort buttons
        with self.assertRaises(Finished) as done:
            raid.Raid(TEMPLATES).raid_list(empty)
        self.assertEqual(done.exception.reason, "no_raid")

    def test_each_difficulty_is_read_as_selected_only_when_it_is(self):
        for shown in "CBA":
            for asked in "CBA":
                with self.subTest(shown=shown, asked=asked):
                    self.assertEqual(raid.selected(target(shown.lower()), asked), shown == asked)

    def test_it_selects_the_chosen_difficulty_before_commencing(self):
        for chosen in "CBA":
            with self.subTest(difficulty=chosen):
                r = raid.Raid(TEMPLATES, difficulty=chosen)
                other = "b" if chosen != "B" else "c"
                change = r.raid_target(target(other))
                self.assertEqual(change["tap_at"], raid.button(chosen))
                self.assertEqual(change["name"], f"select_difficulty_{chosen.lower()}")
                change = r.raid_target(target(chosen.lower()))
                self.assertEqual(change["tap_at"], raid.COMMENCE)
                self.assertIn(f"difficulty {chosen}", change["label"])

    def test_the_default_difficulty_is_c(self):
        self.assertEqual(raid.Raid(TEMPLATES).difficulty, "C")
        with mock.patch.object(bot, "run", side_effect=lambda args: seen.append(args) or "quit"),                 mock.patch("builtins.print"):
            seen = []
            bot.main(["--mode", "raid"])
            bot.main(["--mode", "raid", "--raid-difficulty", "a"])
        self.assertEqual([a.raid_difficulty for a in seen], ["C", "A"])

    def test_it_stops_when_c_will_not_stay_selected(self):
        r = raid.Raid(TEMPLATES)
        with self.assertRaises(Finished) as done:
            for _ in range(raid.MAX_SELECT_TRIES + 1):
                r.raid_target(target("a"))
        self.assertEqual(done.exception.reason, "stuck")


def popup(name):
    return screen_with(f"strike_{name}.png", 640)


def commenced(r):
    """The bot pressed Commence Raid."""
    r.raid_target(target("c"))
    return r


class RaidSoulTests(unittest.TestCase):
    def test_with_buying_off_the_offer_is_closed_and_the_bot_stops(self):
        r = commenced(raid.Raid(TEMPLATES))
        self.assertEqual(r.recover_souls()["tap_at"], strike.RECOVER_CLOSE)
        self.assertEqual(r.confirm_soul_recovery(popup("confirm_soul_recovery"))["tap_at"], strike.CONFIRM_NO)
        with self.assertRaises(Finished) as done:
            r.raid_target(target("c"))
        self.assertEqual(done.exception.reason, "no_raid_souls")

    def test_with_buying_on_it_buys_5_souls_for_1_kaku_gem(self):
        r = commenced(raid.Raid(TEMPLATES, buy_souls=True))
        self.assertEqual(r.recover_souls()["tap_at"], strike.RECOVER_YES)
        self.assertEqual(r.confirm_soul_recovery(popup("confirm_soul_recovery"))["tap_at"], strike.CONFIRM_YES)
        self.assertEqual(r.refills, 1)
        self.assertEqual(r.raid_target(target("c"))["tap_at"], raid.COMMENCE)  # and plays on

    def test_an_offer_the_bot_did_not_open_is_never_accepted(self):
        r = raid.Raid(TEMPLATES, buy_souls=True)  # no Commence Raid pressed
        self.assertEqual(r.recover_souls()["tap_at"], strike.RECOVER_CLOSE)
        self.assertEqual(r.confirm_soul_recovery(popup("confirm_soul_recovery"))["tap_at"], strike.CONFIRM_NO)
        self.assertEqual(r.refills, 0)
        self.assertEqual(r.raid_target(target("c"))["tap_at"], raid.COMMENCE)  # not a reason to stop

    def test_at_another_price_it_does_not_buy_and_stops(self):
        from tests.test_strike_buy_souls import confirm_at_another_price
        r = commenced(raid.Raid(TEMPLATES, buy_souls=True))
        r.recover_souls()
        for _ in range(strike.PRICE_LOOKS - 1):  # the popup may still be fading in
            self.assertIs(r.confirm_soul_recovery(confirm_at_another_price())["tap"], False)
        self.assertEqual(r.confirm_soul_recovery(confirm_at_another_price())["tap_at"], strike.CONFIRM_NO)
        self.assertEqual(r.refills, 0)
        with self.assertRaises(Finished) as done:
            r.raid_target(target("c"))
        self.assertEqual(done.exception.reason, "no_raid_souls")

    def test_it_stops_once_the_refill_limit_is_reached(self):
        r = raid.Raid(TEMPLATES, buy_souls=True, max_refills=2)
        for _ in range(2):
            commenced(r).recover_souls()
            r.confirm_soul_recovery(popup("confirm_soul_recovery"))
        self.assertEqual(r.refills, 2)
        self.assertEqual(commenced(r).recover_souls()["tap_at"], strike.RECOVER_CLOSE)
        with self.assertRaises(Finished) as done:
            r.raid_target(target("c"))
        self.assertEqual(done.exception.reason, "no_raid_souls")


class Game:
    """A fake device: the Raid list, then the target's screen (A selected),
    C once tapped, the team screen after Commence Raid while souls are left
    (one battle each), else the soul offer."""

    adb_input = False  # mouse taps: the list is not scrolled

    def __init__(self, souls=1):
        self.showing, self.taps = raid_list(), []
        self.battles, self.souls, self.bought = 0, souls, 0

    def screenshot(self):
        return self.showing

    def tap(self, x, y):
        self.taps.append((x, y))
        on = self.on
        if on == "list" and near((x, y), (574, 836)):
            self.showing = target("a")
        elif on == "target" and any(near((x, y), raid.button(d)) for d in "CBA"):
            self.showing = target(next(d for d in "cba" if near((x, y), raid.button(d.upper()))))
        elif on == "target" and near((x, y), raid.COMMENCE):
            self.showing = team() if self.souls else popup("recover_souls")
        elif on == "team" and near((x, y), (540, 1630)):  # one battle, then back on the target
            self.battles += 1
            self.souls -= 1
            self.showing = target("c")
        elif on == "offer" and near((x, y), strike.RECOVER_CLOSE):
            self.showing = target("c")
        elif on == "offer" and near((x, y), strike.RECOVER_YES):
            self.showing = popup("confirm_soul_recovery")
        elif on == "confirm_soul_recovery" and near((x, y), strike.CONFIRM_YES):
            self.bought += 1
            self.souls += 5
            self.showing = target("c")

    @property
    def on(self):
        return rule_for(self.showing).replace("raid_", "").replace("recover_souls", "offer")


class RaidLoopTests(unittest.TestCase):
    def play(self, game, r):
        cfg = bot.load_rules(paths.RULES, "raid")
        args = argparse.Namespace(test=False, runs=0, mode="raid", tap_spread=0)
        clock = itertools.count(0, 1.0)  # each look at the clock is a second later: cooldowns pass
        with mock.patch.object(bot.time, "time", lambda: next(clock)), mock.patch.object(bot.time, "sleep"), \
                mock.patch("builtins.print"):
            return bot._loop(args, cfg, game, cfg["rules"], TEMPLATES, Story(TEMPLATES, cfg["threshold"]),
                             None, strike.Strike(TEMPLATES), {}, None, r)

    def test_the_bot_plays_a_raid_on_c_then_stops_without_buying_souls(self):
        game = Game()
        reason = self.play(game, raid.Raid(TEMPLATES, pick=lambda options: options[0]))
        self.assertEqual(reason, "no_raid_souls")
        self.assertEqual(game.battles, 1)
        # Details, C, Commence, team's Commence, Commence again (no souls), Close: nothing else.
        expected = [(574, 836), raid.button("C"), raid.COMMENCE, (540, 1630), raid.COMMENCE, strike.RECOVER_CLOSE]
        self.assertEqual(len(game.taps), len(expected), game.taps)
        for tap, point in zip(game.taps, expected):
            self.assertTrue(near(tap, point), (tap, point))

    def test_with_buying_on_it_buys_souls_up_to_the_limit_and_plays_on(self):
        game = Game(souls=0)
        reason = self.play(game, raid.Raid(TEMPLATES, buy_souls=True, max_refills=1,
                                           pick=lambda options: options[0]))
        self.assertEqual(reason, "no_raid_souls")
        self.assertEqual((game.bought, game.battles), (1, 5))  # 5 souls bought, 5 raids played

    def test_on_difficulty_a_it_commences_without_touching_c(self):
        game = Game()  # the target's screen opens with A selected
        reason = self.play(game, raid.Raid(TEMPLATES, difficulty="A", pick=lambda options: options[0]))
        self.assertEqual((reason, game.battles), ("no_raid_souls", 1))
        self.assertFalse(any(near(tap, raid.button("C")) or near(tap, raid.button("B")) for tap in game.taps))
