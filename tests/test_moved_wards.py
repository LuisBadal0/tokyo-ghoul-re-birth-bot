"""A queued ward the game changed: the bot updates every ward, as the app's
"Update wards" does, then plays the queued ward by its name, wherever the
game put it.

Offline: the screens are built from the shipped pictures, the update of
every ward is a fake, and nothing is tapped.
"""
import unittest
from unittest import mock

from tgbot import scan, wards
from tgbot.app import App
from tgbot.common import Finished
from tgbot.vision import load_templates
from tests.test_changed_wards import WatchingApp, ward_screen


class FakeScan:
    """Stands in for tgbot.scan.Scan: one ward screen, then the list's end."""
    instances = []

    def __init__(self, templates):
        self.wards_read = 0
        FakeScan.instances.append(self)

    def scan_ward(self, screen):
        self.wards_read += 1
        return {"tap_at": wards.BACK_BUTTON, "label": "scan_back_to_list"}

    def scan_list(self, dev):
        raise Finished("scan_done")


class MovedWardTests(unittest.TestCase):
    def setUp(self):
        FakeScan.instances = []
        self.logged = []
        self.info = {n: dict(v) for n, v in wards.load_info().items()}
        self.assertEqual(self.info[20]["name"], "Red Kagune Ward")
        self.assertEqual(self.info[17]["name"], "Blue Kagune Ward")
        patches = [mock.patch.object(wards, "log", self.logged.append),
                   mock.patch.object(wards, "save_unknown"),
                   mock.patch.object(scan, "Scan", FakeScan),
                   mock.patch.object(wards, "find_ward", side_effect=lambda dev, ward, *a: (795, 600 + ward))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def change_seen(self, w):
        """Two screenshots of #20 showing Blue Kagune's banner: the update starts."""
        for _ in range(2):
            change = w.ward_screen(ward_screen(20, shows=17), cleared=0)
        self.assertEqual(change["name"], "leave_changed_ward_20")

    def test_one_odd_reading_starts_no_update(self):
        w = wards.Wards(load_templates(), ["20:1"], "A")
        w.ward_screen(ward_screen(20, shows=17), cleared=0)
        played = w.ward_screen(ward_screen(20, shows=20), cleared=0)
        self.assertNotEqual(played.get("tap_at"), wards.BACK_BUTTON)
        self.assertEqual(FakeScan.instances, [])

    def after_update(self, info):
        """What the wards are once every ward is updated."""
        return mock.patch.multiple(wards, load_info=lambda: info, game_info=lambda: info)

    def test_a_moved_ward_is_found_after_updating_every_ward_and_played_there(self):
        w = wards.Wards(load_templates(), ["20:30:B", "3:1"], "A")
        # Ward #20 (Red Kagune) now shows Blue Kagune's banner: never Confirm.
        # One screenshot is not enough to be sure: it is read again.
        change = w.ward_screen(ward_screen(20, shows=17), cleared=0)
        self.assertEqual(change, {"tap": False, "label": "read_ward_20_again", "name": "read_ward_20_again"})
        self.assertIsNone(w.scan)
        change = w.ward_screen(ward_screen(20, shows=17), cleared=0)
        self.assertEqual(change["tap_at"], wards.BACK_BUTTON)
        self.assertEqual(change["name"], "leave_changed_ward_20")
        self.assertIn("Ward #20 changed in the game (it looks like Blue Kagune now): "
                      "updating every ward to find the Red Kagune Ward.", self.logged)
        # The update of every ward plays out on the same screens as the run.
        self.assertEqual(w.ward_screen(ward_screen(3, shows=3), cleared=0)["label"], "scan_back_to_list")
        self.assertEqual(FakeScan.instances[0].wards_read, 1)
        # The game swapped #20 and #17: the Red Kagune Ward is played as #17.
        info = {**self.info, 17: dict(self.info[20]), 20: dict(self.info[17])}
        with self.after_update(info):
            change = w.open_ward(mock.Mock(), cleared=0)
        self.assertEqual(change, {"tap_at": (795, 617), "label": "open_ward_17"})
        self.assertIn("The Red Kagune Ward is now Ward #17 (it was Ward #20): playing it there.", self.logged)
        self.assertEqual(w.target, {"ward": 17, "runs": 30, "difficulty": "B", "name": "Red Kagune Ward"})
        self.assertIsNone(w.scan)
        self.assertEqual(w._title(17), "Ward #17 Red Kagune Ward")
        # Ward #3 is still what it was: it stays #3.
        self.assertEqual(w.queue[1]["ward"], 3)

    def test_an_event_on_a_queued_ward_also_updates_every_ward(self):
        w = wards.Wards(load_templates(), ["14:1"], "A")
        for _ in range(2):  # #14 shows #11's banner: an event's
            change = w.ward_screen(ward_screen(14, shows=11), cleared=0)
        self.assertEqual(change["name"], "leave_changed_ward_14")
        self.assertEqual(len(FakeScan.instances), 1)

    def test_every_ward_is_updated_once_a_session(self):
        w = wards.Wards(load_templates(), ["20:1", "3:1"], "A")
        self.change_seen(w)
        with self.after_update(self.info):  # the update could not read #20: nothing moved
            w.open_ward(mock.Mock(), cleared=0)
        # #20 still shows another banner: skipped, no second update.
        change = w.ward_screen(ward_screen(20, shows=17), cleared=0)
        self.assertEqual(change["name"], "skip_changed_ward_20")
        self.assertEqual(len(FakeScan.instances), 1)
        self.assertEqual(w.target["ward"], 3)

    def test_a_ward_no_longer_in_the_game_is_skipped(self):
        w = wards.Wards(load_templates(), ["20:1", "3:1"], "A")
        self.change_seen(w)
        info = {**self.info, 20: dict(self.info[17])}  # no ward is the Red Kagune Ward now
        with self.after_update(info):
            change = w.open_ward(mock.Mock(), cleared=0)
        self.assertIn("Ward #20 is no longer the Red Kagune Ward, and no ward is the Red Kagune Ward now. "
                      "Skipping it.", self.logged)
        self.assertEqual(change["label"], "open_ward_3")
        self.assertEqual(w.changed, [20])

    def test_when_no_queued_ward_is_left_the_run_stops(self):
        w = wards.Wards(load_templates(), ["20:1"], "A")
        self.change_seen(w)
        info = {**self.info, 20: dict(self.info[17])}
        with self.after_update(info), self.assertRaises(Finished) as done:
            w.open_ward(mock.Mock(), cleared=0)
        self.assertEqual(done.exception.reason, "wards_changed")


class MovingApp(WatchingApp):
    _ward_moved = App._ward_moved
    _ward_progress = App._ward_progress

    def __init__(self):
        super().__init__()
        self.cards = {n: mock.Mock() for n in (20, 3, 17)}
        for n, card in self.cards.items():
            card.runs.get.return_value = {20: "30", 3: "1", 17: "10"}[n]
            card.diff.get.return_value = {20: "B", 3: "A", 17: "A"}[n]
        self.order, self.run_pos = [20, 3], 0
        self._refresh_order = mock.Mock()


class AppTests(unittest.TestCase):
    def test_the_queue_follows_a_moved_ward(self):
        app = MovingApp()
        app._track("[12:00:00] The Red Kagune Ward is now Ward #17 (it was Ward #20): playing it there.")
        self.assertEqual([q["ward"] for q in app.run_queue], [17, 3])
        self.assertEqual(app.order, [17, 3])
        app.cards[17].runs.set.assert_called_once_with("30")
        app.cards[17].diff.set.assert_called_once_with("B")
        app._save_progress.assert_called_once()
        # Its runs are counted on #17 from now on.
        app._track("[12:05:00] Ward #17 Red Kagune Ward: 1/30 runs done · 1/31 in total")
        self.assertEqual(app.run_queue[0]["done"], 1)

    def test_the_queue_follows_two_queued_wards_the_game_swapped(self):
        app = MovingApp()
        app.order = [20, 17]
        app.run_queue = [{"ward": 20, "runs": 30, "diff": "B", "base": 0, "done": 0},
                         {"ward": 17, "runs": 10, "diff": "A", "base": 0, "done": 0}]
        # The bot moves each queued ward in turn, so the queue is half-swapped in between.
        app._track("[12:00:00] The Red Kagune Ward is now Ward #17 (it was Ward #20): playing it there.")
        app._track("[12:00:00] The Blue Kagune Ward is now Ward #20 (it was Ward #17): playing it there.")
        # The bot plays #17 (Red Kagune, 30 on B), then #20 (Blue Kagune, 10 on A): so does the app.
        self.assertEqual([(q["ward"], q["runs"], q["diff"]) for q in app.run_queue], [(17, 30, "B"), (20, 10, "A")])
        self.assertEqual(app.order, [17, 20])
        app.cards[17].runs.set.assert_called_with("30")
        app.cards[17].diff.set.assert_called_with("B")
        app.cards[20].runs.set.assert_called_with("10")
        app.cards[20].diff.set.assert_called_with("A")
        # The first run of the Red Kagune Ward counts for it, not for the Blue Kagune Ward.
        app._track("[12:05:00] Ward #17 Red Kagune Ward: 1/30 runs done · 1/40 in total")
        self.assertEqual([q["done"] for q in app.run_queue], [1, 0])
        self.assertEqual(app.run_pos, 0)

    def test_a_ward_gone_from_the_game_is_marked_skipped(self):
        app = MovingApp()
        app._track("[12:00:00] Ward #20 is no longer the Red Kagune Ward, and no ward is the "
                   "Red Kagune Ward now. Skipping it.")
        self.assertEqual(app.run_queue[0]["skipped"], "changed")


if __name__ == "__main__":
    unittest.main()
