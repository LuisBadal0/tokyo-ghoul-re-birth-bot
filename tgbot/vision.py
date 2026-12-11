"""Finding button images (templates) on a screenshot."""
import os
import time

import cv2

from . import paths


class Templates(dict):
    """{name: image}, plus `looks`: {name: [images]}, every look of a button.

    A game update can restyle a button (version 2.0 turned the red ones pink
    and the dark ones white). The new look is saved next to the old one as
    "<name>@<version>.png" ("begin_battle@2.png", or "close_popup@2-white.png"
    for a second new look), and a rule that names "begin_battle" matches
    either: the one that matches best (the newest is searched first). The
    plain "<name>.png" stays the template's image, so code that reads one
    image keeps working. `tagged` keeps each look by its tag ({name: {"":
    plain, "2-font": ...}}), for code that reads pictures of one look
    together, such as the Strike bonus lines of one font.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.looks = {}
        self.tagged = {}


def _look_order(tag):
    """Newest look first: "@2-white" and "@2" before the plain picture ("")."""
    version = tag.split("-")[0]
    return (-int(version) if version.isdigit() else 0, tag)


def load_templates(folder=paths.TEMPLATES):
    """Templates {name: image} for every .png under `folder`, subfolders
    included, with every look of each name in `.looks`.

    Subfolders are only for tidiness: a template's name is its file name (up
    to an "@"), so names must be unique across folders.
    """
    templates, where, tagged = Templates(), {}, {}
    for dirpath, _, files in os.walk(folder):
        for f in files:
            if not f.lower().endswith(".png"):
                continue
            name, _, tag = f[:-4].partition("@")
            path = os.path.join(dirpath, f)
            key = (name, tag)
            if key in where:
                raise SystemExit(f"Two templates are called '{f[:-4]}': {where[key]} and {path}")
            where[key] = path
            tagged.setdefault(name, {})[tag] = cv2.imread(path, cv2.IMREAD_COLOR)
    for name, pictures in tagged.items():
        order = sorted(pictures, key=_look_order)
        templates[name] = pictures.get("", pictures[order[0]])
        templates.looks[name] = [pictures[tag] for tag in order]
        templates.tagged[name] = pictures
    return templates


def look(templates, name, tag):
    """The look `tag` of the template `name` ("" for the plain picture), or None."""
    if tag == "":
        return templates.get(name)
    return getattr(templates, "tagged", {}).get(name, {}).get(tag)


def looks(templates, name):
    """Every image of the template `name`, newest look first ([] if none)."""
    found = getattr(templates, "looks", {}).get(name)
    if found:
        return found
    image = templates.get(name)
    return [] if image is None else [image]


SURE_MATCH = 0.98  # a look this sure is the button: the other looks are not searched


def find_any(screen, images, threshold, region=None):
    """find() with several looks of one button: the look that matches best,
    or None. Looks can match each other's buttons a little (the 2.0 Next
    scores 0.92 on the old one), and the best match puts the centre where
    the button really is."""
    best = None
    for image in images:
        hit = find(screen, image, threshold, region)
        if hit and (best is None or hit[0] > best[0]):
            best = hit
            if hit[0] >= SURE_MATCH:
                break
    return best


def load_numbered(*folders):
    """{N: image} for the N.png files in `folders` (ward labels, headers); a
    later folder's picture wins (your captured wards over the shipped ones)."""
    found = {}
    for folder in folders:
        if os.path.isdir(folder):
            found.update({int(f[:-4]): cv2.imread(os.path.join(folder, f), cv2.IMREAD_COLOR)
                          for f in os.listdir(folder) if f.endswith(".png") and f[:-4].isdigit()})
    return found


def find(screen, template, threshold, region=None):
    """Return (score, center_x, center_y) of the best match, or None."""
    if template is None:
        return None
    ox = oy = 0
    if region:
        x1, y1, x2, y2 = region
        screen, ox, oy = screen[y1:y2, x1:x2], x1, y1
    th, tw = template.shape[:2]
    if th > screen.shape[0] or tw > screen.shape[1]:
        return None
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(result)
    if score < threshold:
        return None
    return score, ox + x + tw // 2, oy + y + th // 2


def check(screen, templates, spec, default_thr):
    """spec is a template name or {"template", "region", "threshold"}."""
    if isinstance(spec, str):
        spec = {"template": spec}
    return find_any(screen, looks(templates, spec["template"]),
                    spec.get("threshold", default_thr), spec.get("region"))


def best_match(area, candidates, minimum=0.8):
    """Key of the candidate image that matches `area` best, or None.

    Comparing against every candidate (not a fixed threshold) keeps
    look-alikes such as ward labels #3 and #8 apart.
    """
    scores = {k: cv2.matchTemplate(area, img, cv2.TM_CCOEFF_NORMED).max() for k, img in candidates.items()}
    best = max(scores, key=scores.get) if scores else None
    return best if best is not None and scores[best] > minimum else None


def save_unknown(screen):
    """Keep a screen for you to look at, in unknown/ next to the app."""
    os.makedirs(paths.UNKNOWN, exist_ok=True)
    path = os.path.join(paths.UNKNOWN, time.strftime("%Y%m%d-%H%M%S") + ".png")
    cv2.imwrite(path, screen)
    return path
