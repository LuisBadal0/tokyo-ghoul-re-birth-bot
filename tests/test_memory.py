"""What the app loads costs memory: measured, and kept small.

Two things are invisible in what the bot does but show up in Task Manager:

- numpy's OpenBLAS keeps a buffer of about 32 MB for every thread it may use,
  one per core by default: about 490 MB of committed memory on a 16-core PC,
  for a program that never does matrix maths. tgbot sets OPENBLAS_NUM_THREADS
  to 1, unless you set it yourself.
- Every image search of a 1080x1920 screen takes about 100 MB while it runs,
  so the bot runs four at a time instead of one per core.

Offline: the imports read data/ and nothing else; no emulator, no network.
"""
import os
import subprocess
import sys
import unittest

from tgbot import bot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_python(code, **environment):
    """Run `code` in a new Python, so nothing this test imported is loaded yet."""
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
    env.update(environment)
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=300)
    return done.stdout.strip()


class BlasThreadTests(unittest.TestCase):
    def test_numpy_keeps_to_one_thread(self):
        threads = run_python("import os\n"
                             "import tgbot\n"
                             "print(os.environ['OPENBLAS_NUM_THREADS'])\n")
        self.assertEqual(threads, "1")

    def test_a_thread_count_you_set_is_kept(self):
        threads = run_python("import os\n"
                             "import tgbot\n"
                             "print(os.environ['OPENBLAS_NUM_THREADS'])\n",
                             OPENBLAS_NUM_THREADS="4")
        self.assertEqual(threads, "4")


class ImageSearchesAtOnceTests(unittest.TestCase):
    def test_the_bot_searches_a_few_images_at_a_time(self):
        self.assertEqual(bot._searches._max_workers, min(4, os.cpu_count() or 1))


if __name__ == "__main__":
    unittest.main()
