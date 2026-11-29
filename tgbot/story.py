"""Story mode: choosing the next episode or chapter on the chapter map."""
import cv2

from .common import Finished, log
from .vision import find

# Title-bar colours of unlocked episodes on the chapter map (HSV ranges).
# Locked episodes have a grey bar and are never picked.
BAR_COLOURS = {
    "normal": ((80, 150, 120), (95, 255, 255)),  # teal
    "hard": ((5, 150, 150), (22, 255, 255)),     # orange
    "hell": ((145, 80, 140), (162, 255, 255)),   # pink-purple
}


def near(spot, spots, dist=60):
    return any(abs(spot[0] - a) < dist and abs(spot[1] - b) < dist for a, b in spots)


def pick_episode(screen, templates, threshold, skip=()):
    """On the chapter map, return where to tap for the next episode to play.

    Unlocked episodes have a coloured title bar under their picture (teal in
    Normal, orange in Hard, pink in Hell); finished ones also carry a "Clear"
    badge on the picture's top-left corner. Returns the first unlocked episode
    along the path without the badge and not in `skip`, or None if there is
    none.
    """
    hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
    mask = None
    for lo, hi in BAR_COLOURS.values():
        m = cv2.inRange(hsv, lo, hi)
        mask = m if mask is None else mask | m
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    bars = [s for s in stats[1:] if 280 <= s[2] <= 440 and 35 <= s[3] <= 65 and s[1] > 450]
    for x, y, w, h, _ in sorted(bars, key=lambda b: -b[1]):  # bottom of the path first
        spot = (int(x + w // 2), int(y - 150))
        if near(spot, skip):
            continue
        region = [max(0, x - 80), max(0, y - 360), min(screen.shape[1], x + 240), y - 220]
        if not find(screen, templates.get("map_clear_badge"), threshold, region):
            return spot
    return None


def next_chapter_button(screen):
    """Position of the chapter circle to the right of the selected (red) one."""
    hsv = cv2.cvtColor(screen[400:540], cv2.COLOR_BGR2HSV)
    red = cv2.inRange(hsv, (0, 150, 90), (8, 255, 255)) | cv2.inRange(hsv, (170, 150, 90), (180, 255, 255))
    n, _, stats, cents = cv2.connectedComponentsWithStats(red)
    if n < 2:
        return None
    i = 1 + max(range(n - 1), key=lambda k: stats[k + 1][4])
    cx, cy = cents[i]
    return int(cx + 150), int(cy + 400)


# The three books on the Story page, in the order the < > arrows move through.
BOOKS = {"tg": "Tokyo Ghoul", "root-a": "Tokyo Ghoul √A", "re": "Tokyo Ghoul:re"}
BOOK_ORDER = list(BOOKS)
BOOK_LEFT, BOOK_RIGHT = (80, 1510), (1000, 1510)  # arrows beside the book

# Normal / Hard / Hell tabs on the chapter map. The selected one has a light
# blue glow that pulses: just below it (y 390) it reads saturation 50-220,
# the others about 15. A locked tab does not change when tapped.
STORY_DIFFICULTIES = {"normal": 250, "hard": 540, "hell": 827}
STORY_DIFFICULTY_Y = 353
FIRST_CHAPTER = (250, 473)  # the "1" circle under the tabs
CHAPTERS = 5                # chapter circles per book
CHAPTER_XS = [240, 388, 540, 692, 840]  # centres of the chapter circles 1-5
# Each chapter has 4 episodes on a path from the bottom up; their title bars
# are centred at these heights. Episode numbers run on across chapters and
# books: Tokyo Ghoul #001-#020, √A #021-#040, :re from #041.
EPISODE_BAR_YS = [1636, 1413, 1082, 859]
FIRST_EPISODE = {"tg": 1, "root-a": 21, "re": 41}


def selected_chapter(screen):
    """Chapter number (1-5) of the red, selected chapter circle, or None."""
    spot = next_chapter_button(screen)
    if not spot:
        return None
    x = spot[0] - 150
    return 1 + min(range(CHAPTERS), key=lambda i: abs(CHAPTER_XS[i] - x))


def episode_slot(spot):
    """0-3: which of the chapter's episodes an episode spot (from pick_episode) is."""
    bar_y = spot[1] + 173
    return min(range(4), key=lambda i: abs(EPISODE_BAR_YS[i] - bar_y))


def selected_story_difficulty(screen):
    sat = cv2.cvtColor(screen[390:394], cv2.COLOR_BGR2HSV)[:, :, 1]
    scores = {d: sat[:, x - 60:x + 60].mean() for d, x in STORY_DIFFICULTIES.items()}
    ranked = sorted(scores, key=scores.get, reverse=True)
    best, second = scores[ranked[0]], scores[ranked[1]]
    return ranked[0] if best > 35 and best > 2 * second else None


class Story:
    """Handles the "open_book" and "next_episode" actions of modes/story.json.

    Each returns how to change the rule's tap: {"tap_at", "label", "name"};
    an empty dict keeps the rule as it is. `book` and `difficulty` are None
    to play whatever is open.
    """

    def __init__(self, templates, threshold, book=None, difficulty=None):
        self.templates = templates
        self.threshold = threshold
        self.book = book
        self.difficulty = difficulty
        self.book_moves = 0     # arrow taps since the wanted book was last seen
        self.diff_tries = 0     # taps on the wanted difficulty tab that did not take
        self.from_first_chapter = False  # jump to chapter 1 on the next map screen
        self.shown_book = book  # the book last opened
        self.playing = ""       # "Tokyo Ghoul √A · Hard · chapter 5 · episode #038"
        self._new_map()

    def _new_map(self):
        self.chapter_tries = 0  # times in a row the map had no episode left to play
        # Episode cards on this chapter's map that turned out to be fully
        # cleared even though the map showed no "Clear" badge; skipped until
        # the chapter changes.
        self.finished_spots = set()
        self.last_episode = None

    def announce(self):
        if self.book or self.difficulty:
            log(f"Story: {BOOKS.get(self.book, 'the open book')}, "
                f"{self.difficulty.title() if self.difficulty else 'the selected difficulty'}")

    def open_book(self, rule):
        """On the Story page: open the book, or move towards the wanted one."""
        shown = rule["book"]
        if self.book is None or shown == self.book:
            self.book_moves = 0
            self.shown_book = shown
            self.from_first_chapter = True  # the map reopens on the last chapter viewed
            self._new_map()
            return {"label": f"open_book ({BOOKS[shown]})"}
        self.book_moves += 1
        if self.book_moves > 6:
            log(f"Could not reach the book {BOOKS[self.book]} (is it unlocked?). Stopping.")
            raise Finished("story_done")
        right = BOOK_ORDER.index(self.book) > BOOK_ORDER.index(shown)
        return {"tap_at": BOOK_RIGHT if right else BOOK_LEFT,
                "label": f"switch_book {'>' if right else '<'} ({BOOKS[shown]} shown)"}

    def next_episode(self, screen):
        """On the chapter map: select the difficulty, then open the next
        episode, or the next chapter when this one is cleared."""
        if self.difficulty:
            shown = selected_story_difficulty(screen)
            if shown == self.difficulty:
                self.diff_tries = 0
            elif shown is None:
                pass  # cannot tell this frame; play on
            elif self.diff_tries < 3:
                self.diff_tries += 1
                self.from_first_chapter = True
                self._new_map()
                label = f"select_{self.difficulty}"
                # its own name, so the map rule's cooldown does not hold back the next step
                return {"tap_at": (STORY_DIFFICULTIES[self.difficulty], STORY_DIFFICULTY_Y),
                        "label": label, "name": label}
            elif self.diff_tries == 3:
                self.diff_tries += 1
                log(f"{self.difficulty.title()} will not select here (still locked?); "
                    f"playing {shown.title()} instead.")

        if self.from_first_chapter:
            # Start from chapter 1 so no uncleared stage in an earlier chapter is skipped.
            self.from_first_chapter = False
            self._new_map()
            return {"tap_at": FIRST_CHAPTER, "label": "first_chapter"}

        spot = pick_episode(screen, self.templates, self.threshold, self.finished_spots)
        if spot:
            self.chapter_tries = 0
            self.last_episode = spot
            self._now_playing(screen, spot)
            return {"tap_at": spot, "label": "open_next_episode"}
        self.chapter_tries += 1
        spot = next_chapter_button(screen)
        last = spot is None or spot[0] > 900  # past the "5" circle: no chapter after this one
        if self.chapter_tries > CHAPTERS or last:
            log("Every unlocked episode in this book is cleared on this difficulty "
                "(the next chapter is locked, or there is none). Stopping.")
            raise Finished("story_done")
        self.finished_spots.clear()
        self.last_episode = None
        return {"tap_at": spot, "label": "open_next_chapter"}

    def _now_playing(self, screen, spot):
        parts = [BOOKS.get(self.shown_book, "Story")]
        diff = selected_story_difficulty(screen)
        if diff:
            parts.append(diff.title())
        chapter = selected_chapter(screen)
        if chapter:
            parts.append(f"chapter {chapter}")
            if self.shown_book in FIRST_EPISODE:
                number = FIRST_EPISODE[self.shown_book] + 4 * (chapter - 1) + episode_slot(spot)
                parts.append(f"episode #{number:03d}")
        playing = " · ".join(parts)
        if playing != self.playing:
            self.playing = playing
            log(f"Playing {playing}")

    def cleared(self, count, runs):
        """Log line after a quest is cleared."""
        total = f"{count}/{runs}" if runs else str(count)
        log(f"Run {total} done" + (f" · {self.playing}" if self.playing else ""))

    def rule_fired(self, name):
        if name == "episode_finished" and self.last_episode:
            self.finished_spots.add(self.last_episode)

    def describe(self, screen, rule):
        if rule.get("action") == "open_book":
            return f"book shown: {BOOKS[rule['book']]}, wanted: {BOOKS.get(self.book, 'any')}"
        return (f"difficulty selected: {selected_story_difficulty(screen)}, wanted: {self.difficulty or 'any'}; "
                f"next episode at {pick_episode(screen, self.templates, self.threshold)}, "
                f"next chapter button at {next_chapter_button(screen)}")
