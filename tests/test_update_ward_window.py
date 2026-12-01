"""The "Update a ward" window: what it asks the capture to do, and what it
shows afterwards.

Offline: no Tk window and no emulator. The one child process started here
reads a screen built from the shipped pictures and is refused before it
saves anything.
"""
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import cv2

from tgbot import banner, paths, ui
from tgbot.app import App, UpdateWard
from tgbot.vision import load_numbered
from tests.test_capture_ward import ward_screen


class FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Window:
    """The parts of the "Update a ward" window that decide and report, without Tk."""
    ward = UpdateWard.ward
    command = UpdateWard.command
    finished = UpdateWard.finished
    show = UpdateWard.show

    def __init__(self, number, name="", reward="", force=False, running=False):
        self.number, self.name, self.reward = FakeVar(number), FakeVar(name), FakeVar(reward)
        self.force = FakeVar(force)
        self.app = mock.Mock(running=running)
        self.app.program.return_value = ["TokyoGhoulBot.exe"]
        self.result, self.capture_btn, self.close_btn = mock.Mock(), mock.Mock(), mock.Mock()
        self.busy = True

    def shown(self):
        kw = self.result.configure.call_args.kwargs
        return kw["text"], kw["fg"]


GAME = {20: {"name": "Red Kagune Ward", "reward": "weapon mods"}}


@mock.patch("tgbot.wards.game_info", return_value=GAME)
class CommandTests(unittest.TestCase):
    def test_a_known_ward_is_captured_without_saving_its_name_again(self, _):
        window = Window("20", "Red Kagune Ward", "weapon mods")
        self.assertEqual(window.command(), ["TokyoGhoulBot.exe", "--capture-ward", "20"])

    def test_only_what_you_changed_is_sent(self, _):
        window = Window("#20", "Blue Quinque Ward", "weapon mods", force=True)
        self.assertEqual(window.command(), ["TokyoGhoulBot.exe", "--capture-ward", "20",
                                            "--name", "Blue Quinque Ward", "--force"])

    def test_a_new_ward_sends_its_name_and_reward(self, _):
        window = Window("24", "Red Quinque Ward", "weapon mods")
        self.assertEqual(window.command(), ["TokyoGhoulBot.exe", "--capture-ward", "24",
                                            "--name", "Red Quinque Ward", "--reward", "weapon mods"])

    def test_a_new_ward_needs_a_name(self, _):
        with self.assertRaisesRegex(ValueError, "Ward #24 is new: give it a name"):
            Window("24").command()

    def test_a_number_is_needed(self, _):
        for typed in ("", "abc", "0"):
            with self.subTest(typed=typed), self.assertRaisesRegex(ValueError, "Type the ward's number"):
                Window(typed, "Red Quinque Ward").command()

    def test_not_while_the_bot_plays(self, _):
        with self.assertRaisesRegex(ValueError, "Stop the bot first"):
            Window("20", running=True).command()


class FinishedTests(unittest.TestCase):
    def test_a_capture_refreshes_the_cards(self):
        window = Window("20")
        window.finished(20, 0, "Saved data/wards/headers/20.png\nSaved data/wards/banners/20.png\n")
        self.assertEqual(window.shown(), ("Saved data/wards/headers/20.png\nSaved data/wards/banners/20.png",
                                          ui.GREEN))
        window.app.reload_wards.assert_called_once_with(20)
        self.assertFalse(window.busy)
        window.capture_btn.set_enabled.assert_called_with(True)

    def test_a_refusal_is_shown_and_nothing_refreshes(self):
        window = Window("14")
        window.finished(14, 1, "Error: The banner is ward #11's saved banner: probably an event.\n")
        self.assertEqual(window.shown(), ("The banner is ward #11's saved banner: probably an event.", ui.AMBER))
        window.app.reload_wards.assert_not_called()

    def test_a_crash_says_so(self):
        window = Window("14")
        window.finished(14, 3, "")
        self.assertEqual(window.shown(), ("The capture stopped unexpectedly (exit code 3).", ui.AMBER))

    def test_a_crash_shows_its_last_line(self):
        window = Window("14")
        window.finished(14, 2, "usage: python -m tgbot.capture_ward ...\n"
                               "python -m tgbot.capture_ward: error: unrecognized arguments: --oops\n")
        self.assertEqual(window.shown(), ("The capture stopped unexpectedly (exit code 2).\n"
                                          "python -m tgbot.capture_ward: error: unrecognized arguments: --oops",
                                          ui.AMBER))


class ChildProcessTests(unittest.TestCase):
    def test_the_program_runs_the_capture_and_prints_why_it_refused(self):
        # Ward #14 showing the "One Who Devours" banner saved as #11: refused
        # before anything is written.
        with tempfile.TemporaryDirectory() as folder:
            screen = os.path.join(folder, "screen.png")
            cv2.imwrite(screen, ward_screen(load_numbered(paths.WARD_HEADERS)[14], banner.saved_banner(11)))
            cmd = App.program(None) + ["--capture-ward", "14", "--screen", screen]
            done = subprocess.run(cmd, cwd=paths.ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith("Error: The banner is ward #11's saved banner"), done.stdout)


if __name__ == "__main__":
    unittest.main()
