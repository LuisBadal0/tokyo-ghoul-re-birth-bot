"""The update button's tooltip reads as plain sentences in every state.

Offline: the window's widgets are stand-ins and no update is looked for.
"""
import unittest
from unittest import mock

from tgbot.app import App


class UpdateButtonWindow:
    """The parts of the window the update button's state uses."""
    _show_update = App._show_update

    def __init__(self, state, error=None):
        self.updater = mock.Mock(state=state, error=error, release={"version": "1.12.0"}, progress=0.0)
        self.update_btn, self.restart_btn, self.update_note = mock.Mock(), mock.Mock(), mock.Mock()
        self._manual_check, self._note_job = False, None
        self._write, self._set_note, self._flash_note = mock.Mock(), mock.Mock(), mock.Mock()


class UpdateTooltipTests(unittest.TestCase):
    def test_a_failed_update_ends_its_message_with_one_full_stop(self):
        w = UpdateButtonWindow("failed", "The update could not be downloaded. "
                                         "Check your internet connection and try again.")
        w._show_update()
        self.assertEqual(w._update_tip, "Update failed: The update could not be downloaded. "
                                        "Check your internet connection and try again. Click to retry.")
        w._write.assert_called_once_with("Update: The update could not be downloaded. "
                                         "Check your internet connection and try again.\n")

    def test_every_other_state_has_its_tooltip(self):
        for state in ("idle", "checking", "current", "available", "downloading", "verifying", "ready"):
            with self.subTest(state=state):
                w = UpdateButtonWindow(state)  # no error outside "failed"
                w._show_update()
                self.assertNotIn("..", w._update_tip)
                self.assertNotIn("None", w._update_tip)


if __name__ == "__main__":
    unittest.main()
