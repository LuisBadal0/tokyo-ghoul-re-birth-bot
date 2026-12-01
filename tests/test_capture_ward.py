"""python -m tgbot.capture_ward saves a ward's pictures where the bot reads
them, and refuses screens that would teach it the wrong ward.

Offline: screens are built from the shipped pictures and saved into a
throwaway copy of data/wards; the emulator is never used.
"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from tgbot import banner, capture_ward, paths, wards
from tgbot.vision import load_numbered, load_templates

TEMPLATES = load_templates()
SHIPPED_WARDS = paths.WARDS


def paste(screen, image, x, y):
    screen[y:y + image.shape[0], x:x + image.shape[1]] = image


def noise(h, w, seed):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3), dtype=np.uint8)


def ward_screen(header, banner_image):
    """A 1080x1920 ward screen with this header and banner."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    paste(screen, TEMPLATES["ward_difficulty"], 45, 1030)
    x1, y1, _, _ = capture_ward.HEADER_BOX
    paste(screen, header, x1, y1)
    x1, y1, _, _ = banner.BOX
    paste(screen, banner_image, x1, y1)
    return screen


def shining(image):
    """The banner under a streak of light: the same ward, not the same picture."""
    light = image.copy()
    cv2.fillPoly(light, [np.array([[300, 0], [390, 0], [390, 136], [200, 136]])], (255, 255, 255))
    return cv2.addWeighted(light, 0.7, image, 0.3, 0)


LABEL_AT = (12, 22)  # where a label sits inside the area the bot reads, for these screens


