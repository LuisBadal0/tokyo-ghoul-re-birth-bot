"""Where the bot's files live.

The released TokyoGhoulBot.exe carries everything it reads (rules, button
images, ward pictures) inside itself, so the exe works on its own and an
update brings new rules and images with it. What you change is kept in a
data/ folder next to the exe (created when needed), which updates never touch:
the app's last choices, the saved ward-queue progress and the wards the bot
updated from the game.

Run from source, both are the project's data/ folder.
"""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    ROOT = os.path.dirname(os.path.abspath(sys.executable))   # next to the exe
    BUNDLE = getattr(sys, "_MEIPASS", ROOT)                    # inside the exe
else:
    ROOT = BUNDLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Read-only: shipped with the app.
DATA = os.path.join(BUNDLE, "data")
RULES = os.path.join(DATA, "rules.json")          # screens every mode shares
MODES = os.path.join(DATA, "modes")               # one <mode>.json per --mode
TEMPLATES = os.path.join(DATA, "templates")       # button images, in subfolders
ICON = os.path.join(DATA, "icon.ico")             # window and exe icon
CHANGELOG = os.path.join(BUNDLE, "CHANGELOG.md")  # release notes, for "What's new"

WARDS = os.path.join(DATA, "wards")
WARD_INFO = os.path.join(WARDS, "wards.json")     # ward names and rewards shipped with the app
WARD_LABELS = os.path.join(WARDS, "labels")       # "#NN" in the Incident list
WARD_HEADERS = os.path.join(WARDS, "headers")     # "Ward #NN" on a ward's screen
WARD_DIGITS = os.path.join(WARDS, "digits")       # "#" and 0-9 as the game's 2.0 draws them (tgbot/glyphs.py)
COUNTER_DIGITS = os.path.join(WARD_DIGITS, "counter")  # "/" and 0-9 of a battle's Auto-repeat counter
WARD_BANNERS = os.path.join(WARDS, "banners")     # banner pictures for the app
WARD_TITLES = os.path.join(WARDS, "titles")       # "Kagune", "Quinque", ... cut from the banners
WARD_EVENTS = os.path.join(WARDS, "events")       # event banners, named: "One Who Devours - Toka.png"

# Yours: next to the exe, kept across updates.
USER_DATA = os.path.join(ROOT, "data")
SETTINGS = os.path.join(USER_DATA, "app_settings.json")    # the app's last choices
PROGRESS = os.path.join(USER_DATA, "progress.json")        # runs done in the ward queue, to continue
# Wards the bot updated from the game (a scan, or a run): what each is now
# (name, reward) and its pictures. They win over the shipped ones. The exe
# keeps them in data/updated-wards, never in a data/wards folder: next to an
# exe built in the project folder, that is the shipped one. Run from source
# they are the shipped files themselves, to commit.
USER_WARDS = os.path.join(USER_DATA, "updated-wards") if FROZEN else WARDS
USER_WARD_CAPTURED = os.path.join(USER_WARDS, "captured.json")
USER_WARD_LABELS = os.path.join(USER_WARDS, "labels")
USER_WARD_HEADERS = os.path.join(USER_WARDS, "headers")
USER_WARD_BANNERS = os.path.join(USER_WARDS, "banners")
UNKNOWN = os.path.join(ROOT, "unknown")           # screens the bot did not know


def ensure_folder(path):
    """Create the folder a file of yours goes in (an exe on its own has none yet)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)


def save_text(path, text):
    """Write `text` (UTF-8) to `path` in one step, creating its folder. The
    text goes to a file beside it first, which then takes its place: a save
    cut short (a full disk, a power cut) leaves the old file as it was, never
    half-written. Raises OSError like open() when it cannot be saved."""
    ensure_folder(path)
    temporary = f"{path}.{os.getpid()}.tmp"
    try:
        with open(temporary, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def same(a, b):
    """True when two paths are the same file or folder (run from source)."""
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
