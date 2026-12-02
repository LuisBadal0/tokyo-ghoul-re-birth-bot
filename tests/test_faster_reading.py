"""The bot reads the screen quickly, so it taps sooner.

- Screenshots come as raw pixels (no PNG to compress and decode), with PNG
  kept for an emulator whose raw format the bot does not know.
- All rules are checked at once, and the first rule in the list still wins.
- After a tap it waits `interval` for the game to react; with nothing to tap
  it looks again after `poll_interval`, so a button is seen soon after it shows.

Offline: the emulator is a fake, and nothing is tapped.
"""
import contextlib
import io
import struct
import types
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import bot, device


def raw_frame(bgr, header=16, fmt=1):
    """What `screencap` (no -p) prints for the picture `bgr`."""
    h, w = bgr.shape[:2]
    head = struct.pack("<3I", w, h, fmt) + b"\0" * (header - 12)
    return head + cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA).tobytes()


def picture(w=40, h=30, seed=1):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3), np.uint8)


class RawScreenshotTests(unittest.TestCase):
    def test_raw_frame_reads_as_the_same_picture(self):
        img = picture()
        for header in (12, 16):  # older Android has no colour-space field
            with self.subTest(header=header):
                np.testing.assert_array_equal(device.decode_raw(raw_frame(img, header)), img)

    def test_other_data_is_not_read_as_a_frame(self):
        img = picture()
        self.assertIsNone(device.decode_raw(b""))
        self.assertIsNone(device.decode_raw(raw_frame(img)[:-1]))  # cut short
        self.assertIsNone(device.decode_raw(raw_frame(img, fmt=4)))  # RGB_565
        self.assertIsNone(device.decode_raw(cv2.imencode(".png", img)[1].tobytes()))

    def grabber(self, answers):
        """A Device whose adb answers `answers` (by command) in turn."""
        dev = device.Device.__new__(device.Device)
        calls = []

        def run(args, use_serial=True):
            calls.append(args)
            return answers[tuple(args)].pop(0)
        dev._run = run
        return dev, calls

    def test_raw_is_used_when_it_reads(self):
        img = picture()
        dev, calls = self.grabber({("exec-out", "screencap"): [raw_frame(img)] * 2})
        np.testing.assert_array_equal(dev._grab(), img)
        np.testing.assert_array_equal(dev._grab(), img)
        self.assertEqual(calls, [["exec-out", "screencap"]] * 2)

    def test_png_is_used_from_then_on_when_raw_does_not_read(self):
        img = picture()
        png = cv2.imencode(".png", img)[1].tobytes()
        dev, calls = self.grabber({("exec-out", "screencap"): [b"\1\2\3 not a frame"],
                                   ("exec-out", "screencap", "-p"): [png, png]})
        np.testing.assert_array_equal(dev._grab(), img)
        np.testing.assert_array_equal(dev._grab(), img)
        self.assertEqual(calls, [["exec-out", "screencap"]] + [["exec-out", "screencap", "-p"]] * 2)

    def test_no_answer_is_a_lost_connection_not_a_raw_problem(self):
        img = picture()
        dev, calls = self.grabber({("exec-out", "screencap"): [b"", raw_frame(img)]})
        self.assertIsNone(dev._grab())  # screenshot() then reconnects
        np.testing.assert_array_equal(dev._grab(), img)


class FirstRuleWinsTests(unittest.TestCase):
    def setUp(self):
        self.templates = {f"t{i}": picture(60, 40, seed=i) for i in range(6)}
        self.screen = np.zeros((1920, 1080, 3), np.uint8)
        self.screen[100:140, 100:160] = self.templates["t1"]
        self.screen[500:540, 300:360] = self.templates["t3"]

    def match(self, rules, last_fired=None):
        return bot.match_rule(self.screen, rules, self.templates, 0.9, last_fired or {})

    def test_first_rule_on_screen_wins_over_later_ones(self):
        rules = [{"template": "t0"}, {"template": "t3"}, {"template": "t1"}]
        rule, name, (score, x, y) = self.match(rules)
        self.assertEqual((name, x, y), ("t3", 330, 520))

    def test_unless_and_requires_still_apply(self):
        rules = [{"name": "a", "template": "t1", "unless": ["t3"]},
                 {"name": "b", "template": "t1", "requires": ["t4"]},
                 {"name": "c", "template": "t3", "requires": ["t1"], "unless": ["t5"]}]
        self.assertEqual(self.match(rules)[1], "c")

    def test_a_rule_on_cooldown_still_counts_as_a_known_screen(self):
        rules = [{"name": "a", "template": "t3", "cooldown": 60}, {"template": "t1"}]
        self.assertEqual(self.match(rules, {"a": bot.time.time()}), "cooldown")
        self.assertIsNone(self.match([{"template": "t0"}, {"template": "t2"}]))


class Button:
    """A fake emulator with one button that stays on screen; taps are counted."""

    def __init__(self):
        self.taps = []
        self.screen = np.zeros((1920, 1080, 3), np.uint8)
        self.screen[900:940, 500:560] = picture(60, 40)

    def screenshot(self):
        return self.screen

    def tap(self, x, y):
        self.taps.append((x, y))


class WaitTests(unittest.TestCase):
    def run_loop(self, loops):
        """Run the bot's loop for `loops` screenshots; return the waits."""
        dev, waits = Button(), []

        def sleep(seconds):
            waits.append(seconds)
            if len(waits) >= loops:
                bot.state["quit"] = True

        cfg = {"interval": 1.0, "poll_interval": 0.2, "threshold": 0.9}
        rules = [{"name": "button", "template": "button", "cooldown": 1.5}]
        args = types.SimpleNamespace(test=False, runs=None, mode="story")
        saved = dict(bot.state)
        clock = [1000.0]

        def pass_time(seconds):
            sleep(seconds)
            clock[0] += seconds
        try:
            bot.state.update(quit=False, paused=False)
            with mock.patch.object(bot.time, "sleep", side_effect=pass_time), \
                    mock.patch.object(bot.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.object(bot.random, "uniform", return_value=0.0), \
                    contextlib.redirect_stdout(io.StringIO()):
                story = mock.Mock()
                bot._loop(args, cfg, dev, rules, {"button": picture(60, 40)}, story, None, None, {})
        finally:
            bot.state.clear()
            bot.state.update(saved)
        return dev.taps, waits

    def test_waits_for_the_game_after_a_tap_and_looks_again_soon_otherwise(self):
        taps, waits = self.run_loop(5)
        # Tap, wait 1 s; the button is then on cooldown (1.5 s), so it looks
        # again every 0.2 s until the cooldown ends, and taps again.
        self.assertEqual(len(taps), 2)
        self.assertEqual(waits, [1.0, 0.2, 0.2, 0.2, 1.0])


if __name__ == "__main__":
    unittest.main()
