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


class CaptureWardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.wards = os.path.join(folder, "wards")
        shutil.copytree(SHIPPED_WARDS, self.wards)
        for name, sub in (("WARDS", ""), ("WARD_INFO", "wards.json"), ("WARD_LABELS", "labels"),
                          ("WARD_HEADERS", "headers"), ("WARD_BANNERS", "banners"), ("WARD_TITLES", "titles")):
            patch = mock.patch.object(paths, name, os.path.join(self.wards, sub) if sub else self.wards)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(paths, "ROOT", folder)
        patch.start()
        self.addCleanup(patch.stop)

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
        self.assertIn("Still needed: run this again on Territory > Incident with ward #24 on screen.", lines)
        self.assertEqual(lines[-1], 'Added #24 "Red Quinque Ward" in wards/wards.json'.replace("/", os.sep))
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
        self.assertIn("Still needed: run this again on ward #24's screen.", lines)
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


if __name__ == "__main__":
    unittest.main()
