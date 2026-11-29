"""The shipped rules, images and ward names load, and your renamed wards
survive an update. Offline: no BlueStacks or game needed."""
import json
import os
import tempfile
import unittest
from unittest import mock

from tgbot import bot, paths, selftest, wards
from tgbot.vision import load_templates


class DataTests(unittest.TestCase):
    def test_every_mode_loads_and_its_images_exist(self):
        templates = load_templates()
        self.assertTrue(templates)
        for mode in bot.modes():
            with self.subTest(mode=mode):
                rules = bot.load_rules(paths.RULES, mode)["rules"]
                self.assertTrue(rules)
                missing = {r["template"] for r in rules} - set(templates)
                self.assertFalse(missing, f"rules use images that are not in data/templates: {missing}")

    def test_self_test_checks_pass(self):
        self.assertGreater(selftest.checks()["templates"], 0)

    def test_ward_queue_is_parsed(self):
        self.assertEqual(wards.parse_queue(["14:30", "2:5:b"], "A"),
                         [{"ward": 14, "runs": 30, "difficulty": "A"}, {"ward": 2, "runs": 5, "difficulty": "B"}])
        with self.assertRaises(SystemExit):
            wards.parse_queue(["14"], "A")


class RenamedWardsTests(unittest.TestCase):
    def test_your_names_are_kept_and_new_wards_still_appear(self):
        with tempfile.TemporaryDirectory() as folder:
            mine = os.path.join(folder, "data", "wards", "wards.json")
            shipped = wards._read(paths.WARD_INFO)
            first = sorted(shipped)[0]
            with mock.patch.object(paths, "USER_WARD_INFO", mine):
                os.makedirs(os.path.dirname(mine))
                with open(mine, "w", encoding="utf-8") as f:
                    json.dump({str(first): {"name": "My ward"}, "999": {"name": "Gone ward"}}, f)
                info = wards.load_info()
                self.assertEqual(info[first]["name"], "My ward")
                self.assertNotIn(999, info)  # only wards the app ships are listed
                self.assertEqual(set(info), set(shipped))
                wards.save_info(info)  # saving goes to your file, not the shipped one
                self.assertEqual(wards._read(mine)[first]["name"], "My ward")


if __name__ == "__main__":
    unittest.main()
