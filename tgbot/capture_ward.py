"""Save a ward's pictures and name from the game, for a new or changed ward.

A developer tool, run from the source folder: the app updates wards by
itself (tgbot/scan.py, and tgbot/wards.py during runs). Use this for what the
bot cannot do alone, such as the first ward whose number has a digit no saved
ward shows yet; commit the result so a release teaches the bot that digit.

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

Everything goes in your wards folder (data/updated-wards next to the exe, with
names in captured.json; run from source, the project's data/wards and its
wards.json), where it wins over the shipped pictures and is kept across
updates.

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
from .vision import find_any, load_numbered, load_templates, looks

HEADER_BOX = wards.HEADER_BOX      # "Ward #NN" on the ward screen (x1, y1, x2, y2)
SCREEN_THRESHOLD = 0.85           # the bot's default for recognising a screen
KNOWN_HEADER = 0.99               # a header this close is that ward's own (a real capture scores 1.0)


class CaptureError(Exception):
    """Something the person has to fix before the pictures can be saved."""


def which_screen(screen, templates):
    """"ward", "incident" or None."""
    if find_any(screen, looks(templates, "ward_difficulty"), SCREEN_THRESHOLD):
        return "ward"
    if find_any(screen, looks(templates, "incident_title"), SCREEN_THRESHOLD):
        return "incident"
    return None


# ---------- the ward screen ----------

def ward_pictures(screen, ward, force=False):
    """(header, banner) cut from `ward`'s screen. Refuses another ward's
    screen, and a banner that is another ward's (an event), unless forced."""
    header = wards.header_of(screen)
    on = wards.header_number(screen)  # None before 2.0: then the saved headers tell
    if on is not None and on != ward:
        raise CaptureError(f"This is ward #{on}'s screen, not #{ward}'s.")
    saved_headers = {} if on is not None else wards.load_pictures()[1]
    scores = {n: float(cv2.matchTemplate(header, saved, cv2.TM_CCOEFF_NORMED).max())
              for n, saved in saved_headers.items()}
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
    rows = wards.list_rows(screen, details_tpl, wards.load_pictures()[0])
    if any(ward == known for _, known, _ in rows):
        raise CaptureError(f"Ward #{ward}'s label is already saved: it is recognised on this list.")
    unknown = [dy for dy, known, _ in rows if known is None]
    offsets = [where for _, known, where in rows if known is not None]
    if not unknown:
        raise CaptureError("Every row on screen is a ward the bot already knows. "
                           f"Scroll until ward #{ward} shows.")
    if len(unknown) > 1:
        raise CaptureError(f"{len(unknown)} rows show wards the bot does not know. Scroll so that "
                           f"ward #{ward} is the only one, or capture the others first.")
    if not offsets:
        raise CaptureError(f"Scroll so that a ward the bot knows shows too, next to ward #{ward}: "
                           "the new label is cut where the known ones are.")
    where = (round(statistics.median(o[0] for o in offsets)), round(statistics.median(o[1] for o in offsets)))
    return wards.cut_label(screen, unknown[0], where)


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
    entry.pop("gone", None)  # a ward removed once, found again
    if not entry.get("name") and not name:
        raise _new_ward(ward)
    if name:
        entry["name"] = name
    if reward is not None:
        entry["reward"] = reward
    entry.setdefault("reward", "")
    done = "Updated" if known else "Added"
    info[key] = entry
    ordered = {k: info[k] for k in sorted(info, key=int)}
    paths.save_text(path, json.dumps(ordered, indent=2, ensure_ascii=False))
    return f"{done} #{ward} \"{entry['name']}\" in {_shown(path)}"


def forget(ward):
    """Take `ward` off the list the app shows: the game no longer has it. Its
    pictures stay, so it is still told apart and comes back if found again.
    Run from source it leaves wards.json; the exe marks it gone in
    captured.json (the shipped wards are inside the exe)."""
    path = info_file()
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
    except FileNotFoundError:
        info = {}
    if paths.same(path, paths.WARD_INFO):
        info.pop(str(ward), None)
    else:
        info[str(ward)] = {"gone": True}
    ordered = {k: info[k] for k in sorted(info, key=int)}
    paths.save_text(path, json.dumps(ordered, indent=2, ensure_ascii=False))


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


def record(ward, name=None, reward=None, header=None, picture=None, label=None):
    """Save what is known of `ward` in your wards folder: its pictures, and
    its name and reward when given. Returns the lines saying what was saved."""
    lines = []
    for folder, image in ((paths.USER_WARD_HEADERS, header), (paths.USER_WARD_BANNERS, picture),
                          (paths.USER_WARD_LABELS, label)):
        if image is not None:
            lines.append("Saved " + _save(folder, ward, image))
    if name or reward is not None:
        lines.append(update_info(ward, name, reward))
    return lines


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
        lines += record(ward, header=header, picture=picture)
        if not _has((paths.WARD_LABELS, paths.USER_WARD_LABELS), ward):
            lines.append(f"Still needed: capture again on Territory > Incident with ward #{ward} on screen.")
    elif kind == "incident":
        label = new_label(screen, ward, templates.get("incident_details"))
        lines += record(ward, label=label)
        if not _has((paths.WARD_BANNERS, paths.USER_WARD_BANNERS), ward):
            lines.append(f"Still needed: capture again on ward #{ward}'s screen.")
    else:
        raise CaptureError("Open the ward's screen (with Confirm) or Territory > Incident first.")
    if name or reward is not None:
        lines += record(ward, name, reward)
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m tgbot.capture_ward",
                                     description="Save a ward's pictures and name from the game.")
    parser.add_argument("ward", type=int, help="the ward's number, e.g. 24")
    parser.add_argument("--name", help='what the ward is, e.g. "Red Quinque Ward"')
    parser.add_argument("--reward", help='what it gives, e.g. "weapon mods"')
    parser.add_argument("--screen", help="a saved 1080x1920 screenshot to read instead of the emulator")
    parser.add_argument("--force", action="store_true", help="save a banner that looks wrong or borrowed")
    parser.add_argument("--device")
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
