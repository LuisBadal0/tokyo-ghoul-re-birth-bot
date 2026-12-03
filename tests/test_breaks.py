"""Human-like behaviour: the bot plays at a person's pace as the app's window
sets it. Longer waits after some taps, a break every so many cleared quests
(never in a battle, never after the last quest), taps spread around a
button's centre, and a time limit.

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


def bot_options(settings):
    """The bot's parsed options for the app's settings, as the app starts it."""
    p = mock.patch.object(bot, "run", side_effect=lambda args: captured.append(args) or "quit")
    captured = []
    with p, contextlib.redirect_stdout(io.StringIO()):
        bot.main(["--mode", "story"] + pacing.bot_args(settings))
    return captured[0]


class SettingsTests(unittest.TestCase):
    def test_off_gives_the_bot_no_options(self):
        self.assertEqual(pacing.bot_args(dict(pacing.DEFAULTS, on=False)), [])

    def test_the_defaults(self):
        self.assertEqual(pacing.bot_args({}), ["--pause-chance", "10", "--pause-max", "3",
                                               "--break-every", "12-25", "--break-minutes", "3-10",
                                               "--tap-spread", "6"])

    def test_each_part_can_be_left_out(self):
        args = pacing.bot_args(dict(pacing.DEFAULTS, waits=False, breaks=False, max_hours=3))
        self.assertEqual(args, ["--tap-spread", "6", "--max-hours", "3"])

    def test_numbers_out_of_range_or_not_numbers_are_put_right(self):
        s = pacing.normalise({"pause_chance": 900, "pause_max": "x", "break_every": [30, 5],
                              "break_minutes": "bad", "tap_spread": 99, "max_hours": -2, "on": 1})
        self.assertEqual(s["pause_chance"], 50)
        self.assertEqual(s["pause_max"], 3)
        self.assertEqual(s["break_every"], [5, 30])
        self.assertEqual(s["break_minutes"], [3, 10])
        self.assertEqual(s["tap_spread"], pacing.MAX_TAP_SPREAD)
        self.assertEqual(s["max_hours"], 0)
        self.assertIs(s["on"], True)

    def test_the_bot_accepts_what_the_app_sends(self):
        args = bot_options(dict(pacing.DEFAULTS, max_hours=2))
        self.assertEqual((args.pause_chance, args.pause_max), (10, 3))
        self.assertEqual((args.break_every, args.break_minutes), ((12, 25), (3, 10)))
        self.assertEqual((args.tap_spread, args.max_hours), (6, 2.0))
        self.assertEqual(bot.describe_pace(args),
                         "Human-like: 10% of taps wait up to 3 s longer, a 3-10 minute break every 12-25 "
                         "quests, taps up to 6 px from a button's centre, stop after 2 h.")

    def test_a_range_is_one_or_two_numbers_smallest_first(self):
        self.assertEqual(pacing.parse_range("12-25"), (12, 25))
        self.assertEqual(pacing.parse_range("15"), (15, 15))
        for bad in ("25-12", "0-5", "a-b", "1-2-3", ""):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                pacing.parse_range(bad)


class PacingTests(unittest.TestCase):
    def test_no_options_never_waits_longer_or_breaks(self):
        p = pacing.Pacing(rng=random.Random(1))
        self.assertEqual({p.extra_wait() for _ in range(500)}, {0.0})
        self.assertEqual({p.cleared() for _ in range(500)}, {0.0})
        self.assertFalse(p.time_up())

    def test_breaks_come_as_often_and_last_as_long_as_set(self):
        for seed in range(20):
            p = pacing.Pacing(break_every=(12, 25), break_minutes=(3, 10), rng=random.Random(seed))
            gaps, since = [], 0
            for _ in range(400):
                since += 1
                rest = p.cleared()
                if rest:
                    with self.subTest(seed=seed):
                        self.assertTrue(3 * 60 <= rest <= 10 * 60, rest)
                    gaps.append(since)
                    since = 0
            with self.subTest(seed=seed):
                self.assertTrue(gaps)
                self.assertTrue(all(12 <= g <= 25 for g in gaps), gaps)
                self.assertGreater(len(set(gaps)), 1)  # not the same count every time

    def test_no_break_after_the_last_quest(self):
        p = pacing.Pacing(break_every=(1, 1), break_minutes=(3, 3), rng=random.Random(3))
        self.assertEqual(p.cleared(last=True), 0.0)
        self.assertEqual(p.cleared(), 180.0)

    def test_the_share_of_taps_set_waits_half_a_second_up_to_the_most_set(self):
        p = pacing.Pacing(pause_chance=10, pause_max=3, rng=random.Random(7))
        longer = [e for e in (p.extra_wait() for _ in range(5000)) if e]
        self.assertTrue(400 < len(longer) < 600, len(longer))
        self.assertTrue(all(0.5 <= e <= 3 for e in longer))

    def test_time_up_after_the_hours_set(self):
        clock = [0.0]
        p = pacing.Pacing(max_hours=2, clock=lambda: clock[0])
        clock[0] = 2 * 3600 - 1
        self.assertFalse(p.time_up())
        clock[0] = 2 * 3600
        self.assertTrue(p.time_up())


class LoopTests(unittest.TestCase):
    """The bot's loop on a fake emulator showing one button that clears a quest each tap."""

    def run_loop(self, loops, runs=None, **options):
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
        args = types.SimpleNamespace(test=False, runs=runs, mode="story", **options)
        saved = dict(bot.state)
        out = io.StringIO()
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    mock.patch.object(bot.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.object(bot.random, "uniform", return_value=0.0), \
                    contextlib.redirect_stdout(out):
                reason = bot._loop(args, cfg, dev, rules, {"button": picture(60, 40)}, mock.Mock(), None, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return dev.taps, waits, out.getvalue(), reason

    def test_after_the_quests_set_it_rests_without_tapping_then_plays_on(self):
        taps, waits, out, _ = self.run_loop(200, break_every=(2, 2), break_minutes=(3, 3))
        # Two quests (a tap and the usual 1 s wait each), three minutes'
        # break in 1 s steps, then a third quest.
        self.assertEqual(waits[:181], [1.0] * 181)
        self.assertIn("Taking a break: 3 minutes, until about ", out)
        self.assertIn("Break over.", out)
        self.assertEqual(out[:out.index("Taking a break")].count("Quests cleared this session"), 2)
        self.assertIn("Quests cleared this session: 3", out[out.index("Break over."):])
        self.assertGreaterEqual(len(taps), 3)

    def test_without_the_options_it_plays_on(self):
        _, waits, out, _ = self.run_loop(20)
        self.assertNotIn("Taking a break", out)
        self.assertEqual(waits, [1.0] * 20)

    def test_no_break_once_the_last_quest_is_cleared(self):
        _, _, out, _ = self.run_loop(20, runs=2, break_every=(2, 2), break_minutes=(3, 3))
        self.assertNotIn("Taking a break", out)

    def test_it_stops_after_the_hours_set_once_a_quest_is_cleared(self):
        # The 1st quest is cleared at 0 s and each takes 1 s more: 0.001 h is
        # 3.6 s, passed at the 5th.
        _, _, out, reason = self.run_loop(100, max_hours=0.001)
        self.assertEqual(reason, "time_limit")
        self.assertIn("Played for 0.001 hours, the limit you set. Stopping.", out)
        self.assertIn("Quests cleared this session: 5", out)
        self.assertNotIn("Quests cleared this session: 6", out)

    def test_taps_land_within_the_spread_set(self):
        for spread in (0, 12):
            with self.subTest(spread=spread):
                with mock.patch.object(bot.random, "randint", side_effect=lambda lo, hi: hi):
                    taps, _, _, _ = self.run_loop(3, tap_spread=spread)
                centre = (530, 920)  # the fake button's centre
                self.assertEqual(taps[0], (centre[0] + spread, centre[1] + spread))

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
    def app(self, human):
        return types.SimpleNamespace(mode=Var("story"), book=Var("re"), story_diff=Var("hard"), human=human,
                                     shutdown=Var(False), program=lambda: ["bot"], _story_runs=lambda: 0)

    def test_start_passes_the_human_like_settings_to_the_bot(self):
        cmd = App._command(self.app(pacing.normalise({"max_hours": 4})))
        self.assertEqual(cmd[cmd.index("--pause-chance"):], pacing.bot_args({"max_hours": 4}))
        self.assertNotIn("--pause-chance", App._command(self.app(pacing.normalise({"on": False}))))

    def test_the_window_says_when_the_bot_is_on_a_break(self):
        a = types.SimpleNamespace(now_lbl=Label("Ward #17 Purple Kagune Ward"), _refresh_subtitle=mock.Mock())
        App._track(a, "[14:00:00] Taking a break: 7 minutes, until about 14:07.")
        self.assertEqual(a.now_lbl.text, "On a break until 14:07")
        App._track(a, "[14:07:00] Break over.")
        self.assertEqual(a.now_lbl.text, "Ward #17 Purple Kagune Ward")


if __name__ == "__main__":
    unittest.main()
