"""Runs done during an Auto-repeat block come from the game's own counter.

In a block the game shows "N/10 ON" above MENU in every battle, and goes
through the results by itself, often before the bot sees them. So the bot
reads N in battle: the runs before it are done (block start + N - 1), and the
results of run N count it. A run is never counted twice, nothing in a block
counts past its 10 runs, and each run is logged once.

Offline: screens are built from the counter and button pictures (cut from
real battles, no player data), the emulator is a fake, nothing is tapped.
"""
import contextlib
import io
import types
import unittest
from unittest import mock

import numpy as np

from tgbot import bot, wards
from tgbot.vision import load_templates

from tests.test_auto_repeat import queue, team_screen

TEMPLATES = load_templates()
COUNTER_AT = (912, 1781)  # top-left of "N/10" in battle


def paste(screen, image, x, y):
    h, w = image.shape[:2]
    screen[y:y + h, x:x + w] = image


def battle(n):
    """A battle in a block: "n/10 ON" above MENU."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    paste(screen, TEMPLATES["battle_menu"], 985 - 90, 1866 - 28)
    paste(screen, TEMPLATES[f"autorepeat_count_{n}"], *COUNTER_AT)
    return screen


def results():
    screen = np.zeros((1920, 1080, 3), np.uint8)
    paste(screen, TEMPLATES["quest_cleared_tap"], 430, 900)
    return screen


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now


def play(w, screens, cleared=0):
    """Run the loop on `screens`, each seen once; returns the log."""
    cfg = bot.load_rules(bot.paths.RULES, "ward")
    rules = [r for r in cfg["rules"] if r["name"] in ("in_battle", "quest_cleared", "autorepeat_summary")]
    shots = list(screens)
    dev = types.SimpleNamespace(tap=lambda x, y: None, screenshot=lambda: shots.pop(0))
    args = types.SimpleNamespace(test=False, runs=None, mode="ward")
    clock, saved = Clock(), dict(bot.state)

    def sleep(seconds):
        clock.now += max(seconds, 5)  # past every cooldown: each screen is a new one
        if not shots:
            bot.state["quit"] = True
    try:
        bot.state.update(quit=False, paused=False)
        with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                mock.patch.object(bot.time, "time", clock.time), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            bot._loop(args, cfg, dev, rules, TEMPLATES, mock.Mock(), w, None, {})
    finally:
        bot.state.clear()
        bot.state.update(saved)
    return out.getvalue()


def counted(log):
    lines = [line for line in log.splitlines() if "Quests cleared this session:" in line]
    return int(lines[-1].rsplit(":", 1)[1]) if lines else 0


def block(ward="23:40"):
    with mock.patch.object(wards, "log"):
        w = queue(ward)
        w.begin_battle(team_screen("on"), cleared=0)
    return w


class CounterTests(unittest.TestCase):
    def test_each_number_reads_as_itself(self):
        w = block()
        for n in range(1, 11):
            with self.subTest(n=n):
                self.assertEqual(w.battle_count(battle(n)), n)
        self.assertIsNone(w.battle_count(results()))

    def test_a_battle_counts_the_runs_before_it(self):
        log = play(block(), [battle(7)])
        self.assertEqual(counted(log), 6)
        self.assertIn("Auto-repeat run 7/10", log)

    def test_results_seen_or_missed_give_the_same_count(self):
        seen = play(block(), [battle(1), results(), battle(2), results(), battle(3), results()])
        missed = play(block(), [battle(1), battle(2), results(), battle(3), results()])
        self.assertEqual(counted(seen), 3)
        self.assertEqual(counted(missed), 3)

    def test_each_run_is_logged_once(self):
        log = play(block(), [battle(4), battle(4), battle(4), results(), battle(5)])
        self.assertEqual(log.count("Auto-repeat run 4/10"), 1)
        self.assertEqual(counted(log), 4)

    def test_nothing_in_a_block_counts_past_its_10_runs(self):
        log = play(block(), [battle(10), results(), results(), results()])
        self.assertEqual(counted(log), 10)

    def test_the_log_says_which_block(self):
        log = play(block("23:40"), [battle(2)])
        self.assertIn("block 1/4", log)

    def test_outside_a_block_the_counter_is_ignored(self):
        with mock.patch.object(wards, "log"):
            w = queue("23:40")
        self.assertEqual(counted(play(w, [battle(7)])), 0)


if __name__ == "__main__":
    unittest.main()
