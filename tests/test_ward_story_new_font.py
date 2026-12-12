"""The ward queue and Story play with the game's new font.

The game came to draw its text in a new typeface. The bot knew the Incident
list, the ward screen, the team screen, the chapter map and the stages by
their old labels, so a ward queue went between the map and the list for ever
and Story waited on the chapter map. The new pictures are saved as
"<name>@2-font.png" next to the old ones (tgbot/vision.py), and the new "#"
and digits next to the old in data/wards/digits.

The Auto-repeat counter in battle ("3/10 ON") is new too: yellow, in one of
two styles. The bot missed the runs the game went through by itself, so after
a block of 10 it played more.

The fixtures are strips of the real screens, placed where the game shows them
(no player data). Offline: nothing is tapped.
"""
import contextlib
import io
import os
import unittest

import cv2
import numpy as np

from tgbot import bot, capture_ward, paths, story, wards
from tgbot.vision import load_templates, looks

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TEMPLATES = load_templates()
DETAILS = looks(TEMPLATES, "incident_details")

# (fixture, where it starts on the 1080x1920 screen, mode, the rule that should act)
SCREENS = [
    ("incident_list_top", 202, "ward", "incident_list"),
    ("incident_list_top", 202, "scan", "scan_list"),
    ("incident_list_end", 202, "ward", "incident_list"),
    ("ward_screen", 1000, "ward", "ward_start"),
    ("ward_screen", 1000, "scan", "scan_ward"),
    ("ward_team_autorepeat_off", 1490, "ward", "begin_battle"),
    ("ward_team_autorepeat_on", 1490, "ward", "begin_battle"),
    ("ward_team_autorepeat_off", 1490, "story", "begin_battle"),
    ("autorepeat_summary", 0, "ward", "autorepeat_summary"),
    ("story_map_normal", 300, "story", "chapter_map"),
    ("story_map_hell", 300, "story", "chapter_map"),  # Normal not selected
    ("story_episode", 860, "story", "episode_finished"),
]


def picture(name):
    return cv2.imread(os.path.join(FIXTURES, f"font2_{name}.png"))


def screen(name, top):
    shown = np.zeros((1920, 1080, 3), np.uint8)
    part = picture(name)
    shown[top:top + part.shape[0], :part.shape[1]] = part
    return shown


def queue(*items, autorepeat=False):
    with contextlib.redirect_stdout(io.StringIO()):
        return wards.Wards(TEMPLATES, list(items), "C", autorepeat=autorepeat)


class NewFontRuleTests(unittest.TestCase):
    def test_each_screen_is_acted_on_by_its_own_rule(self):
        for name, top, mode, want in SCREENS:
            with self.subTest(screen=name, mode=mode):
                cfg = bot.load_rules(paths.RULES, mode)
                found = bot.match_rule(screen(name, top), cfg["rules"], TEMPLATES, cfg["threshold"], {})
                self.assertIsNotNone(found)
                self.assertEqual(found[1], want)

    def test_a_stage_not_cleared_yet_is_played(self):
        # The real strip with its "Clear" badge painted over: this account had every stage cleared.
        shown = screen("story_episode", 860)
        shown[860:960, 100:260] = (255, 255, 255)
        cfg = bot.load_rules(paths.RULES, "story")
        found = bot.match_rule(shown, cfg["rules"], TEMPLATES, cfg["threshold"], {})
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "play_next_stage")


