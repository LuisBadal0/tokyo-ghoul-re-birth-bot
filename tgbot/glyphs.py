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

The Auto-repeat counter in battle ("3/10 ON") is read the same way, with its
own glyphs in data/wards/digits/counter: the game draws it in two styles, dark
text on a bright button or small pale text on a dull one (`read_counter`).
"""
import os

import cv2
import numpy as np

TEXT_LEVEL = 120        # text is brighter than this, its background darker
OTHER_LEVELS = (110, 130, 140, 150)  # tried for a list row's number that does not read at TEXT_LEVEL
MIN_HEIGHT, MAX_HEIGHT = 12, 48
CELL_W, CELL_H = 40, 32  # a glyph is compared at this size
# A glyph is the character whose saved glyphs match it best, at SAME_GLYPH or
# more and MARGIN ahead of any other character, sliding up to SLACK pixels.
# On the game's text, with no saved glyph of the same size (each digit read
# against the other two sizes only), the right character scored 0.90 or more
# and 0.08 or more ahead of the next one (a small "6" against "8").
SAME_GLYPH = 0.85
MARGIN = 0.05
# The new font's "5" and "6" look alike: a "6" scores up to 0.98 as a "5". A
# glyph this sure needs less of a lead. That is safe while each size the game
# uses (big, header, small) has all ten digits saved: with the font's own digits
# drawn at 34 sizes, none was read as another character.
SURE_GLYPH = 0.95
SURE_MARGIN = 0.02
SLACK = 2
# The counter's narrow digits look more alike: in either style the right one
# scored 0.97 or more and 0.04 or more ahead of any other (a "6" against "8").
COUNTER_GLYPH = 0.95
COUNTER_MARGIN = 0.02
HASH = "#"
SLASH = "/"
NAMES = {"hash": HASH, "slash": SLASH}  # characters a file name cannot have


def text_mask(area, level=TEXT_LEVEL):
    """White (and yellow) text as 255, the rest as 0."""
    return ((area[:, :, 1:].min(axis=2) > level) * 255).astype(np.uint8)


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


def glyphs(area, mask=None):
    """[(x, y, w, h, glyph mask)] for every blob in `area` sized like text,
    leaving out blobs that touch the area's edge (cut off, or part of a frame).
    `mask` is the area's text as 255, when text_mask does not fit it."""
    mask = text_mask(area) if mask is None else mask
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
    files, where "hash" stands for "#" and "slash" for "/"."""
    library = {}
    if not os.path.isdir(folder):
        return library
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".png"):
            continue
        char = f[:-4].split("-")[0]
        char = NAMES.get(char, char)
        image = cv2.imread(os.path.join(folder, f), cv2.IMREAD_GRAYSCALE)
        if image is not None and (char in NAMES.values() or char.isdigit()):
            library.setdefault(char, []).append(normalise(image))
    return library


def classify(glyph, library, same=SAME_GLYPH, margin=MARGIN):
    """The character `glyph` is, or None when no saved one is clearly it."""
    cell = cv2.copyMakeBorder(normalise(glyph), SLACK, SLACK, SLACK, SLACK, cv2.BORDER_CONSTANT, value=0)
    scores = sorted(((max(float(cv2.matchTemplate(cell, s, cv2.TM_CCOEFF_NORMED).max()) for s in samples), c)
                     for c, samples in library.items()), reverse=True)
    if not scores:
        return None
    best, char = scores[0]
    second = scores[1][0] if len(scores) > 1 else -1.0
    if best >= SURE_GLYPH:
        margin = min(margin, SURE_MARGIN)
    return char if best >= same and best - second >= margin else None


def without_borders(mask):
    """`mask` with every line that is bright nearly all the way across left
    out: a frame's border, never text. A number that touches a border would
    otherwise be one blob with it."""
    mask = mask.copy()
    mask[(mask > 0).mean(axis=1) > 0.8] = 0
    return mask


HALO = 2  # a glyph's soft edge, in pixels


def _covered(mask, number):
    """Whether something bright that is none of the `number`'s own blobs
    (its "#" and digits, with their soft edges) sits among them or where a
    next digit would be."""
    rest = mask.copy()
    for x, y, w, h in (blob[:4] for blob in number):
        rest[max(0, y - HALO):y + h + HALO, max(0, x - HALO):x + w + HALO] = 0
    top, bottom = min(b[1] for b in number), max(b[1] + b[3] for b in number)
    x, _, w, h = number[-1][:4]
    return bool(rest[top:bottom, number[0][0]:x + w + round(0.8 * h)].any())


def read_row_number(area, library):
    """read_number for a list row, small "#NN" (which can touch the row's top
    border) or big. A thin digit may look like another one, or two may run
    into each other along the border, at one brightness and not at the next:
    a number that does not read at TEXT_LEVEL is the one that at least two
    OTHER_LEVELS read, when none of them reads another."""
    clear = without_borders(text_mask(area, min(OTHER_LEVELS)))

    def read(level):
        return read_number(area, library, without_borders(text_mask(area, level)), clear)

    number = read(TEXT_LEVEL)
    if number is not None:
        return number
    found = [n for n in map(read, OTHER_LEVELS) if n is not None]
    return found[0] if len(found) >= 2 and len(set(found)) == 1 else None


def read_number(area, library, mask=None, clear=None):
    """The number of the "#NN" in `area`, or None when no line there reads
    as "#" and digits. `mask` is as for glyphs(). `clear` is a mask too: a
    number with anything else bright on it there is not read. A snowflake over
    the "6" of "#16" can leave a clean "#1"."""
    mask = text_mask(area) if mask is None else mask
    for line in lines(glyphs(area, mask)):
        chars = [classify(blob[4], library) for blob in line]
        if HASH not in chars:
            continue
        digits = chars[len(chars) - chars[::-1].index(HASH):]  # what follows the last "#"
        if 1 <= len(digits) <= 3 and all(c is not None and c.isdigit() for c in digits) and digits[0] != "0":
            if clear is not None and _covered(clear, line[-len(digits) - 1:]):
                return None
            return int("".join(digits))
    return None


def counter_mask(area):
    """The Auto-repeat button's text as 255, in either of its styles: split
    by brightness, the text is what covers less of the button."""
    _, mask = cv2.threshold(area[:, :, 1], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return 255 - mask if np.count_nonzero(mask) > mask.size / 2 else mask


def read_counter(area, library, total):
    """N of the "N/`total` ON" in `area`, or None when it does not read as that."""
    after = str(total)
    for line in lines(glyphs(area, counter_mask(area))):
        text = "".join(classify(blob[4], library, COUNTER_GLYPH, COUNTER_MARGIN) or "?"
                       for blob in line)
        number, slash, rest = text.partition(SLASH)
        if slash and number.isdigit() and rest.startswith(after) and 1 <= int(number) <= total:
            return int(number)
    return None
