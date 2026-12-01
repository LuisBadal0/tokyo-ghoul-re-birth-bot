"""The shipped rules, images and ward names load. Offline: no BlueStacks or
game needed."""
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


class WardOrderTests(unittest.TestCase):
    def test_wards_are_listed_by_colour_then_kind_then_the_rest(self):
        shipped = {
            "1": {"name": "Yellow Kagune Ward"}, "2": {"name": "Common Front"},
            "3": {"name": "Green Quinque Ward"}, "4": {"name": "Blue Kagune Ward"},
            "7": {"name": "Red Kagune Ward"}, "9": {"name": "Red Quinque Ward"},
            "11": {"name": "Growth Ward"}, "13": {"name": "Blue Quinque Ward"},
            "14": {"name": "Purple Kagune Ward"}, "17": {"name": "Green Kagune Ward"},
            "20": {"name": "Yellow Quinque Ward"}, "22": {"name": "Gold Ward"},
            "23": {"name": "Purple Quinque Ward"},
        }
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "wards.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(shipped, f)
            with mock.patch.object(paths, "WARD_INFO", path):
                order = wards.by_colour({int(n): {"name": "renamed"} for n in shipped})
        # Colour wards, then Gold (#22), Common Front (#2) and Growth (#11) in that order.
        self.assertEqual(order, [7, 9, 1, 20, 17, 3, 4, 13, 14, 23, 22, 2, 11])

    def test_event_and_other_wards_come_after_gold_common_front_and_growth(self):
        shipped = {
            "1": {"name": "One Who Devours: Toka"}, "5": {"name": "Red Quinque Ward"},
            "6": {"name": "Growth Ward"}, "8": {"name": "Common Front"},
            "12": {"name": "Event Ward"}, "16": {"name": "Gold Ward"},
            "30": {"name": "Purple Kagune Ward"}, "40": {"name": "Some New Ward"},
            "50": {"name": "One Who Devours: Kaneki"},
        }
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "wards.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(shipped, f)
            with mock.patch.object(paths, "WARD_INFO", path):
                order = wards.by_colour({int(n) for n in shipped})
        # Colour wards; Gold, Common Front, Growth; then everything else by number.
        self.assertEqual(order, [5, 30, 16, 8, 6, 1, 12, 40, 50])

    def test_the_shipped_wards_are_all_listed_once(self):
        shipped = wards._read(paths.WARD_INFO)
        self.assertEqual(sorted(wards.by_colour(shipped)), sorted(shipped))


if __name__ == "__main__":
    unittest.main()
