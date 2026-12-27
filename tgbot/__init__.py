"""Tokyo Ghoul: re Birth auto player for BlueStacks."""
import os

# Set before numpy is first imported, which importing any tgbot module does
# first, in the window and in the bot alike. numpy's OpenBLAS otherwise keeps
# a ~32 MB buffer for every thread it may use, one per CPU core: about 490 MB
# of committed memory on a 16-core PC (measured), for a program that matches
# button pictures and never does matrix maths. A value you set yourself wins.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# Also in packaging/version_info.txt and CHANGELOG.md; tests/test_version.py checks they match.
__version__ = "1.11.11"
