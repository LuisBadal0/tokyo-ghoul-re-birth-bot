"""Turning "Shut down the PC when it stops" on or off after Start takes effect.

The app sends the change to the running bot over stdin (the same channel as
pause / resume), and the bot uses the choice it has when it stops. Offline:
`shutdown` is never run, and neither BlueStacks nor the game is touched.
"""
import contextlib
import io
import sys
import unittest
from unittest import mock

from tgbot import bot


class ShutdownChoiceTests(unittest.TestCase):
    """bot.py: a line from the app changes what the end of the run does."""

    def setUp(self):
        self.saved = dict(bot.state)
        self.addCleanup(self.restore)
        bot.state.update(paused=False, quit=False, started=False,
                         shutdown=False, shutdown_delay=60)

    def restore(self):
        bot.state.clear()
        bot.state.update(self.saved)

    def stop(self, reason, argv=(), stdin=""):
        """Run the bot as the app does: the control channel reads `stdin` while
        it plays, and then the run ends with `reason`."""
        def fake_run(args):
            if args.control:
                bot.listen_for_commands().join(5)  # every line is already there
            return reason

        with mock.patch.object(bot, "run", fake_run), \
                mock.patch.object(bot, "shutdown_pc", return_value=True) as shut, \
                mock.patch.object(bot, "notify_stop") as notify, \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                bot.main(list(argv))
            except SystemExit as e:
                self.assertEqual(e.code, 1)  # a crash or a set-up error
        return shut, notify, out.getvalue()

    def test_turned_on_after_start_shuts_the_pc_down(self):
        shut, notify, out = self.stop("runs", ["--control"], "shutdown on 60\n")
        shut.assert_called_once_with(60)
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args, ("runs", "", 60))
        self.assertIn("The PC will shut down when the bot stops (in 60 s).", out)

    def test_the_delay_given_with_it_is_the_one_used(self):
        shut, _, _ = self.stop("runs", ["--control"], "shutdown on 120\n")
        shut.assert_called_once_with(120)

    def test_turned_off_after_start_keeps_the_pc_on(self):
        shut, notify, out = self.stop("runs", ["--control", "--shutdown"], "shutdown off\n")
        shut.assert_not_called()
        self.assertEqual(notify.call_args.args, ("runs", "", None))
        self.assertIn("The PC will stay on when the bot stops.", out)

    def test_the_start_flag_still_shuts_down(self):
        shut, notify, _ = self.stop("runs", ["--shutdown", "--shutdown-delay", "30"])
        shut.assert_called_once_with(30)
        self.assertEqual(notify.call_args.args, ("runs", "", 30))

    def test_quitting_never_shuts_the_pc_down(self):
        shut, notify, _ = self.stop("quit", ["--control"], "shutdown on 60\n")
        shut.assert_not_called()
        notify.assert_not_called()

    def test_a_set_up_error_never_shuts_the_pc_down(self):
        shut, notify, _ = self.stop("crash", ["--control"], "shutdown on 60\n")
        shut.assert_not_called()
        self.assertEqual(notify.call_args.args, ("setup_error", "", None))

    def test_a_line_it_does_not_understand_changes_nothing(self):
        for line in ("shutdown\n", "shutdown on soon\n", "shutdown sideways 60\n", "\n"):
            with self.subTest(line=line):
                bot.state.update(shutdown=False, shutdown_delay=60)
                shut, _, _ = self.stop("runs", ["--control"], line)
                shut.assert_not_called()


if __name__ == "__main__":
    unittest.main()
