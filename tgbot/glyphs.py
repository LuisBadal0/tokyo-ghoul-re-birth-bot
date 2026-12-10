"""Reading a "#NN" ward number from the game's text, glyph by glyph.

Since the game's version 2.0 a ward shows its number as "#NN" in three
places, each in the same font at its own size: the corner of a list row with
the incident's picture (small, white, or yellow on red while highlighted), a
list row without one ("Ward" over a big "#NN"), and the ward screen's "Ward
#NN" header. The text is white or yellow and everything around it darker, so
the darker of green and red (`text_mask`) leaves only the text bright.

Each bright blob of a text line is one glyph. A glyph is scaled to one height
and compared with the saved glyphs in data/wards/digits ("3-small.png",
"hash-big.png", ...): the best one names it, when it matches well enough and
clearly better than any other character. A number is the digits that end a
line after its "#" (the header's line is "Ward #NN"); a line with no "#",
such as the list's "Ward" or the incident's picture, is left out.
"""
import os

import cv2
import numpy as np

TEXT_LEVEL = 120        # text is brighter than this, its background darker
MIN_HEIGHT, MAX_HEIGHT = 12, 48
CELL_W, CELL_H = 40, 32  # a glyph is compared at this size
# A glyph is the character whose saved glyphs match it best, at SAME_GLYPH or
# more and MARGIN ahead of any other character, sliding up to SLACK pixels.
# On the game's text, with no saved glyph of the same size (each digit read
# against the other two sizes only), the right character scored 0.90 or more
# and 0.08 or more ahead of the next one (a small "6" against "8").
SAME_GLYPH = 0.85
MARGIN = 0.05
SLACK = 2
HASH = "#"


def text_mask(area):
    """White (and yellow) text as 255, the rest as 0."""
    return ((area[:, :, 1:].min(axis=2) > TEXT_LEVEL) * 255).astype(np.uint8)


def normalise(glyph):
    """A glyph's mask (only its own pixels, cut to its outline) scaled to
    CELL_H high, centred on a CELL_W x CELL_H cell."""
    h, w = glyph.shape
    width = max(1, min(CELL_W, round(w * CELL_H / h)))
    scaled = cv2.resize(glyph, (width, CELL_H), interpolation=cv2.INTER_AREA)
    cell = np.zeros((CELL_H, CELL_W), np.uint8)
    x = (CELL_W - width) // 2
    cell[:, x:x + width] = scaled
    return cv2.GaussianBlur(cell, (5, 5), 0)


def glyphs(area):
    """[(x, y, w, h, glyph mask)] for every blob in `area` sized like text,
    leaving out blobs that touch the area's edge (cut off, or part of a frame)."""
    mask = text_mask(area)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    H, W = mask.shape
    found = []
    for i in range(1, count):
        x, y, w, h, size = (int(v) for v in stats[i])
        if not MIN_HEIGHT <= h <= MAX_HEIGHT or size < 20:
            continue
        if x == 0 or y == 0 or x + w == W or y + h == H:
            continue
        found.append((x, y, w, h, ((labels[y:y + h, x:x + w] == i) * 255).astype(np.uint8)))
    return found


def lines(blobs):
    """The blobs grouped into lines of text, each sorted left to right: a
    blob joins a line it overlaps for most of its height, and sits close
    enough to the line's last blob."""
    out = []
    for blob in sorted(blobs, key=lambda b: b[0]):
        x, y, w, h = blob[:4]
        for line in out:
            lx, ly, lw, lh = line[-1][:4]
            overlap = min(y + h, ly + lh) - max(y, ly)
            if overlap > 0.6 * min(h, lh) and x - (lx + lw) < 0.8 * max(h, lh):
                line.append(blob)
                break
        else:
            out.append([blob])
    return out


def load_library(folder):
    """{character: [normalised glyphs]} from `folder`'s "<char>-<what>.png"
    files, where "hash" stands for "#"."""
    library = {}
    if not os.path.isdir(folder):
        return library
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".png"):
            continue
        char = f[:-4].split("-")[0]
        char = HASH if char == "hash" else char
        image = cv2.imread(os.path.join(folder, f), cv2.IMREAD_GRAYSCALE)
        if image is not None and (char == HASH or char.isdigit()):
            library.setdefault(char, []).append(normalise(image))
    return library


def classify(glyph, library):
    """The character `glyph` is, or None when no saved one is clearly it."""
    cell = cv2.copyMakeBorder(normalise(glyph), SLACK, SLACK, SLACK, SLACK, cv2.BORDER_CONSTANT, value=0)
    scores = sorted(((max(float(cv2.matchTemplate(cell, s, cv2.TM_CCOEFF_NORMED).max()) for s in samples), c)
                     for c, samples in library.items()), reverse=True)
    if not scores:
        return None
    best, char = scores[0]
    second = scores[1][0] if len(scores) > 1 else -1.0
    return char if best >= SAME_GLYPH and best - second >= MARGIN else None


def read_number(area, library):
    """The number of the "#NN" in `area`, or None when no line there reads
    as "#" and digits."""
    for line in lines(glyphs(area)):
        chars = [classify(blob[4], library) for blob in line]
        if HASH not in chars:
            continue
        digits = chars[len(chars) - chars[::-1].index(HASH):]  # what follows the last "#"
        if 1 <= len(digits) <= 3 and all(c is not None and c.isdigit() for c in digits) and digits[0] != "0":
            return int("".join(digits))
    return None
