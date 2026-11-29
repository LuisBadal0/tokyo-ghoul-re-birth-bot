"""requirements.txt and the hash-locked requirements.lock agree.

CI and the exe install from requirements.lock. A pull request that bumps only
requirements.txt (as Dependabot's do) would pass CI on the old versions and
change nothing, so it fails here until the lock is regenerated with the
command in AGENTS.md.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"(?m)^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)")
LOCK_COMMAND = ("uv pip compile requirements.txt --generate-hashes --python-version 3.13 "
                "--python-platform windows --no-header -o requirements.lock")


def normalize(name):
    """Package names compare like pip does: case and - _ . do not matter."""
    return re.sub(r"[-_.]+", "-", name).lower()


def pins(text):
    return {normalize(name): version for name, version in PIN.findall(text)}


def mismatches(requirements, lock):
    """[(package, version in requirements.txt, version in the lock)] that disagree."""
    locked = pins(lock)
    return [(name, version, locked.get(name)) for name, version in pins(requirements).items()
            if locked.get(name) != version]


class DependencyPinTests(unittest.TestCase):
    def setUp(self):
        self.requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")

    def test_every_pin_matches_the_lock(self):
        found = mismatches(self.requirements, self.lock)
        self.assertEqual(found, [], "requirements.txt and requirements.lock disagree (package, txt, lock). "
                                    f"Regenerate the lock: {LOCK_COMMAND}")

    def test_requirements_pin_exact_versions(self):
        for line in self.requirements.splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                with self.subTest(line=line):
                    self.assertRegex(line, PIN, "pin every package with ==, so the lock decides nothing on its own")

    def test_every_locked_package_has_a_hash(self):
        for match in PIN.finditer(self.lock):
            following = self.lock[match.end():].split("\n", 2)
            with self.subTest(package=match.group(1)):
                self.assertGreater(len(following), 1)
                self.assertIn("--hash=sha256:", following[1], f"{match.group(0)} has no hash in requirements.lock")

    def test_a_bump_of_requirements_txt_alone_is_caught(self):
        # What a Dependabot pull request does: one version moves in requirements.txt only.
        current = pins(self.requirements)["numpy"]
        bumped = self.requirements.replace(f"numpy=={current}", "numpy==99.0.0")
        self.assertEqual(mismatches(bumped, self.lock), [("numpy", "99.0.0", current)])
        # The same version in both files, whatever the spelling of the name, is fine.
        self.assertEqual(mismatches("OpenCV_Python==1.0\n", "opencv-python==1.0 \\\n"), [])


if __name__ == "__main__":
    unittest.main()
