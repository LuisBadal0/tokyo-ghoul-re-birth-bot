"""A ward queue where a ward is skipped (no active incident, or no longer in
the game): the session's last quest is still known as the last one, so no
break comes right before the bot stops, and the log's total counts only what
is played.

Offline: the Incident list and the emulator are fakes, the clock is a fake,
and nothing is tapped.
"""
import contextlib
import io
import types
import unittest
from unittest import mock

from tgbot import bot, wards
from tgbot.vision import load_templates
from tests.test_faster_reading import Button, picture

WARD_ARGS = types.SimpleNamespace(runs=0, mode="ward")


class SkippedWardTests(unittest.TestCase):
    def setUp(self):
        self.logged = []
        self.missing = {20}  # wards with no active incident
        patches = [mock.patch.object(wards, "log", self.logged.append),
                   mock.patch.object(wards, "find_ward",
                                     side_effect=lambda dev, ward, *a: None if ward in self.missing
                                     else (795, 600 + ward))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def queue(self, *items):
        return wards.Wards(load_templates(), list(items), "A")

    def test_the_last_quest_is_known_when_an_earlier_ward_is_skipped(self):
        w = self.queue("20:2", "3:3")
        self.assertEqual(w.open_ward(mock.Mock(), cleared=0), {"tap": False})  # #20 skipped
        self.assertEqual(w.target["ward"], 3)
        self.assertFalse(bot._last_quest(WARD_ARGS, w, 2))
        self.assertTrue(bot._last_quest(WARD_ARGS, w, 3))

    def test_the_total_counts_only_the_wards_played(self):
        w = self.queue("20:2", "3:3")
        w.open_ward(mock.Mock(), cleared=0)
        w.cleared(3, 0)
        self.assertEqual(self.logged[-1], "Ward #3 Blue Quinque Ward: 3/3 runs done · 3/3 in total")

    def test_a_ward_cut_short_counts_the_runs_it_played(self):
        w = self.queue("20:5", "3:3")
        self.missing = set()
        w.open_ward(mock.Mock(), cleared=0)          # #20 is played twice,
        self.missing = {20}
        w.open_ward(mock.Mock(), cleared=2)          # then its incident ends
        self.assertEqual(w.target["ward"], 3)
        self.assertFalse(bot._last_quest(WARD_ARGS, w, 4))
        self.assertTrue(bot._last_quest(WARD_ARGS, w, 5))
        w.cleared(5, 0)
        self.assertTrue(self.logged[-1].endswith("3/3 runs done · 5/5 in total"), self.logged[-1])

    def test_a_ward_no_longer_in_the_game_is_left_out_before_it_comes_up(self):
        w = self.queue("3:3", "20:2")
        w.open_ward(mock.Mock(), cleared=0)
        w.queue[1]["gone"] = True  # what updating every ward marks when no ward has its name
        self.assertTrue(bot._last_quest(WARD_ARGS, w, 3))
        w.cleared(3, 0)
        self.assertTrue(self.logged[-1].endswith("· 3/3 in total"), self.logged[-1])

    def test_a_full_queue_counts_every_run(self):
        self.missing = set()
        w = self.queue("20:2", "3:3")
        w.open_ward(mock.Mock(), cleared=0)
        self.assertFalse(bot._last_quest(WARD_ARGS, w, 2))
        w.cleared(2, 0)
        self.assertTrue(self.logged[-1].endswith("2/2 runs done · 2/5 in total"), self.logged[-1])
        w.ward_screen(None, cleared=2)  # #20 is done: the bot moves on to #3
        self.assertEqual(w.target["ward"], 3)
        self.assertFalse(bot._last_quest(WARD_ARGS, w, 4))
        self.assertTrue(bot._last_quest(WARD_ARGS, w, 5))


class LastQuestLoopTests(unittest.TestCase):
    """The bot's loop on a fake emulator showing one button that clears a
    quest each tap. The queue is #20 x2 and #3 x3, and #20 has no active
    incident, so #3's 3rd run is the session's last quest."""

    def run_loop(self, **options):
        w = wards.Wards(load_templates(), ["20:2", "3:3"], "A")
        with mock.patch.object(wards, "find_ward", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            w.open_ward(mock.Mock(), cleared=0)
        dev, waits, clock = Button(), [], [1000.0]

        def sleep(seconds):
            waits.append(seconds)
            clock[0] += seconds
            if len(waits) >= 5:
                bot.state["quit"] = True

        cfg = {"interval": 1.0, "poll_interval": 0.2, "threshold": 0.9}
        rules = [{"name": "button", "template": "button", "cooldown": 0,
                  "starts_quest": True, "counts_as_clear": True}]
        args = types.SimpleNamespace(test=False, runs=0, mode="ward", **options)
        saved, out = dict(bot.state), io.StringIO()
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    mock.patch.object(bot.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.object(bot.random, "uniform", return_value=0.0), \
                    contextlib.redirect_stdout(out):
                reason = bot._loop(args, cfg, dev, rules, {"button": picture(60, 40)}, mock.Mock(), w, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return out.getvalue(), reason

    def test_no_break_after_the_last_quest(self):
        out, _ = self.run_loop(break_every=(3, 3), break_minutes=(3, 3))  # a break is due after 3 quests
        self.assertIn("Quests cleared this session: 3", out)
        self.assertNotIn("Taking a break", out)

    def test_the_time_limit_does_not_stop_the_last_quest(self):
        # Quests are cleared at 0, 1 and 2 s: 0.0005 h (1.8 s) is passed at the 3rd.
        out, reason = self.run_loop(max_hours=0.0005)
        self.assertIn("Quests cleared this session: 3", out)
        self.assertNotIn("the limit you set", out)
        self.assertNotEqual(reason, "time_limit")


if __name__ == "__main__":
    unittest.main()
