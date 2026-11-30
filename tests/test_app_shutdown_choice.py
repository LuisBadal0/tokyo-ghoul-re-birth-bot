"""The window sends a shutdown change to the bot that is already running.

Changing "Shut down the PC when it stops", or the delay after it, used to be
fixed at Start. Offline: no Tk window, no bot process, no shutdown.
"""
import unittest
from unittest import mock

from tgbot.app import App


class FakeVar:
    """A tk variable stand-in: the app only reads and writes these."""

    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class RunningBot:
    """The parts of the app a shutdown change touches, without Tk."""

    _delay = App._delay
    _shutdown_changed = App._shutdown_changed

    def __init__(self, shutdown=False, delay="60", running=True, alive=True, broken=False):
        self.shutdown, self.delay = FakeVar(shutdown), FakeVar(delay)
        self.running = running
        self.proc = mock.Mock()
        self.proc.poll.return_value = None if alive else 1
        if broken:
            self.proc.stdin.write.side_effect = OSError("the bot has gone")
        self.run_shutdown, self.run_delay = False, 60

    def sent(self):
        return [c.args[0] for c in self.proc.stdin.write.call_args_list]

    def change(self, shutdown=None, delay=None):
        """What the widget does: set the variable, which fires its trace."""
        if shutdown is not None:
            self.shutdown.set(shutdown)
        if delay is not None:
            self.delay.set(delay)
        self._shutdown_changed()


class ShutdownChangeTests(unittest.TestCase):
    """The choice goes to the running bot, and is kept for a crash."""

    def test_turning_the_switch_on_tells_the_running_bot(self):
        app = RunningBot()
        app.change(shutdown=True)
        self.assertEqual(app.sent(), ["shutdown on 60\n"])
        self.assertEqual((app.run_shutdown, app.run_delay), (True, 60))

    def test_changing_the_delay_tells_the_running_bot(self):
        app = RunningBot(shutdown=True)
        app.change(delay="90")
        self.assertEqual(app.sent(), ["shutdown on 90\n"])
        self.assertEqual((app.run_shutdown, app.run_delay), (True, 90))

    def test_turning_the_switch_off_tells_the_running_bot(self):
        app = RunningBot(shutdown=True)
        app.run_shutdown = True
        app.change(shutdown=False)
        self.assertEqual(app.sent(), ["shutdown off\n"])
        self.assertFalse(app.run_shutdown)

    def test_a_delay_it_cannot_read_falls_back_to_a_minute(self):
        app = RunningBot(shutdown=True)
        app.change(delay="soon")
        self.assertEqual(app.sent(), ["shutdown on 60\n"])

    def test_nothing_is_sent_when_no_bot_runs(self):
        app = RunningBot(running=False)
        app.change(shutdown=True)
        self.assertEqual(app.sent(), [])

    def test_nothing_is_sent_to_a_bot_that_has_ended(self):
        app = RunningBot(running=True, alive=False)
        app.change(shutdown=True)
        self.assertEqual(app.sent(), [])

    def test_a_broken_pipe_keeps_the_choice_for_the_crash(self):
        app = RunningBot(broken=True)
        app.change(shutdown=True)  # must not raise
        self.assertEqual((app.run_shutdown, app.run_delay), (True, 60))


if __name__ == "__main__":
    unittest.main()
