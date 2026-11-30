"""The bot stops at once when BlueStacks is not 1080x1920 (portrait).

Every button image and tap position is for that size: at any other the bot
finds nothing and only gives up after minutes. Offline: the emulator is a fake
that returns a blank picture of the given size, and nothing is tapped.
"""
import contextlib
import io
import unittest
from unittest import mock

import numpy as np

from tgbot import bot, device
from tgbot.app import App


def fake_emulator(width, height):
    """Patches for a Device whose screenshots are width x height."""
    blank = np.zeros((height, width, 3), np.uint8)
    return [mock.patch.object(device, "find_adb", return_value="adb"),
            mock.patch.object(device.Device, "reconnect", return_value=True),
            mock.patch.object(device.Device, "_grab", return_value=blank),
            mock.patch.object(device.Device, "_shell", return_value="ok")]


def start_bot(width, height, argv=("--mode", "story")):
    """Run bot.main as the app does; return (exit code, output, notify mock)."""
    saved = dict(bot.state)
    with contextlib.ExitStack() as stack:
        for patch in fake_emulator(width, height):
            stack.enter_context(patch)
        notify = stack.enter_context(mock.patch.object(bot, "notify_stop"))
        stack.enter_context(mock.patch.object(bot, "shutdown_pc", return_value=True))
        # Past the check, the real run would start: stop it there.
        stack.enter_context(mock.patch.object(bot, "_loop", return_value="quit"))
        stack.enter_context(mock.patch.object(bot, "setup_hotkeys"))
        out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        try:
            bot.main(list(argv))
            code = 0
        except SystemExit as e:
            code = e.code
        finally:
            bot.state.clear()
            bot.state.update(saved)
    return code, out.getvalue(), notify


class ResolutionCheckTests(unittest.TestCase):
    def test_wrong_size_stops_with_the_size_it_found(self):
        code, out, notify = start_bot(720, 1280)
        self.assertEqual(code, 1)
        self.assertIn("BlueStacks must be set to 1080x1920 (portrait). It is 720x1280.", out)
        self.assertIn("Stopped (setup_error).", out)
        self.assertNotIn("Running. F8", out)
        reason, detail, delay = notify.call_args.args
        self.assertEqual(reason, "setup_error")
        self.assertIn("It is 720x1280.", detail)
        self.assertIsNone(delay)  # a set-up error never shuts the PC down

    def test_landscape_is_refused_too(self):
        code, out, _ = start_bot(1920, 1080)
        self.assertEqual(code, 1)
        self.assertIn("It is 1920x1080.", out)

    def test_wrong_size_stops_the_test_view_too(self):
        code, out, _ = start_bot(720, 1280, ("--test",))
        self.assertIn("It is 720x1280.", out)

    def test_1080x1920_starts(self):
        code, out, notify = start_bot(1080, 1920)
        self.assertEqual(code, 0)
        self.assertIn("Running. F8", out)
        notify.assert_not_called()


class Label:
    def configure(self, **kw):
        self.text = kw.get("text", getattr(self, "text", ""))


class StoppedApp:
    """The parts of the window that show why the bot stopped, without Tk."""
    _track = App._track
    _finished = App._finished

    def __init__(self):
        self.running, self.stop_reason, self.error_detail = True, None, ""
        self.now_lbl, self.pill = Label(), mock.Mock()
        self.run_queue, self.shutdown_pending, self.mode = [], False, mock.Mock()
        for name in ("start_btn", "pause_btn", "_show_paused", "_write", "_set_shutdown_pending",
                     "update_summary", "_refresh_subtitle"):
            setattr(self, name, mock.Mock())


class AppStatusTests(unittest.TestCase):
    def test_the_window_says_what_is_wrong(self):
        _, out, _ = start_bot(720, 1280)
        app = StoppedApp()
        for line in out.splitlines():
            app._track(line)
        app._finished()
        self.assertEqual(app.now_lbl.text,
                         "Could not start: BlueStacks must be set to 1080x1920 (portrait). It is 720x1280.")


if __name__ == "__main__":
    unittest.main()
