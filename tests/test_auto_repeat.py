"""Auto-repeat: with --auto-repeat (the app's "Auto-repeat x10") a ward with
10 or more runs left is played 10 at a time by the game's AutoRepeat button;
the rest one by one (40 runs = 4 blocks, 25 = 2 blocks and 5 single runs).

During a block the game goes through the screens by itself: the bot never
touches the button, never leaves the ward, takes no break, and counts the
whole block when the "AutoRepeat Summary" shows.

Offline: screens are built from the button images, the emulator is a fake,
and nothing is tapped.
"""
import contextlib
import io
import types
import unittest
from unittest import mock

import numpy as np

from tgbot import bot, wards
from tgbot.vision import load_templates

TEMPLATES = load_templates()


def paste(screen, image, x, y):
    h, w = image.shape[:2]
    screen[y:y + h, x:x + w] = image


def team_screen(button, toast=False):
    """The team screen: the AutoRepeat button ("on", "off" or None) and Begin Battle."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    if button:
        image = TEMPLATES[f"autorepeat_{button}"]
        h, w = image.shape[:2]
        paste(screen, image, wards.AUTOREPEAT_BUTTON[0] - w // 2, wards.AUTOREPEAT_BUTTON[1] - h // 2)
    paste(screen, TEMPLATES["begin_battle"], 420, 1600)
    if toast:
        paste(screen, TEMPLATES["autorepeat_toast"], 370, 150)
    return screen


def summary_screen(next_at=(540, 1860)):
    """The AutoRepeat Summary. Its first page (points and EXP) has Next on the
    right, about (835, 1862); the second (rewards) has it in the centre."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    paste(screen, TEMPLATES["autorepeat_summary"], 40, 52)
    if next_at:
        image = TEMPLATES["next_red"]
        h, w = image.shape[:2]
        paste(screen, image, next_at[0] - w // 2, next_at[1] - h // 2)
    return screen


def queue(*items, auto=True):
    with mock.patch.object(wards, "log"):
        return wards.Wards(TEMPLATES, list(items), "A", autorepeat=auto)


class ButtonTests(unittest.TestCase):
    def test_the_button_reads_on_or_off_and_nothing_without_it(self):
        w = queue("23:40")
        self.assertEqual(w.autorepeat_state(team_screen("on")), "on")
        self.assertEqual(w.autorepeat_state(team_screen("off")), "off")
        self.assertIsNone(w.autorepeat_state(team_screen(None)))


class BlockTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(wards, "log", side_effect=lambda line: self.logged.append(line))
        self.logged = []
        patch.start()
        self.addCleanup(patch.stop)

    def test_with_10_runs_left_it_turns_the_button_on_then_begins(self):
        w = queue("23:40")
        self.assertEqual(w.begin_battle(team_screen("off"), cleared=0)["tap_at"], wards.AUTOREPEAT_BUTTON)
        self.assertEqual(w.begin_battle(team_screen("on"), cleared=0), {})  # Begin Battle
        self.assertTrue(w.in_block)
        self.assertIn("Ward #23", self.logged[-1])
        self.assertIn("Auto-repeat, 10 runs (30 left after it)", self.logged[-1])

    def test_during_a_block_the_bot_leaves_the_button_and_the_ward_alone(self):
        w = queue("23:10")
        w.begin_battle(team_screen("on"), cleared=0)
        # 10 runs counted before the summary: still in the block, no leaving.
        self.assertEqual(w.ward_screen(np.zeros((1920, 1080, 3), np.uint8), cleared=10), {})
        self.assertEqual(w.begin_battle(team_screen("on", toast=True), cleared=10), {})

    def test_the_summary_counts_the_whole_block(self):
        w = queue("23:40")
        w.begin_battle(team_screen("on"), cleared=0)
        self.assertEqual(w.autorepeat_done(cleared=7), 10)  # 3 results went by unseen
        self.assertFalse(w.in_block)
        self.assertEqual(w.autorepeat_done(cleared=10), 10)  # no block in play: as counted

    def test_40_runs_are_4_blocks(self):
        w = queue("23:40")
        cleared = 0
        for block in range(4):
            with self.subTest(block=block):
                self.assertEqual(w.begin_battle(team_screen("on"), cleared), {})
                self.assertTrue(w.in_block)
                cleared = w.autorepeat_done(cleared)
        self.assertEqual(cleared, 40)

    def test_fewer_than_10_left_are_played_one_by_one_with_the_button_off(self):
        w = queue("23:25")
        cleared = 0
        for _ in range(2):
            w.begin_battle(team_screen("on"), cleared)
            cleared = w.autorepeat_done(cleared)
        self.assertEqual(cleared, 20)
        # 5 left: the button is still on from the block, so it is turned off.
        self.assertEqual(w.begin_battle(team_screen("on"), cleared)["tap_at"], wards.AUTOREPEAT_BUTTON)
        self.assertEqual(w.begin_battle(team_screen("off"), cleared), {})
        self.assertFalse(w.in_block)

    def test_a_block_it_did_not_start_is_left_to_the_game(self):
        w = queue("23:5")
        self.assertEqual(w.begin_battle(team_screen("on", toast=True), cleared=0), {})
        self.assertFalse(w.in_block)

    def test_a_button_that_will_not_turn_on_means_one_by_one(self):
        w = queue("23:40")
        taps = [w.begin_battle(team_screen("off"), 0) for _ in range(4)]
        self.assertEqual([t.get("tap_at") for t in taps], [wards.AUTOREPEAT_BUTTON] * 3 + [None])
        self.assertIn("will not turn on", self.logged[-1])
        self.assertEqual(w.begin_battle(team_screen("off"), 0), {})

    def test_off_or_without_a_queue_it_never_touches_the_button(self):
        for w in (queue("23:40", auto=False), wards.Wards(TEMPLATES, None, "A", autorepeat=True)):
            with self.subTest(w=w):
                self.assertEqual(w.begin_battle(team_screen("off"), 0), {})


class LoopTests(unittest.TestCase):
    def run_loop(self, w, screen, cleared_rule=False, **options):
        dev = types.SimpleNamespace(taps=[], screenshot=lambda: screen)
        dev.tap = lambda x, y: dev.taps.append((x, y))
        cfg = bot.load_rules(bot.paths.RULES, "ward")
        rules = [r for r in cfg["rules"] if r["name"] in ("autorepeat_summary", "quest_cleared")]
        args = types.SimpleNamespace(test=False, runs=None, mode="ward", **options)
        saved, waits = dict(bot.state), []

        def sleep(seconds):
            waits.append(seconds)
            if len(waits) >= 2:
                bot.state["quit"] = True
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    mock.patch.object(wards, "log"), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                bot._loop(args, cfg, dev, rules, TEMPLATES, mock.Mock(), w, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return dev.taps, out.getvalue()

    def test_the_summary_counts_the_block_and_taps_next(self):
        w = queue("23:40")
        w.begin_battle(team_screen("on"), cleared=0)
        taps, out = self.run_loop(w, summary_screen())
        self.assertIn("Quests cleared this session: 10", out)
        self.assertFalse(w.in_block)
        x, y = taps[0]
        self.assertTrue(abs(x - 540) <= 6 and abs(y - 1860) <= 6)  # Next

    def test_on_either_summary_page_it_taps_next_where_it_is(self):
        # The first page has Next on the right: tapping the centre missed it
        # and the bot stopped after 25 taps ("stuck").
        for next_at in ((835, 1862), (551, 1859)):
            with self.subTest(next_at=next_at):
                w = queue("23:40")
                w.begin_battle(team_screen("on"), cleared=0)
                taps, out = self.run_loop(w, summary_screen(next_at))
                self.assertIn("Quests cleared this session: 10", out)
                x, y = taps[0]
                self.assertTrue(abs(x - next_at[0]) <= 6 and abs(y - next_at[1]) <= 6, taps[0])

    def test_a_summary_without_next_yet_is_not_tapped(self):
        w = queue("23:40")
        w.begin_battle(team_screen("on"), cleared=0)
        taps, out = self.run_loop(w, summary_screen(next_at=None))
        self.assertIn("Quests cleared this session: 10", out)  # counted once all the same
        self.assertEqual(taps, [])


class HumanLikeTests(unittest.TestCase):
    """Human-like breaks and the time limit with Auto-repeat: a block counts
    as one toward "a break every 12-25", like a single run, and both the break
    and the time limit come on the AutoRepeat Summary, before Next. In 1.9.0
    runs in a block counted for neither: a queue of whole blocks never took a
    break and never stopped at the time limit."""

    def run_blocks(self, blocks, runs_per_ward=40, **options):
        """Play `blocks` Auto-repeat blocks (team screen, then Summary each);
        return (taps, log, why the loop ended)."""
        w = queue(f"23:{runs_per_ward}")
        screens = []
        for _ in range(blocks):
            screens += [team_screen("on"), summary_screen()]
        shown = iter(screens)
        clock = [1000.0]
        dev = types.SimpleNamespace(taps=[])

        def screenshot():
            try:
                return next(shown)
            except StopIteration:
                bot.state["quit"] = True
                return np.zeros((1920, 1080, 3), np.uint8)

        def sleep(seconds):
            clock[0] += seconds + 10  # each step of the fake game takes a while

        dev.screenshot = screenshot
        dev.tap = lambda x, y: dev.taps.append((x, y))
        cfg = bot.load_rules(bot.paths.RULES, "ward")
        rules = [r for r in cfg["rules"] if r["name"] in ("autorepeat_summary", "begin_battle")]
        args = types.SimpleNamespace(test=False, runs=None, mode="ward", **options)
        saved = dict(bot.state)
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=sleep), \
                    mock.patch.object(bot.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.object(bot.random, "uniform", return_value=0.0), \
                    mock.patch.object(wards, "log"), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                reason = bot._loop(args, cfg, dev, rules, TEMPLATES, mock.Mock(), w, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return dev.taps, out.getvalue(), reason

    def test_each_block_counts_as_one_toward_a_break(self):
        _, out, _ = self.run_blocks(3, break_every=(2, 2), break_minutes=(3, 3))
        self.assertEqual(out.count("Taking a break: 3 minutes"), 1)
        # The break comes on the second block's Summary: 20 runs counted, then the break.
        before = out[:out.index("Taking a break")]
        self.assertIn("Quests cleared this session: 20", before)
        self.assertNotIn("Quests cleared this session: 30", before)

    def test_the_break_comes_before_next_on_the_summary(self):
        taps, out, _ = self.run_blocks(1, break_every=(1, 1), break_minutes=(3, 3))
        self.assertIn("Taking a break", out)
        self.assertIn("Break over.", out)
        next_taps = [t for t in taps if abs(t[1] - 1860) <= 6]
        self.assertEqual(len(next_taps), 1)  # Next, once the break is over
        self.assertLess(out.index("Break over."), out.rindex("autorepeat_summary"))

    def test_no_break_after_the_last_block(self):
        _, out, _ = self.run_blocks(1, runs_per_ward=10, break_every=(1, 1), break_minutes=(3, 3))
        self.assertNotIn("Taking a break", out)

    def test_the_time_limit_stops_on_a_summary(self):
        _, out, reason = self.run_blocks(3, max_hours=0.001)  # 3.6 s: passed in the first block
        self.assertEqual(reason, "time_limit")
        self.assertIn("Played for 0.001 hours, the limit you set. Stopping.", out)
        self.assertIn("Quests cleared this session: 10", out)
        self.assertNotIn("Quests cleared this session: 20", out)


class OptionTests(unittest.TestCase):
    def test_the_bot_takes_auto_repeat(self):
        captured = []
        with mock.patch.object(bot, "run", side_effect=lambda args: captured.append(args) or "quit"), \
                contextlib.redirect_stdout(io.StringIO()):
            bot.main(["--wards", "23:40", "--auto-repeat"])
        self.assertTrue(captured[0].auto_repeat)

    def test_the_app_starts_the_bot_with_it(self):
        from tgbot.app import App

        class Var:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

        card = types.SimpleNamespace(runs_value=lambda: 40, diff=Var("A"))
        for on in (True, False):
            app = types.SimpleNamespace(mode=Var("wards"), order=[23], cards={23: card}, human={"on": False},
                                        shutdown=Var(False), auto_repeat=Var(on), program=lambda: ["bot"])
            with self.subTest(on=on):
                self.assertEqual("--auto-repeat" in App._command(app), on)


if __name__ == "__main__":
    unittest.main()
