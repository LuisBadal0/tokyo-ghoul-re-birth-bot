"""Reading a ward's banner, to notice when the game changed what a ward is.

The ward screen shows the ward's banner at the top right, the same 390x136
picture as data/wards/banners/NN.png. From a banner this reads:

- its colour: the main colour of the background, leaving out the white text
  and the dark parts (red, yellow, green, blue or purple);
- its kind: the title compared with data/wards/titles/ (Kagune, Quinque,
  Growth, Gold, Common Front), cut from the banners, so it does not depend on
  the ward number.

What a ward should be comes from its name in the game (wards.game_info:
"Red Kagune Ward" is red and Kagune). A ward counts as changed only when two things agree:
the banner no longer looks like the saved picture, and the colour or kind read
from it is not the expected one. Banners have moving effects that can lower
the picture's score, so the picture alone is not enough.
"""
import os

import cv2

from . import paths

# Where the banner is on the ward screen (x1, y1, x2, y2), measured in the game.
BOX = (644, 323, 1034, 459)
TITLE_AREA = (0, 0, 300, 115)  # where a title can be, inside the banner

COLOURS = ("red", "yellow", "green", "blue", "purple")
KINDS = ("kagune", "quinque", "growth", "gold", "common front")

# Hue (OpenCV, 0-180) where each colour ends; red also wraps around at 165.
HUE_ENDS = ((12, "red"), (35, "yellow"), (85, "green"), (125, "blue"), (165, "purple"), (181, "red"))

SAME_PICTURE = 0.9  # a banner scores about 1.0 against its own picture, at most 0.9 against another
# The game opens a ward's screen before its banner arrives and shows a loading
# spinner on black in its place for a moment. Dark (V under 40) is 99% of the
# spinner, and at most 21% of any banner, the events' included.
LOADING_DARK = 0.5
TITLE_MATCH = 0.65  # the right title scores 0.84 or more, wrong ones and other banners under 0.55


def crop(screen):
    x1, y1, x2, y2 = BOX
    return screen[y1:y2, x1:x2]


def loading(banner):
    """Whether the banner has not arrived yet (the game shows a spinner on black)."""
    v = cv2.cvtColor(banner, cv2.COLOR_BGR2HSV)[:, :, 2]
    return float((v < 40).mean()) > LOADING_DARK


def colour(banner):
    """The banner's main colour, or None if it has almost no colour."""
    hsv = cv2.cvtColor(banner, cv2.COLOR_BGR2HSV)
    coloured = (hsv[:, :, 1] > 90) & (hsv[:, :, 2] > 90)  # not white text, not dark
    hues = hsv[:, :, 0][coloured]
    if hues.size < banner.shape[0] * banner.shape[1] // 10:
        return None
    counts = {}
    start = 0
    for end, name in HUE_ENDS:
        counts[name] = counts.get(name, 0) + int(((hues >= start) & (hues < end)).sum())
        start = end
    return max(counts, key=counts.get)


def _title_image(image):
    # The text is white (or pale gold) on a coloured background: the darkest
    # channel keeps the text bright and turns any colour dark.
    return image.min(axis=2)


def load_titles(folder=paths.WARD_TITLES):
    """{kind: title image} from data/wards/titles (common_front.png -> "common front")."""
    titles = {}
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f.endswith(".png"):
                image = cv2.imread(os.path.join(folder, f), cv2.IMREAD_COLOR)
                if image is not None:
                    titles[f[:-4].replace("_", " ")] = _title_image(image)
    return titles


def kind(banner, titles):
    """Which title the banner has ("kagune", ...), or None if none fits."""
    x1, y1, x2, y2 = TITLE_AREA
    area = _title_image(banner[y1:y2, x1:x2])
    scores = {k: float(cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED).max()) for k, t in titles.items()}
    best = max(scores, key=scores.get, default=None)
    return best if best is not None and scores[best] >= TITLE_MATCH else None


def expected(name):
    """(colour, kind) a ward's name promises; either may be None."""
    words = name.lower()
    return (next((c for c in COLOURS if c in words.split()), None),
            next((k for k in KINDS if k in words), None))


def describe(seen_colour, seen_kind):
    """ "Blue Quinque", "Gold", "Blue banner" ... for the log."""
    if seen_kind in ("kagune", "quinque"):
        return f"{seen_colour.title()} {seen_kind.title()}" if seen_colour else seen_kind.title()
    if seen_kind:
        return seen_kind.title()
    return f"a {seen_colour} banner" if seen_colour else "an unknown banner"


def same_picture(banner, saved):
    return float(cv2.matchTemplate(banner, saved, cv2.TM_CCOEFF_NORMED).max()) >= SAME_PICTURE


def check(banner, saved, name, titles):
    """Whether the ward on screen is no longer `name`: (changed, what it looks like).

    banner: the banner on screen; saved: the ward's banner picture (or None);
    name: the ward's game name. Without a saved picture or a name, nothing can
    be compared and it never counts as changed. An event ward's name says no
    colour or title: it changed once its banner has a ward title again.
    """
    want_colour, want_kind = expected(name or "")
    seen_colour, seen_kind = colour(banner), kind(banner, titles)
    seen = describe(seen_colour, seen_kind)
    if saved is None or saved.shape != banner.shape or not name:
        return False, seen
    if same_picture(banner, saved):
        return False, seen
    if not (want_colour or want_kind):
        # An event ward ("One Who Devours: Toka"): it changed once its banner
        # is a normal ward's again, with a ward title.
        return seen_kind is not None, seen
    wrong = (want_colour and seen_colour != want_colour) or (want_kind and seen_kind != want_kind)
    return bool(wrong), seen


# What each kind of ward gives, for the cards.
REWARDS = {"kagune": "weapon mods", "quinque": "weapon mods", "growth": "character upgrades",
           "gold": "credits", "common front": ""}


EVENT_WARD = "Event Ward"  # a ward with an event's banner the bot has no picture of


def load_events(folder=None):
    """{name: banner} of the events in data/wards/events, named by their file:
    "One Who Devours - Toka.png" is the "One Who Devours: Toka" event."""
    folder = folder or paths.WARD_EVENTS
    events = {}
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.endswith(".png"):
                image = cv2.imread(os.path.join(folder, f), cv2.IMREAD_COLOR)
                if image is not None:
                    events[f[:-4].replace(" - ", ": ")] = image
    return events


def event_name(picture, events):
    """The event whose banner this is, or None."""
    return next((name for name, image in events.items() if same_picture(picture, image)), None)


def name_for(seen_colour, seen_kind):
    """The ward's name from what its banner shows ("Blue Quinque Ward",
    "Gold Ward"), or None when the banner is not a normal ward (an event's,
    or one that cannot be read)."""
    if seen_kind in ("kagune", "quinque"):
        return f"{seen_colour.title()} {seen_kind.title()} Ward" if seen_colour else None
    return {"growth": "Growth Ward", "gold": "Gold Ward", "common front": "Common Front"}.get(seen_kind)


def banner_path(ward):
    """The ward's banner picture: the one you captured, else the shipped one, else None."""
    for folder in (paths.USER_WARD_BANNERS, paths.WARD_BANNERS):
        path = os.path.join(folder, f"{ward}.png")
        if os.path.exists(path):
            return path
    return None


def saved_banner(ward):
    path = banner_path(ward)
    return cv2.imread(path, cv2.IMREAD_COLOR) if path else None

