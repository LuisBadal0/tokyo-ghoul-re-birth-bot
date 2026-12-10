"""With BlueStacks' ADB setting off (or --mouse) the bot clicks with the
mouse and cannot scroll. The ward queue and Update wards scroll the Incident
list, so they stop at Start with what to turn on, instead of crashing on the
first Incident list (and shutting the PC down when that was asked for).

Offline: the emulator is a fake whose `adb shell` answers nothing (mouse
mode), the bot's loop sees the Incident list, and nothing is tapped.
"""
import contextlib
import io
import unittest
from unittest import mock

from tgbot import bot, wards
from tests.test_resolution_check import fake_emulator

# The Incident list, as the ward mode's and the scan's rules see it.
INCIDENT_LIST = {
    "ward": ({"name": "incident_list", "template": "incident_title", "action": "open_ward"},
             "incident_list", (0.99, 540, 330)),
    "scan": ({"name": "scan_list", "template": "incident_title", "action": "scan_list"},
             "scan_list", (0.99, 540, 330)),
}


def start_in_mouse_mode(argv, loop=None):
    """Run bot.main as the app does, with ADB taps blocked; return (exit
    code, output, notify mock, shutdown mock, taps)."""
    saved = dict(bot.state)
    taps = []
    with contextlib.ExitStack() as stack:
        for patch in fake_emulator(1080, 1920):
            stack.enter_context(patch)
        stack.enter_context(mock.patch.object(bot.Device, "_shell", return_value=""))  # "error: closed"
        stack.enter_context(mock.patch.object(bot.Device, "tap", lambda self, x, y: taps.append((x, y))))
        notify = stack.enter_context(mock.patch.object(bot, "notify_stop"))
        shutdown = stack.enter_context(mock.patch.object(bot, "shutdown_pc", return_value=True))
        mode = "scan" if "scan" in argv else "ward"
        stack.enter_context(mock.patch.object(bot, "match_rule", return_value=INCIDENT_LIST[mode]))
        stack.enter_context(mock.patch.object(wards.time, "sleep"))
        stack.enter_context(mock.patch.object(bot, "setup_hotkeys"))
        if loop is not None:
            stack.enter_context(mock.patch.object(bot, "_loop", loop))
        out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        try:
            bot.main(list(argv))
            code = 0
        except SystemExit as e:
            code = e.code
        finally:
            bot.state.clear()
            bot.state.update(saved)
    return code, out.getvalue(), notify, shutdown, taps


class MouseModeTests(unittest.TestCase):
    def check_stops_at_start(self, argv):
        code, out, notify, shutdown, taps = start_in_mouse_mode(argv)
        self.assertIn("Stopped (setup_error).", out)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("Running. F8", out)
        self.assertIn("scroll the Incident list, which needs ADB taps", out)
        self.assertEqual(code, 1)
        shutdown.assert_not_called()  # you just pressed Start: never a shutdown
        reason, detail, delay = notify.call_args.args
        self.assertEqual(reason, "setup_error")
        self.assertIn("Android Debug Bridge", detail)
        self.assertEqual(taps, [])

    def test_a_ward_queue_stops_at_start_without_adb_taps(self):
        self.check_stops_at_start(["--wards", "20:1", "--shutdown"])

    def test_update_wards_stops_at_start_without_adb_taps(self):
        self.check_stops_at_start(["--mode", "scan", "--shutdown"])

    def test_repeating_the_open_ward_still_works_with_the_mouse(self):
        loop = mock.Mock(return_value="quit")
        code, out, notify, shutdown, taps = start_in_mouse_mode(["--mode", "ward"], loop=loop)
        loop.assert_called_once()  # it plays: no Incident list to scroll
        self.assertIn("Running. F8", out)
        self.assertIn("Stopped (quit).", out)


if __name__ == "__main__":
    unittest.main()
