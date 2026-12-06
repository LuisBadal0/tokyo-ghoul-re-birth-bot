"""A ward the game changed is noticed, never played, and shown in the app.

The banners are the shipped pictures in data/wards/banners: showing one
ward's banner on another ward's screen is what a changed ward looks like.
Offline: screens are built from those pictures, nothing is tapped.
"""
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import banner, paths, wards
from tgbot.app import App
from tgbot.common import Finished
from tgbot.vision import load_numbered, load_templates


def shipped_names():
    return {n: v["name"] for n, v in wards._read(paths.WARD_INFO).items()}


class BannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.titles = banner.load_titles()
        cls.names = shipped_names()

    def test_every_title_image_is_there(self):
        self.assertEqual(sorted(self.titles), sorted(banner.KINDS))

    def test_each_ward_reads_as_what_its_name_says(self):
        for n, name in self.names.items():
            with self.subTest(ward=n, name=name):
                image = banner.saved_banner(n)
                want_colour, want_kind = banner.expected(name)
                if want_colour:
                    self.assertEqual(banner.colour(image), want_colour)
                self.assertEqual(banner.kind(image, self.titles), want_kind)

    def test_a_ward_showing_its_own_banner_has_not_changed(self):
        for n, name in self.names.items():
            with self.subTest(ward=n):
                image = banner.saved_banner(n)
                self.assertEqual(banner.check(image, image, name, self.titles)[0], False)

    def test_a_ward_showing_any_other_wards_banner_has_changed(self):
        for n, name in self.names.items():
            for other in self.names:
                if other != n:
                    with self.subTest(ward=n, shows=other):
                        changed, _ = banner.check(banner.saved_banner(other), banner.saved_banner(n), name,
                                                  self.titles)
                        self.assertTrue(changed)

    def test_an_event_banner_on_a_ward_screen_has_changed(self):
        # #8 "One Who Devours" is red like #20 Red Kagune, but has no Kagune title.
        changed, seen = banner.check(banner.saved_banner(8), banner.saved_banner(20), self.names[20],
                                     self.titles)
        self.assertTrue(changed)
        self.assertEqual(seen, "a red banner")

    def test_moving_effects_alone_are_not_a_change(self):
        # A bright streak of light over the banner lowers the picture's score
        # below the limit, but its colour and title are still right: one proof
        # is not enough.
        for n, name in self.names.items():
            with self.subTest(ward=n):
                image = banner.saved_banner(n)
                light = image.copy()
                cv2.fillPoly(light, [np.array([[300, 0], [390, 0], [390, 136], [200, 136]])], (255, 255, 255))
                shining = cv2.addWeighted(light, 0.7, image, 0.3, 0)
                self.assertFalse(banner.same_picture(shining, image))
                self.assertFalse(banner.check(shining, image, name, self.titles)[0])

    def test_what_a_banner_looks_like_is_said_plainly(self):
        image = banner.saved_banner(3)
        self.assertEqual(banner.describe(banner.colour(image), banner.kind(image, self.titles)), "Blue Quinque")
        self.assertEqual(banner.describe("yellow", "gold"), "Gold")
        self.assertEqual(banner.describe(None, None), "an unknown banner")


