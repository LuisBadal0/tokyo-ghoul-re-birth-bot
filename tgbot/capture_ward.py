"""Save a ward's pictures and name from the game, for a new or changed ward.

The app's "Update a ward" button runs this too (as `--capture-ward ...`).

Usage:
  python -m tgbot.capture_ward <number> [--name "Red Quinque Ward"] [--reward "weapon mods"]
                               [--screen shot.png] [--force]

Run it with the game on one of two screens, so it cuts the pictures exactly
where the bot reads them:

- the ward's own screen (the one with Confirm): it saves the "Ward #NN"
  header and the banner;
- Territory > Incident, with the ward's row on screen: it saves the "#NN"
  label. The new ward must be the only row the bot does not know yet, and at
  least one known ward must be on screen too: the new label is cut at the same
  place as the known ones.

--name (and --reward) also add or update the ward in the list the app shows.
A new ward needs a name. --screen reads a saved 1080x1920 screenshot (such as
one in unknown/) instead of the emulator.

Everything goes in your data/wards folder (next to the exe; run from source,
the project's data/wards and its wards.json), where it wins over the shipped
pictures and is kept across updates. The exe keeps names in captured.json.

A banner that is another ward's saved banner is refused: that is usually an
event (such as "One Who Devours") using the ward for a while. --force saves it
anyway.
"""
import argparse
import json
import os
import statistics
import sys

import cv2

from . import banner, paths, wards
from .vision import best_match, find, load_numbered, load_templates

HEADER_BOX = (45, 320, 240, 365)  # "Ward #NN" on the ward screen (x1, y1, x2, y2)
LABEL_SIZE = (115, 50)            # width, height of a "#NN" label in the Incident list
SCREEN_THRESHOLD = 0.85           # the bot's default for recognising a screen
KNOWN_HEADER = 0.99               # a header this close is that ward's own (a real capture scores 1.0)


class CaptureError(Exception):
    """Something the person has to fix before the pictures can be saved."""


def _crop(screen, box):
    x1, y1, x2, y2 = box
    return screen[y1:y2, x1:x2]


def which_screen(screen, templates):
    """"ward", "incident" or None."""
    if find(screen, templates.get("ward_difficulty"), SCREEN_THRESHOLD):
        return "ward"
    if find(screen, templates.get("incident_title"), SCREEN_THRESHOLD):
        return "incident"
    return None


# ---------- the ward screen ----------

def ward_pictures(screen, ward, force=False):
    """(header, banner) cut from `ward`'s screen. Refuses another ward's
    screen, and a banner that is another ward's (an event), unless forced."""
    header = _crop(screen, HEADER_BOX)
    scores = {n: float(cv2.matchTemplate(header, saved, cv2.TM_CCOEFF_NORMED).max())
              for n, saved in wards.load_pictures()[1].items()}
    best = max(scores, key=scores.get, default=None)
    # Headers differ only in their digits ("Ward #20", "Ward #23"), so another
    # ward's header can score high: what counts is which saved one fits best.
    # A ward with no header yet is refused only on a header that is all but
    # the same picture as a saved one.
    if best is not None and best != ward and (ward in scores or scores[best] >= KNOWN_HEADER):
        raise CaptureError(f"This is ward #{best}'s screen, not #{ward}'s.")
    picture = banner.crop(screen)
    if not force:
        banners = load_numbered(paths.WARD_BANNERS, paths.USER_WARD_BANNERS)
        for n in sorted(banners):
            if n != ward and banner.same_picture(picture, banners[n]):
                raise CaptureError(
                    f"The banner is ward #{n}'s saved banner: probably an event using ward #{ward} "
                    "for a while. Capture it again once the event ends, or save it anyway (--force).")
    return header, picture


def banner_warning(picture, name):
    """A line to show when the banner does not read as what `name` says, else None."""
    titles = banner.load_titles()
    colour, kind = banner.colour(picture), banner.kind(picture, titles)
    want_colour, want_kind = banner.expected(name)
    if (want_colour and colour != want_colour) or kind != want_kind:
        return (f"The banner reads as {banner.describe(colour, kind)}, but the name says "
                f"{banner.describe(want_colour, want_kind)}: the bot would call this ward changed. "
                "Check the name, or capture again when the banner is still.")
    return None


# ---------- the Incident list ----------

def new_label(screen, ward, details_tpl):
    """The "#NN" label of the one row on the Incident list that no saved label
    matches, cut where the known labels on the same screen are."""
    labels = wards.load_pictures()[0]
    unknown, offsets = [], []
    for dy in wards.details_rows(screen, details_tpl):
        if dy - 80 < wards.LIST_TOP or dy + 15 > wards.LIST_BOTTOM:
            continue  # cut off at the edge of the list
        area = screen[dy - 80:dy + 10, 70:205]
        known = best_match(area, labels)
        if known is None:
            unknown.append(dy)
            continue
        _, _, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(area, labels[known], cv2.TM_CCOEFF_NORMED))
        offsets.append((x, y))
        if known == ward:
            raise CaptureError(f"Ward #{ward}'s label is already saved: it is recognised on this list.")
    if not unknown:
        raise CaptureError("Every row on screen is a ward the bot already knows. "
                           f"Scroll until ward #{ward} shows.")
    if len(unknown) > 1:
        raise CaptureError(f"{len(unknown)} rows show wards the bot does not know. Scroll so that "
                           f"ward #{ward} is the only one, or capture the others first.")
    if not offsets:
        raise CaptureError(f"Scroll so that a ward the bot knows shows too, next to ward #{ward}: "
                           "the new label is cut where the known ones are.")
    x = 70 + round(statistics.median(o[0] for o in offsets))
    y = unknown[0] - 80 + round(statistics.median(o[1] for o in offsets))
    w, h = LABEL_SIZE
    return screen[y:y + h, x:x + w].copy()