def incident_screen(rows):
    """The Incident list with one row per label image, top to bottom."""
    screen = np.zeros((1920, 1080, 3), np.uint8)
    paste(screen, TEMPLATES["incident_title"], 400, 300)
    details = TEMPLATES["incident_details"]
    for i, label in enumerate(rows):
        dy = wards.LIST_TOP + 120 + i * 180
        paste(screen, details, 680, dy - details.shape[0] // 2)
        paste(screen, label, 70 + LABEL_AT[0], dy - 80 + LABEL_AT[1])
    return screen


def use_folders(test, shipped, mine, root):
    """Point the shipped ward files at `shipped` and yours at `mine` (the same
    folder when run from source, apart in the exe) for the length of a test."""
    names = {"WARDS": "", "WARD_INFO": "wards.json", "WARD_LABELS": "labels", "WARD_HEADERS": "headers",
             "WARD_BANNERS": "banners", "WARD_TITLES": "titles"}
    mine_names = {"USER_WARDS": "", "USER_WARD_INFO": "wards.json", "USER_WARD_CAPTURED": "captured.json",
                  "USER_WARD_LABELS": "labels", "USER_WARD_HEADERS": "headers", "USER_WARD_BANNERS": "banners"}
    patches = [mock.patch.object(paths, k, os.path.join(shipped, v) if v else shipped) for k, v in names.items()]
    patches += [mock.patch.object(paths, k, os.path.join(mine, v) if v else mine) for k, v in mine_names.items()]
    patches.append(mock.patch.object(paths, "ROOT", root))
    for patch in patches:
        patch.start()
        test.addCleanup(patch.stop)


class CaptureWardTests(unittest.TestCase):
    """Run from source: your wards folder is the project's data/wards."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.wards = os.path.join(folder, "wards")
        shutil.copytree(SHIPPED_WARDS, self.wards)
        use_folders(self, self.wards, self.wards, folder)

    def capture(self, screen, ward, **kw):
        return capture_ward.capture(screen, ward, templates=TEMPLATES, **kw)

    def info(self):
        with open(paths.WARD_INFO, encoding="utf-8") as f:
            return json.load(f)

    def picture(self, folder, ward):
        return cv2.imread(os.path.join(self.wards, folder, f"{ward}.png"), cv2.IMREAD_COLOR)

    # ---------- the ward screen ----------

    def test_a_wards_own_screen_saves_the_same_pictures_the_bot_reads(self):
        header, picture = load_numbered(paths.WARD_HEADERS)[20], banner.saved_banner(20)
        before = self.info()
        self.capture(ward_screen(header, picture), 20)
        np.testing.assert_array_equal(self.picture("headers", 20), header)
        np.testing.assert_array_equal(self.picture("banners", 20), picture)
        self.assertEqual(self.info(), before)  # no --name: wards.json is left alone
        screen = ward_screen(self.picture("headers", 20), self.picture("banners", 20))
        self.assertEqual(wards.ward_on_screen(screen, load_numbered(paths.WARD_HEADERS)), 20)

    def test_another_wards_screen_is_refused(self):
        screen = ward_screen(load_numbered(paths.WARD_HEADERS)[3], banner.saved_banner(3))
        with self.assertRaisesRegex(capture_ward.CaptureError, "ward #3's screen, not #20's"):
            self.capture(screen, 20)

    def test_an_event_banner_on_a_ward_is_refused_unless_forced(self):
        # Ward #14 showing the "One Who Devours" banner saved as #11.
        screen = ward_screen(load_numbered(paths.WARD_HEADERS)[14], banner.saved_banner(11))
        with self.assertRaisesRegex(capture_ward.CaptureError, "ward #11's saved banner: probably an event"):
            self.capture(screen, 14)
        np.testing.assert_array_equal(self.picture("banners", 14), banner.saved_banner(14))  # untouched
        lines = self.capture(screen, 14, force=True)
        self.assertTrue(lines[0].startswith("Warning: The banner reads as a red banner"))
        np.testing.assert_array_equal(self.picture("banners", 14), banner.saved_banner(11))

    def test_a_ward_that_changed_gets_its_new_name_and_banner(self):
        # #20 Red Kagune becomes a Blue Quinque ward.
        new = shining(banner.saved_banner(3))
        self.capture(ward_screen(load_numbered(paths.WARD_HEADERS)[20], new), 20, name="Blue Quinque Ward")
        self.assertEqual(self.info()["20"], {"name": "Blue Quinque Ward", "reward": "weapon mods"})
        np.testing.assert_array_equal(self.picture("banners", 20), new)

    def test_a_name_that_does_not_match_the_banner_is_refused(self):
        new = shining(banner.saved_banner(3))  # Blue Quinque
        with self.assertRaisesRegex(capture_ward.CaptureError, "reads as Blue Quinque, but the name says Red"):
            self.capture(ward_screen(load_numbered(paths.WARD_HEADERS)[20], new), 20, name="Red Kagune Ward")

    def test_a_new_ward_needs_a_name_before_anything_is_saved(self):
        screen = ward_screen(noise(45, 195, 1), shining(banner.saved_banner(22)))
        with self.assertRaisesRegex(capture_ward.CaptureError, "Ward #24 is new: give it a name"):
            self.capture(screen, 24)
        self.assertFalse(os.path.exists(os.path.join(self.wards, "banners", "24.png")))

    def test_a_new_ward_is_saved_and_listed_in_order(self):
        header = noise(45, 195, 1)
        lines = self.capture(ward_screen(header, shining(banner.saved_banner(22))), 24,
                             name="Red Quinque Ward", reward="weapon mods")
        np.testing.assert_array_equal(self.picture("headers", 24), header)
        self.assertIn("Still needed: capture again on Territory > Incident with ward #24 on screen.", lines)
        self.assertEqual(lines[-1], 'Added #24 "Red Quinque Ward" in wards/wards.json')
        info = self.info()
        self.assertEqual(list(info), sorted(info, key=int))
        self.assertEqual(info["24"], {"name": "Red Quinque Ward", "reward": "weapon mods"})
        with open(paths.WARD_INFO, encoding="utf-8", newline="") as f:
            text = f.read()
        self.assertNotIn("\r", text)
        with open(os.path.join(SHIPPED_WARDS, "wards.json"), encoding="utf-8") as f:
            shipped = json.load(f)
        self.assertEqual({k: v for k, v in info.items() if k != "24"}, shipped)  # the rest is untouched

    def test_another_screen_is_refused(self):
        with self.assertRaisesRegex(capture_ward.CaptureError, "Open the ward's screen"):
            self.capture(np.zeros((1920, 1080, 3), np.uint8), 20)

    def test_a_screenshot_of_the_wrong_size_is_refused(self):
        with self.assertRaisesRegex(capture_ward.CaptureError, "1080x1920"):
            self.capture(np.zeros((960, 540, 3), np.uint8), 20)

    # ---------- the Incident list ----------

    def test_the_new_rows_label_is_cut_where_the_known_labels_are(self):
        labels = load_numbered(paths.WARD_LABELS)
        new = noise(50, 115, 2)
        lines = self.capture(incident_screen([labels[3], new, labels[20]]), 24, name="Red Quinque Ward")
        np.testing.assert_array_equal(self.picture("labels", 24), new)
        self.assertIn("Still needed: capture again on ward #24's screen.", lines)
        # The bot now finds ward #24 on that list, and still finds the others.
        found = wards.visible_wards(incident_screen([labels[3], new, labels[20]]), TEMPLATES["incident_details"],
                                    load_numbered(paths.WARD_LABELS))
        self.assertEqual(sorted(found), [3, 20, 24])

    def test_two_unknown_rows_are_refused(self):
        labels = load_numbered(paths.WARD_LABELS)
        screen = incident_screen([labels[3], noise(50, 115, 2), noise(50, 115, 3)])
        with self.assertRaisesRegex(capture_ward.CaptureError, "2 rows show wards the bot does not know"):
            self.capture(screen, 24, name="Red Quinque Ward")

    def test_an_unknown_row_needs_a_known_one_beside_it(self):
        with self.assertRaisesRegex(capture_ward.CaptureError, "a ward the bot knows shows too"):
            self.capture(incident_screen([noise(50, 115, 2)]), 24, name="Red Quinque Ward")

    def test_a_list_without_the_new_ward_is_refused(self):
        labels = load_numbered(paths.WARD_LABELS)
        with self.assertRaisesRegex(capture_ward.CaptureError, "Scroll until ward #24 shows"):
            self.capture(incident_screen([labels[3], labels[20]]), 24, name="Red Quinque Ward")

    def test_a_ward_whose_label_is_known_is_not_saved_again(self):
        labels = load_numbered(paths.WARD_LABELS)
        with self.assertRaisesRegex(capture_ward.CaptureError, "#20's label is already saved"):
            self.capture(incident_screen([labels[3], labels[20], noise(50, 115, 2)]), 20)


class CapturedInTheExeTests(unittest.TestCase):
    """In the exe the shipped wards are inside it: captures go next to the
    exe, win over the shipped pictures and names, and the bot and the app
    use them."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.shipped = os.path.join(folder, "bundle", "wards")
        shutil.copytree(SHIPPED_WARDS, self.shipped)
        self.mine = os.path.join(folder, "data", "wards")
        use_folders(self, self.shipped, self.mine, folder)
        with open(os.path.join(self.shipped, "wards.json"), "rb") as f:
            self.shipped_json = f.read()

    def capture(self, screen, ward, **kw):
        return capture_ward.capture(screen, ward, templates=TEMPLATES, **kw)

    def test_a_changed_ward_is_saved_next_to_the_exe_and_used_by_the_bot(self):
        new = shining(banner.saved_banner(3))  # #20 Red Kagune is now Blue Quinque
        screen = ward_screen(load_numbered(paths.WARD_HEADERS)[20], new)
        lines = self.capture(screen, 20, name="Blue Quinque Ward")
        self.assertEqual(lines, ["Saved data/wards/headers/20.png", "Saved data/wards/banners/20.png",
                                 'Updated #20 "Blue Quinque Ward" in data/wards/captured.json'])
        with open(os.path.join(self.shipped, "wards.json"), "rb") as f:
            self.assertEqual(f.read(), self.shipped_json)  # the exe's own files are never written
        np.testing.assert_array_equal(banner.saved_banner(20), new)
        self.assertEqual(wards.game_info()[20], {"name": "Blue Quinque Ward", "reward": "weapon mods"})
        self.assertEqual(wards.load_info()[20]["name"], "Blue Quinque Ward")
        # The bot now expects Blue Quinque on #20: its new banner is not a change.
        bot = wards.Wards(TEMPLATES, ["20:1"], "A")
        self.assertEqual(bot.shipped[20], "Blue Quinque Ward")
        self.assertFalse(bot.ward_changed(screen, 20)[0])

    def test_a_name_you_gave_the_ward_is_kept(self):
        os.makedirs(self.mine)
        with open(paths.USER_WARD_INFO, "w", encoding="utf-8") as f:
            json.dump({"20": {"name": "My farm"}}, f)
        self.capture(ward_screen(load_numbered(paths.WARD_HEADERS)[20], shining(banner.saved_banner(3))), 20,
                     name="Blue Quinque Ward")
        self.assertEqual(wards.load_info()[20]["name"], "My farm")
        self.assertEqual(wards.game_info()[20]["name"], "Blue Quinque Ward")

    def test_the_old_name_the_app_saved_gives_way_to_the_new_one(self):
        # The app saves every card's name, so #20's old name is in your file
        # as if you had chosen it.
        os.makedirs(self.mine)
        with open(paths.USER_WARD_INFO, "w", encoding="utf-8") as f:
            json.dump({"20": {"name": "Red Kagune Ward"}, "3": {"name": "Blue Quinque Ward"}}, f)
        self.capture(ward_screen(load_numbered(paths.WARD_HEADERS)[20], shining(banner.saved_banner(3))), 20,
                     name="Blue Quinque Ward")
        self.assertEqual(wards.load_info()[20]["name"], "Blue Quinque Ward")
        with open(paths.USER_WARD_INFO, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"3": {"name": "Blue Quinque Ward"}})  # the others stay

    def test_a_new_ward_is_listed_and_found_on_the_incident_list(self):
        header, label = noise(45, 195, 1), noise(50, 115, 2)
        picture = shining(banner.saved_banner(22))
        self.capture(ward_screen(header, picture), 24, name="Red Quinque Ward", reward="weapon mods")
        labels = load_numbered(paths.WARD_LABELS)
        lines = self.capture(incident_screen([labels[3], label]), 24)
        self.assertEqual(lines, ["Saved data/wards/labels/24.png"])
        self.assertIn(24, wards.load_info())
        self.assertIn(24, wards.by_colour(wards.load_info()))
        bot = wards.Wards(TEMPLATES, ["24:1"], "A")
        self.assertEqual(wards.ward_on_screen(ward_screen(header, picture), bot.headers), 24)
        self.assertEqual(sorted(wards.visible_wards(incident_screen([labels[3], label]),
                                                    TEMPLATES["incident_details"], bot.labels)), [3, 24])
        self.assertFalse(bot.ward_changed(ward_screen(header, picture), 24)[0])

    def test_the_command_prints_its_problems_for_the_app(self):
        screen = os.path.join(paths.ROOT, "screen.png")
        cv2.imwrite(screen, ward_screen(load_numbered(paths.WARD_HEADERS)[14], banner.saved_banner(11)))
        with mock.patch("builtins.print") as shown, self.assertRaises(SystemExit) as done:
            capture_ward.main(["14", "--screen", screen])
        self.assertEqual(done.exception.code, 1)
        self.assertTrue(shown.call_args.args[0].startswith("Error: The banner is ward #11's saved banner"))
        with mock.patch("builtins.print") as shown:
            capture_ward.main(["14", "--screen", screen, "--force"])
        self.assertEqual(shown.call_args.args[0], "Saved data/wards/banners/14.png")


if __name__ == "__main__":
    unittest.main()
