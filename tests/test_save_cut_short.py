"""A save cut short (a full disk, a power cut) keeps the file as it was:
the ward queue's progress and the wards the bot updated are never left
half-written, which loses them (and made every later ward update fail).

Offline: the files are in a throwaway folder, and the "full disk" is a stand-in
for open() that fails part-way through writing there.
"""
import builtins
import errno
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tgbot import app, capture_ward, paths, wards


class FullDisk:
    """open() for files in `folder` that fails after a few bytes are written,
    as on a full disk; every other open is the real one."""

    def __init__(self, folder):
        self.folder, self.real = os.path.normcase(os.path.abspath(folder)), builtins.open

    def __call__(self, file, mode="r", *args, **kwargs):
        handle = self.real(file, mode, *args, **kwargs)
        inside = os.path.normcase(os.path.abspath(file)).startswith(self.folder)
        return Filling(handle) if inside and any(m in mode for m in "wax") else handle


class Filling:
    """A file that takes 20 characters, then reports the disk full."""

    def __init__(self, handle):
        self.handle, self.room = handle, 20

    def write(self, data):
        if len(data) > self.room:
            self.handle.write(data[:self.room])
            self.handle.flush()
            self.room = 0
            raise OSError(errno.ENOSPC, "No space left on device")
        self.room -= len(data)
        return self.handle.write(data)

    def __getattr__(self, name):
        return getattr(self.handle, name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.handle.close()


class QueueWindow:
    """The parts of the window that save and read the queue's progress."""
    _save_progress = app.App._save_progress
    _load_progress = app.App._load_progress

    def __init__(self, done):
        self.run_queue = [{"ward": 20, "done": done}, {"ward": 3, "done": 0}]


class SaveCutShortTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def test_the_queues_progress_survives_a_save_cut_short(self):
        progress = os.path.join(self.folder, "progress.json")
        with mock.patch.object(paths, "PROGRESS", progress):
            QueueWindow(done=7)._save_progress()
            with mock.patch("builtins.open", FullDisk(self.folder)):
                QueueWindow(done=8)._save_progress()  # the disk is full: not saved
            self.assertEqual(QueueWindow(0)._load_progress(), ([20, 3], {20: 7, 3: 0}))
            QueueWindow(done=9)._save_progress()  # room again: saved
            self.assertEqual(QueueWindow(0)._load_progress(), ([20, 3], {20: 9, 3: 0}))
        self.assertEqual(os.listdir(self.folder), ["progress.json"])  # nothing left lying around

    def test_the_updated_wards_survive_a_save_cut_short(self):
        mine = os.path.join(self.folder, "updated-wards")
        captured = os.path.join(mine, "captured.json")
        # Next to the exe, as in the app: the log names the file relative to ROOT,
        # which may be on another drive than Temp.
        with mock.patch.multiple(paths, ROOT=self.folder, USER_WARDS=mine, USER_WARD_CAPTURED=captured):
            capture_ward.update_info(20, "Blue Quinque Ward", "weapon mods")
            with mock.patch("builtins.open", FullDisk(self.folder)), self.assertRaises(OSError):
                capture_ward.update_info(3, "Red Kagune Ward", "weapon mods")
            self.assertEqual(wards.game_info()[20]["name"], "Blue Quinque Ward")
            # The next update works, and keeps the earlier one.
            capture_ward.update_info(3, "Red Kagune Ward", "weapon mods")
            capture_ward.forget(9)
        with open(captured, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"3": {"name": "Red Kagune Ward", "reward": "weapon mods"},
                                            "9": {"gone": True},
                                            "20": {"name": "Blue Quinque Ward", "reward": "weapon mods"}})
        self.assertEqual(os.listdir(mine), ["captured.json"])


if __name__ == "__main__":
    unittest.main()
