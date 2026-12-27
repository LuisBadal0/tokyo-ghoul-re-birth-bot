"""What's new: the CHANGELOG.md section for a version, read and laid out the
way the app shows it. Offline."""
import unittest

from tgbot import __version__, release_notes

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Not released yet.

## [1.2.0] - 2026-11-30

### Changed

- The ward list is grouped by **colour**, then
  the rest, in `data/wards`.

### Fixed

- See the [release page](https://example.invalid) for more.

## [1.1.0] - 2026-11-29

First release.

- Plays the story.
"""


class SectionTests(unittest.TestCase):
    def test_reads_only_this_versions_section(self):
        notes = release_notes.section(CHANGELOG, "1.2.0")
        self.assertTrue(notes.startswith("### Changed"))
        self.assertIn("See the [release page]", notes)
        self.assertNotIn("Not released yet", notes)
        self.assertNotIn("Plays the story", notes)

    def test_reads_the_last_section_and_windows_line_endings(self):
        self.assertEqual(release_notes.section(CHANGELOG.replace("\n", "\r\n"), "1.1.0"),
                         "First release.\n\n- Plays the story.")

    def test_no_section_gives_none(self):
        self.assertIsNone(release_notes.section(CHANGELOG, "9.9.9"))
        self.assertIsNone(release_notes.section(CHANGELOG, "1.2"))  # not a prefix match of 1.2.0
        self.assertIsNone(release_notes.section("## [2.0.0] - 2026-01-01\n\n", "2.0.0"))

    def test_the_shipped_changelog_has_notes_for_this_version(self):
        blocks = release_notes.parse(release_notes.for_version(__version__))
        self.assertTrue(any(kind == "bullet" for kind, _ in blocks))

    def test_a_missing_changelog_gives_none(self):
        self.assertIsNone(release_notes.for_version(__version__, path="does-not-exist.md"))


class ParseTests(unittest.TestCase):
    def test_headings_bullets_and_inline_styles(self):
        blocks = release_notes.parse(release_notes.section(CHANGELOG, "1.2.0"))
        self.assertEqual(blocks, [
            ("heading", [("Changed", "")]),
            ("bullet", [("The ward list is grouped by ", ""), ("colour", "bold"),
                        (", then the rest, in ", ""), ("data/wards", "code"), (".", "")]),
            ("heading", [("Fixed", "")]),
            ("bullet", [("See the ", ""), ("release page", ""), (" for more.", "")]),
        ])

    def test_paragraphs_stay_apart_from_bullets(self):
        blocks = release_notes.parse("First release.\n\n- Plays the story.\n- Plays wards.")
        self.assertEqual([k for k, _ in blocks], ["paragraph", "bullet", "bullet"])


if __name__ == "__main__":
    unittest.main()