# ---------- names ----------

def info_file():
    """Where captured names go: the shipped wards.json when run from source,
    captured.json next to the exe otherwise."""
    return paths.WARD_INFO if paths.same(paths.USER_WARDS, paths.WARDS) else paths.USER_WARD_CAPTURED


def _new_ward(ward):
    return CaptureError(f"Ward #{ward} is new: give it a name first, e.g. \"Red Quinque Ward\" (--name).")


def update_info(ward, name, reward):
    """Add or update `ward`'s name and reward. Returns what was done."""
    path = info_file()
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
    except FileNotFoundError:
        info = {}
    key = str(ward)
    known = wards.game_info().get(ward)
    entry = dict(info.get(key) or known or {})
    if not entry and not name:
        raise _new_ward(ward)
    if name:
        entry["name"] = name
    if reward is not None:
        entry["reward"] = reward
    entry.setdefault("reward", "")
    done = "Updated" if known else "Added"
    info[key] = entry
    ordered = {k: info[k] for k in sorted(info, key=int)}
    paths.ensure_folder(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(ordered, indent=2, ensure_ascii=False))
    if known and name:
        _forget_old_name(ward, known.get("name"))
    return f"{done} #{ward} \"{entry['name']}\" in {_shown(path)}"


def _forget_old_name(ward, old):
    """The app saves every card's name with your renames, so the old name
    is there as if you chose it, and would hide the new one. A real rename
    (any other name) is kept."""
    if paths.same(paths.USER_WARD_INFO, paths.WARD_INFO):
        return  # run from source: the name was just changed in that very file
    try:
        with open(paths.USER_WARD_INFO, encoding="utf-8") as f:
            mine = json.load(f)
    except (OSError, ValueError):
        return
    if isinstance(mine, dict) and isinstance(mine.get(str(ward)), dict) and mine[str(ward)].get("name") == old:
        del mine[str(ward)]
        with open(paths.USER_WARD_INFO, "w", encoding="utf-8") as f:
            json.dump(mine, f, indent=2, ensure_ascii=False)


# ---------- putting it together ----------

def _shown(path):
    return os.path.relpath(path, paths.ROOT).replace(os.sep, "/")


def _save(folder, ward, image):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{ward}.png")
    if not cv2.imwrite(path, image):
        raise CaptureError(f"Could not write {path}.")
    return _shown(path)


def _has(folders, ward):
    return any(os.path.exists(os.path.join(f, f"{ward}.png")) for f in folders)


def capture(screen, ward, name=None, reward=None, force=False, templates=None):
    """Save what `screen` shows of `ward`. Returns the lines to print."""
    if screen is None or screen.shape[:2] != (1920, 1080):
        raise CaptureError("The screenshot must be 1080x1920 (BlueStacks in portrait, 1080x1920).")
    known = wards.game_info()
    if not name and ward not in known:
        raise _new_ward(ward)
    templates = load_templates() if templates is None else templates
    lines = []
    kind = which_screen(screen, templates)
    if kind == "ward":
        header, picture = ward_pictures(screen, ward, force)
        if name or ward in known:
            warning = banner_warning(picture, name or known[ward].get("name", ""))
            if warning and not force:
                raise CaptureError(warning + " Or save it anyway (--force).")
            if warning:
                lines.append("Warning: " + warning)
        lines.append("Saved " + _save(paths.USER_WARD_HEADERS, ward, header))
        lines.append("Saved " + _save(paths.USER_WARD_BANNERS, ward, picture))
        if not _has((paths.WARD_LABELS, paths.USER_WARD_LABELS), ward):
            lines.append(f"Still needed: capture again on Territory > Incident with ward #{ward} on screen.")
    elif kind == "incident":
        label = new_label(screen, ward, templates.get("incident_details"))
        lines.append("Saved " + _save(paths.USER_WARD_LABELS, ward, label))
        if not _has((paths.WARD_BANNERS, paths.USER_WARD_BANNERS), ward):
            lines.append(f"Still needed: capture again on ward #{ward}'s screen.")
    else:
        raise CaptureError("Open the ward's screen (with Confirm) or Territory > Incident first.")
    if name or reward is not None:
        lines.append(update_info(ward, name, reward))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m tgbot.capture_ward",
                                     description="Save a ward's pictures and name from the game.")
    parser.add_argument("ward", type=int, help="the ward's number, e.g. 24")
    parser.add_argument("--name", help='what the ward is, e.g. "Red Quinque Ward"')
    parser.add_argument("--reward", help='what it gives, e.g. "weapon mods"')
    parser.add_argument("--screen", help="a saved 1080x1920 screenshot to read instead of the emulator")
    parser.add_argument("--force", action="store_true", help="save a banner that looks wrong or borrowed")
    parser.add_argument("--device", default="127.0.0.1:5555")
    args = parser.parse_args(argv)

    # Problems are printed (not raised) so the app, which reads this
    # program's output, can show them.
    try:
        if args.screen:
            screen = cv2.imread(args.screen, cv2.IMREAD_COLOR)
            if screen is None:
                raise CaptureError(f"Could not read {args.screen}.")
        else:
            from .device import Device
            try:
                screen = Device(args.device).screenshot()
            except SystemExit as problem:  # BlueStacks not reachable, or the wrong size
                raise CaptureError(str(problem)) from None
        for line in capture(screen, args.ward, args.name, args.reward, args.force):
            print(line, flush=True)
    except CaptureError as problem:
        print(f"Error: {problem}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
