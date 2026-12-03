"""Breaks: with "Take breaks" on (bot --breaks) the bot plays at a person's
pace. It now and then waits a little longer after a tap, and takes a 3-10
minute break every 12-25 cleared quests, never in a battle and never after
the last quest.

Offline: the emulator is a fake, the clock is a fake, and nothing is tapped.
"""
import contextlib
import io
import random
import types
import unittest
from unittest import mock

from tgbot import bot, pacing
from tgbot.app import App
from tests.test_faster_reading import Button, picture


class PacingTests(unittest.TestCase):
    def test_off_never_waits_longer_or_breaks(self):
        p = pacing.Pacing(False, random.Random(1))
        self.assertEqual({p.extra_wait() for _ in range(500)}, {0.0})
        self.assertEqual({p.cleared() for _ in range(500)}, {0.0})

    def test_a_break_of_3_to_10_minutes_every_12_to_25_quests(self):
        for seed in range(20):
            p = pacing.Pacing(True, random.Random(seed))
            gaps, since = [], 0
            for _ in range(400):
                since += 1
                rest = p.cleared()
                if rest:
                    with self.subTest(seed=seed):
                        self.assertGreaterEqual(rest, 3 * 60)
                        self.assertLessEqual(rest, 10 * 60)
                    gaps.append(since)
                    since = 0
            with self.subTest(seed=seed):
                self.assertTrue(gaps)
                self.assertTrue(all(12 <= g <= 25 for g in gaps), gaps)
                self.assertGreater(len(set(gaps)), 1)  # not the same count every time

    def test_no_break_after_the_last_quest(self):
        p = pacing.Pacing(True, random.Random(3))
        p.until_break = 1
        self.assertEqual(p.cleared(last=True), 0.0)

    def test_about_one_tap_in_ten_waits_half_a_second_to_two_and_a_half_more(self):
        p = pacing.Pacing(True, random.Random(7))
        extra = [p.extra_wait() for _ in range(5000)]
        longer = [e for e in extra if e]
        self.assertTrue(400 < len(longer) < 600, len(longer))
        self.assertTrue(all(0.5 <= e <= 2.5 for e in longer))


class LoopTests(unittest.TestCase):
    """The bot's loop on a fake emulator showing one button that clears a quest each tap."""

    def run_loop(self, loops, runs=None, breaks=True):
        dev, waits = Button(), []
        clock = [1000.0]

        def sleep(seconds):
            waits.append(seconds)
            clock[0] += seconds
            if len(waits) >= loops:
                bot.state["quit"] = True

        cfg = {"interval": 1.0, "poll_interval": 0.2, "threshold": 0.9}
        rules = [{"name": "button", "template": "button", "cooldown": 0,
                  "starts_quest": True, "counts_as_clear": True}]
        args = types.SimpleNamespace(test=False, runs=runs, mode="story", breaks=breaks)
        saved = dict(bot.state)
        out = io.StringIO()
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    mock.patch.object(bot.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.object(bot.random, "uniform", return_value=0.0), \
                    mock.patch.object(pacing, "CLEARS_BETWEEN", (2, 2)), \
                    mock.patch.object(pacing, "BREAK_MINUTES", (3, 3)), \
                    mock.patch.object(pacing, "HESITATE_CHANCE", 0), \
                    contextlib.redirect_stdout(out):
                bot._loop(args, cfg, dev, rules, {"button": picture(60, 40)}, mock.Mock(), None, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return dev.taps, waits, out.getvalue()

    def test_after_the_quests_it_rests_without_tapping_then_plays_on(self):
        taps, waits, out = self.run_loop(200)
        # Two quests (a tap and the usual 1 s wait each), three minutes'
        # break in 1 s steps, then a third quest.
        self.assertEqual(waits[:1], [1.0])
        self.assertEqual(waits[1:181], [1.0] * 180)
        self.assertIn("Taking a break: 3 minutes, until about ", out)
        self.assertIn("Break over.", out)
        before = out.index("Taking a break")
        self.assertEqual(out[:before].count("Quests cleared this session"), 2)
        self.assertIn("Quests cleared this session: 3", out[out.index("Break over."):])
        self.assertGreaterEqual(len(taps), 3)

    def test_no_break_with_breaks_off(self):
        _, waits, out = self.run_loop(20, breaks=False)
        self.assertNotIn("Taking a break", out)
        self.assertEqual(waits, [1.0] * 20)

    def test_no_break_once_the_last_quest_is_cleared(self):
        _, _, out = self.run_loop(20, runs=2)
        self.assertNotIn("Taking a break", out)

    def test_pausing_during_a_break_holds_its_clock_and_f10_ends_it(self):
        saved = dict(bot.state)
        calls = []

        def sleep(seconds):
            calls.append(seconds)
            bot.state["paused"] = len(calls) < 3   # paused for the first two seconds
            if len(calls) == 6:
                bot.state["quit"] = True            # F10

        try:
            bot.state.update(quit=False, paused=True)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                bot.take_break(10)
        finally:
            bot.state.clear()
            bot.state.update(saved)
        self.assertEqual(len(calls), 6)  # quit before the 10 s were up
        self.assertNotIn("Break over.", out.getvalue())


class Label:
    def __init__(self, text=""):
        self.text = text

    def configure(self, text):
        self.text = text

    def cget(self, _):
        return self.text


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class AppTests(unittest.TestCase):
    def app(self, breaks):
        a = types.SimpleNamespace(mode=Var("story"), book=Var("re"), story_diff=Var("hard"), breaks=Var(breaks),
                                  shutdown=Var(False), program=lambda: ["bot"], _story_runs=lambda: 0)
        return a

    def test_take_breaks_starts_the_bot_with_breaks(self):
        self.assertIn("--breaks", App._command(self.app(True)))
        self.assertNotIn("--breaks", App._command(self.app(False)))

    def test_the_window_says_when_the_bot_is_on_a_break(self):
        a = types.SimpleNamespace(now_lbl=Label("Ward #17 Purple Kagune Ward"), _refresh_subtitle=mock.Mock())
        App._track(a, "[14:00:00] Taking a break: 7 minutes, until about 14:07.")
        self.assertEqual(a.now_lbl.text, "On a break until 14:07")
        App._track(a, "[14:07:00] Break over.")
        self.assertEqual(a.now_lbl.text, "Ward #17 Purple Kagune Ward")


if __name__ == "__main__":
    unittest.main()
