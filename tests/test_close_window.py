"""Closing the window while the bot runs asks first. Answering No keeps
everything going, an update that is downloading included.

Offline: the window is the parts of App that close it, the bot and the
download are stand-ins, and nothing is downloaded or ended for real.
"""
import unittest
from pathlib import Path
from unittest import mock

from tgbot import app, updater


class ClosingWindow:
    _close = app.App._close

    def __init__(self, bot_running):
        self.updater = updater.Updater(exe=Path("C:/Games/TokyoGhoulBot.exe"))
        self.updater.state = "downloading"
        self.proc = mock.Mock(**{"poll.return_value": None if bot_running else 0})
        self._kill_bot, self._store, self.destroy = mock.Mock(), mock.Mock(), mock.Mock()


class CloseTests(unittest.TestCase):
    def close(self, bot_running, answer):
        window = ClosingWindow(bot_running)
        with mock.patch.object(app.messagebox, "askyesno", return_value=answer) as asked:
            window._close()
        return window, asked

    def test_no_keeps_the_bot_and_the_update_download_going(self):
        window, asked = self.close(bot_running=True, answer=False)
        asked.assert_called_once()
        window.destroy.assert_not_called()
        window._kill_bot.assert_not_called()
        self.assertFalse(window.updater.cancel.is_set(), "the update download was cancelled")

    def test_yes_stops_the_bot_and_the_download_and_closes(self):
        window, _ = self.close(bot_running=True, answer=True)
        window._kill_bot.assert_called_once()
        self.assertTrue(window.updater.cancel.is_set())
        window.destroy.assert_called_once()

    def test_without_a_bot_running_it_closes_at_once(self):
        window, asked = self.close(bot_running=False, answer=False)
        asked.assert_not_called()
        self.assertTrue(window.updater.cancel.is_set())
        window.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
