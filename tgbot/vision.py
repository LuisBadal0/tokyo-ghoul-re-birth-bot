"""Finding button images (templates) on a screenshot."""
import os
import time

import cv2

from . import paths


def load_templates(folder=paths.TEMPLATES):
    """{name: image} for every .png under `folder`, subfolders included.

    Subfolders are only for tidiness: a template's name is its file name, so
    names must be unique across folders.
    """
    templates, where = {}, {}
    for dirpath, _, files in os.walk(folder):
        for f in files:
            if not f.lower().endswith(".png"):
                continue
            name = f[:-4]
            path = os.path.join(dirpath, f)
            if name in templates:
                raise SystemExit(f"Two templates are called '{name}': {where[name]} and {path}")
            templates[name], where[name] = cv2.imread(path, cv2.IMREAD_COLOR), path
    return templates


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
    return find(screen, templates.get(spec["template"]),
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