def ward_screen(ward, shows):
    """A 1080x1920 ward screen: `ward`'s "Ward #NN" header and `shows`'s banner."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    header = load_numbered(paths.WARD_HEADERS)[ward]
    screen[320:320 + header.shape[0], 45:45 + header.shape[1]] = header
    x1, y1, x2, y2 = banner.BOX
    screen[y1:y2, x1:x2] = banner.saved_banner(shows)
    return screen


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.logged = []
        patches = [mock.patch.object(wards, "log", self.logged.append),
                   mock.patch.object(wards, "save_unknown")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.save_unknown = wards.save_unknown

    def queue(self, *items):
        w = wards.Wards(load_templates(), list(items), "A")
        # Every ward was already updated this session (tests/test_moved_wards.py
        # covers that update): a ward still changed after it is skipped.
        w.scanned = True
        return w

    def test_a_changed_ward_is_left_without_confirm_and_the_next_is_played(self):
        w = self.queue("20:2", "3:1")
        change = w.ward_screen(ward_screen(20, shows=17), cleared=0)  # #20 now shows Blue Kagune
        self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.assertEqual(change["name"], "skip_changed_ward_20")
        self.assertIn("Ward #20 is no longer the Red Kagune Ward (looks like Blue Kagune): "
                      "the game may have changed its wards. Skipping it.", self.logged)
        self.save_unknown.assert_called_once()
        self.assertEqual(w.target["ward"], 3)
        self.assertEqual(w.changed, [20])
        # The next ward is unchanged: it is played (Confirm, or picking its difficulty first).
        change = w.ward_screen(ward_screen(3, shows=3), cleared=0)
        self.assertNotEqual(change.get("tap_at"), wards.BACK_BUTTON)

    def test_an_unchanged_ward_is_read_once_and_played(self):
        w = self.queue("20:2")
        with mock.patch.object(w, "ward_changed", wraps=w.ward_changed) as read:
            for _ in range(3):
                change = w.ward_screen(ward_screen(20, shows=20), cleared=0)
                self.assertNotEqual(change.get("tap_at"), wards.BACK_BUTTON)
        self.assertEqual(read.call_count, 1)
        self.save_unknown.assert_not_called()

    def test_when_every_ward_changed_the_run_stops_once_back_on_the_list(self):
        w = self.queue("20:2", "3:1")
        w.ward_screen(ward_screen(20, shows=17), cleared=0)
        change = w.ward_screen(ward_screen(3, shows=22), cleared=0)
        self.assertEqual(change["tap_at"], wards.BACK_BUTTON)  # Back first, never Confirm
        with self.assertRaises(Finished) as done:
            w.open_ward(mock.Mock(), cleared=0)
        self.assertEqual(done.exception.reason, "wards_changed")

    def test_a_changed_ward_after_some_play_ends_the_queue_normally(self):
        w = self.queue("3:1", "20:2")
        w.index, w.base = 1, 1  # #3 played its run
        w.ward_screen(ward_screen(20, shows=17), cleared=1)
        with self.assertRaises(Finished) as done:
            w.open_ward(mock.Mock(), cleared=1)
        self.assertEqual(done.exception.reason, "runs")
        self.assertTrue(any("changed in the game: #20" in line for line in self.logged))


class Label:
    def configure(self, **kw):
        self.text = kw.get("text", getattr(self, "text", ""))


class WatchingApp:
    """The parts of the window that follow the bot's log, without Tk."""
    _track = App._track
    _finished = App._finished
    _ward_changed = App._ward_changed

    def __init__(self):
        self.running, self.stop_reason, self.error_detail = True, None, ""
        self.now_lbl, self.pill = Label(), mock.Mock()
        self.cards = {20: mock.Mock(), 3: mock.Mock()}
        self.changed_bar = mock.Mock()
        self.changed_bar.winfo_ismapped.return_value = False
        self._mode_bar = mock.Mock()
        self.run_queue = [{"ward": 20, "runs": 2, "diff": "A", "base": 0, "done": 0},
                          {"ward": 3, "runs": 1, "diff": "A", "base": 0, "done": 0}]
        self.shutdown_pending, self.mode = False, mock.Mock()
        for name in ("start_btn", "pause_btn", "_show_paused", "_write", "_set_shutdown_pending",
                     "update_summary", "_refresh_subtitle", "_clear_progress", "_save_progress"):
            setattr(self, name, mock.Mock())


class AppTests(unittest.TestCase):
    def test_the_changed_ward_is_marked_and_the_warning_shown(self):
        app = WatchingApp()
        app._track("[12:00:00] Ward #20 is no longer the Red Kagune Ward (looks like Blue Kagune): "
                   "the game may have changed its wards. Skipping it.")
        app.cards[20].set_changed.assert_called_once_with(True)
        app.cards[3].set_changed.assert_not_called()
        self.assertEqual(app.run_queue[0]["skipped"], "changed")
        app.changed_bar.pack.assert_called_once()

    def test_the_status_says_the_wards_changed(self):
        app = WatchingApp()
        app._track("Stopped (wards_changed).")
        app._finished()
        self.assertEqual(app.now_lbl.text, "Stopped: the game's wards changed")
        app.pill.set.assert_called_with("error")

    def test_a_notification_is_sent_for_it(self):
        from tgbot import notify
        with mock.patch.object(notify, "notify", return_value=True) as send:
            notify.notify_stop("wards_changed")
        title, text = send.call_args.args
        self.assertIn("wards seem to have changed", text)


if __name__ == "__main__":
    unittest.main()
