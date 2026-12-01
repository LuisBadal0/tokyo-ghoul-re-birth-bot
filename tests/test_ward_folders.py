"""Where the wards the bot updates are saved.

The exe saves them next to itself. It must never write into a data/wards
folder there: when the exe sits in the project folder, that is the shipped
data/wards, and the person's game would end up in the files the app ships
(and in what the tests read). Run from source, updates go into the shipped
data/wards on purpose, to commit.

Offline: paths.py is loaded as the exe and as source would load it.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from tgbot import paths, wards
from tests.test_capture_ward import SHIPPED_WARDS, use_folders


def load_paths(frozen, exe_dir=None, bundle=None):
    """A fresh copy of tgbot/paths.py, as the exe (frozen) or source sees it."""
    spec = importlib.util.spec_from_file_location("paths_as_loaded", paths.__file__)
    module = importlib.util.module_from_spec(spec)
    patches = []
    if frozen:
        patches = [mock.patch.object(sys, "frozen", True, create=True),
                   mock.patch.object(sys, "executable", os.path.join(exe_dir, "TokyoGhoulBot.exe")),
                   mock.patch.object(sys, "_MEIPASS", bundle, create=True)]
    for patch in patches:
        patch.start()
    try:
        spec.loader.exec_module(module)
    finally:
        for patch in patches:
            patch.stop()
    return module


class FolderTests(unittest.TestCase):
    def test_the_exe_never_writes_into_a_data_wards_folder_next_to_it(self):
        with tempfile.TemporaryDirectory() as project:
            os.makedirs(os.path.join(project, "data", "wards"))  # the exe built in the project folder
            p = load_paths(True, project, os.path.join(project, "_bundle"))
            shipped_here = os.path.join(project, "data", "wards")
            for name in ("USER_WARDS", "USER_WARD_CAPTURED", "USER_WARD_LABELS", "USER_WARD_HEADERS",
                         "USER_WARD_BANNERS"):
                with self.subTest(path=name):
                    where = os.path.normcase(os.path.abspath(getattr(p, name)))
                    self.assertFalse(where == os.path.normcase(shipped_here) or
                                     where.startswith(os.path.normcase(shipped_here) + os.sep), where)
            self.assertTrue(p.USER_WARDS.startswith(p.USER_DATA))  # still next to the exe

    def test_run_from_source_updates_go_into_the_shipped_wards(self):
        p = load_paths(False)
        self.assertTrue(p.same(p.USER_WARDS, p.WARDS))


class SourceRunTests(unittest.TestCase):
    def test_a_captured_json_in_the_shipped_folder_is_not_read_from_source(self):
        # Left there by an older exe that ran in the project folder: the
        # shipped wards.json is what source runs and tests go by.
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        shipped = os.path.join(folder, "wards")
        shutil.copytree(SHIPPED_WARDS, shipped)
        use_folders(self, shipped, shipped, folder)
        with open(os.path.join(shipped, "captured.json"), "w", encoding="utf-8") as f:
            json.dump({"20": {"name": "Blue Kagune Ward", "reward": "weapon mods"}}, f)
        with open(os.path.join(shipped, "wards.json"), encoding="utf-8") as f:
            want = json.load(f)["20"]["name"]
        self.assertEqual(wards.game_info()[20]["name"], want)


if __name__ == "__main__":
    unittest.main()
