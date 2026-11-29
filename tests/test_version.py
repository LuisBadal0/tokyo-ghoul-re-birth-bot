"""Every file that stores the version agrees, and CHANGELOG.md is in shape."""
import re
import unittest
from pathlib import Path

from tgbot import __version__

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_is_one_the_updater_accepts(self):
        # A release whose version the app's updater rejects could never be installed by it.
        from tgbot import updater
        self.assertRegex(__version__, updater.VERSION)

    def test_version_info_matches(self):
        text = (ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8")
        numbers = ",".join(__version__.split(".")) + ",0"
        self.assertIn(f"filevers=({numbers})", text)
        self.assertIn(f"prodvers=({numbers})", text)
        self.assertIn(f"StringStruct('FileVersion','{__version__}.0')", text)
        self.assertIn(f"StringStruct('ProductVersion','{__version__}')", text)

    def test_changelog_has_unreleased_and_this_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^## \[Unreleased\]\s*$")
        self.assertRegex(text, rf"(?m)^## \[{re.escape(__version__)}\] - \d{{4}}-\d{{2}}-\d{{2}}\s*$")


if __name__ == "__main__":
    unittest.main()