class NewFontWardTests(unittest.TestCase):
    def rows(self, name):
        labels, _ = wards.load_pictures()
        return [(dy, ward) for dy, ward, _ in wards.list_rows(screen(name, 202), DETAILS, labels)]

    def test_each_row_of_the_list_reads_as_its_ward(self):
        # #20 yellow on red (highlighted), #23 and #16 small, #22 and #8 big
        self.assertEqual([ward for _, ward in self.rows("incident_list_top")], [20, 23, 22, 16, 8])
        # the first row's number is above the list's edge or in the big style
        self.assertEqual([ward for _, ward in self.rows("incident_list_end")][-4:], [10, 1, 4, 3])

    def test_the_ward_screen_reads_as_its_ward(self):
        for ward in (6, 16, 20):
            with self.subTest(ward=ward):
                self.assertEqual(wards.header_number(screen(f"ward_{ward}", 300)), ward)

    def test_capturing_a_ward_knows_the_screen_and_refuses_another_wards(self):
        self.assertEqual(capture_ward.which_screen(screen("ward_screen", 1000), TEMPLATES), "ward")
        self.assertEqual(capture_ward.which_screen(screen("incident_list_top", 202), TEMPLATES), "incident")
        capture_ward.ward_pictures(screen("ward_16", 300), 16, force=True)
        with self.assertRaises(capture_ward.CaptureError):
            capture_ward.ward_pictures(screen("ward_16", 300), 6, force=True)


class NewFontAutoRepeatTests(unittest.TestCase):
    def counter(self, n):
        """A battle of a block showing "n/10 ON"."""
        shown = np.zeros((1920, 1080, 3), np.uint8)
        shown[1755:1825, 880:1080] = picture("autorepeat_counters")[70 * (n - 1):70 * n]
        return shown

    def test_the_button_reads_on_and_off(self):
        w = queue("11:20", autorepeat=True)
        self.assertEqual(w.autorepeat_state(screen("ward_team_autorepeat_off", 1490)), "off")
        self.assertEqual(w.autorepeat_state(screen("ward_team_autorepeat_on", 1490)), "on")

    def test_every_run_on_the_counter_is_read(self):
        # As the game drew them: 2, 4 and 5 in the dull style, the others bright.
        w = queue("11:10", autorepeat=True)
        self.assertEqual([w.battle_count(self.counter(n)) for n in range(1, 11)], list(range(1, 11)))

    def test_every_run_is_read_in_the_other_style_too(self):
        # The dull style is the bright one at 0.78 of its size with light and
        # dark swapped; drawn here from the real counter in the style it was not seen in.
        w = queue("11:10", autorepeat=True)
        for n in range(1, 11):
            with self.subTest(run=n):
                x1, y1, x2, y2 = wards.COUNTER_TEXT
                shown = self.counter(n)
                text = 255 - shown[y1:y2, x1:x2, 1]
                scale = 1 / 0.78 if n in (2, 4, 5) else 0.78
                text = cv2.resize(text, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                pad = [max(0, want - have + 1) // 2 for want, have in zip((y2 - y1, x2 - x1), text.shape)]
                text = cv2.copyMakeBorder(text, pad[0], pad[0], pad[1], pad[1], cv2.BORDER_REPLICATE)
                top, left = (text.shape[0] - (y2 - y1)) // 2, (text.shape[1] - (x2 - x1)) // 2
                shown[y1:y2, x1:x2] = text[top:top + y2 - y1, left:left + x2 - x1, None]
                self.assertEqual(w.battle_count(shown), n)

    def test_a_battle_without_the_counter_reads_as_none(self):
        w = queue("11:10", autorepeat=True)
        for level in (0, 60, 255):
            self.assertIsNone(w.battle_count(np.full((1920, 1080, 3), level, np.uint8)))
        noise = np.random.default_rng(1).integers(0, 255, (1920, 1080, 3), np.uint8)
        self.assertIsNone(w.battle_count(noise))

    def test_the_summary_counts_the_whole_block(self):
        w = queue("11:10", autorepeat=True)
        with contextlib.redirect_stdout(io.StringIO()):
            w.begin_battle(screen("ward_team_autorepeat_on", 1490), cleared=0)
            self.assertTrue(w.in_block)
            self.assertEqual(w.autorepeat_battle(self.counter(9), 4), 8)  # runs missed in between
            self.assertEqual(w.autorepeat_done(8), 10)


class NewFontStoryTests(unittest.TestCase):
    def test_the_selected_difficulty_is_read(self):
        self.assertEqual(story.selected_story_difficulty(screen("story_map_normal", 300)), "normal")
        self.assertEqual(story.selected_story_difficulty(screen("story_map_hell", 300)), "hell")


if __name__ == "__main__":
    unittest.main()
