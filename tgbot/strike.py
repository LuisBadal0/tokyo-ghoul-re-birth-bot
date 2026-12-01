"""Strike mode: the Strike ward that multiplies the ATK of ghoul allies by 1.4,
played over and over with the full x5 Soul Bonus.

Territory > Strike lists four wards. Some rows carry a yellow line such as
"Multiplies the ATK of ghoul allies by 1.2"; the bot opens the row whose
line ends in 1.4. On the ward's screen it sets the Soul Bonus to five lit
flames and presses Rematch, then Commence Strike, and picks the Strong
opponent (modes/strike.json); after the results the game comes back to the
same ward's screen and it goes again.

Each run with the x5 bonus uses 5 souls, which refill over time. With fewer
than 5 the game offers to buy souls with Kaku gems, so the bot stops before
pressing Rematch: it never opens that offer, let alone accepts it.
"""
import cv2

from .common import Finished, log
from .vision import find, save_unknown

BACK_BUTTON = (60, 1840)

# The Strike list: the yellow bonus line sits above the row's Details button.
LIST_REGION = [440, 560, 1060, 1500]
DETAILS_X = 822
DETAILS_BELOW_BONUS = 105  # from the centre of the bonus line to the Details button

# The ward's screen: the five Soul Bonus flames, lit (gold) or grey. Lit ones
# read saturation about 200, grey ones under 10. The flames show the bonus
# chosen, not the souls you have: with 0 souls all five can still be lit.
FLAME_XS = (365, 450, 535, 620, 705)
FLAME_Y = 1520
SOUL_RIGHT = (858, 1516)  # the > arrow: one more flame
SOUL_COUNT_REGION = [480, 1320, 640, 1400]  # "x5" next to the soul icon
REMATCH = (546, 1640)
# A popup over the ward's screen (or one still fading in) dims it: the soul
# panel reads brightness about 90 normally and under 20 behind a popup.
PANEL_REGION = (1330, 1460, 140, 940)  # y1, y2, x1, x2
DIMMED_BELOW = 60
MAX_WAITS = 60  # screenshots (about a minute) before a popup counts as one the bot does not know


def bonus_row(screen, template, threshold=0.95):
    """y of the Details button in the row with the x1.4 ATK bonus, or None.
    The x1.2 line scores about 0.88 against the x1.4 picture, so the threshold
    stays high."""
    hit = find(screen, template, threshold, LIST_REGION)
    return None if hit is None else hit[2] + DETAILS_BELOW_BONUS


def lit_flames(screen):
    """How many Soul Bonus flames are lit (0-5)."""
    hsv = cv2.cvtColor(screen[FLAME_Y - 15:FLAME_Y + 15], cv2.COLOR_BGR2HSV)
    return sum(hsv[:, x - 12:x + 12, 1].mean() > 100 for x in FLAME_XS)


def dimmed(screen):
    """True when a popup covers the ward's screen."""
    y1, y2, x1, x2 = PANEL_REGION
    return cv2.cvtColor(screen[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)[:, :, 2].mean() < DIMMED_BELOW


def has_five_souls(screen, template, threshold=0.95):
    """True when the soul count reads x5. Any other count (x0 scores about
    0.78) is treated as too few, so the bot stops rather than risk the
    buy-souls offer."""
    return find(screen, template, threshold, SOUL_COUNT_REGION) is not None


class Strike:
    """Handles the "strike_list" and "strike_ward" actions of modes/strike.json.

    Each returns how to change the rule's tap: {"tap_at", "label", "name"};
    an empty dict keeps the rule as it is.
    """

    def __init__(self, templates):
        self.bonus_tpl = templates.get("strike_atk_1_4")
        self.souls_tpl = templates.get("soul_count_5")
        # Only a ward opened from the list is known to be the x1.4 one; a ward
        # screen that was open when the bot started is left for the list.
        self.entered = False
        self.bonus_tries = 0
        self.waits = 0  # screenshots in a row with a popup over the ward's screen

    def announce(self):
        log("Strike: the ward with x1.4 ATK for ghoul allies, Soul Bonus x5, Strong opponent")

    def strike_list(self, screen):
        y = bonus_row(screen, self.bonus_tpl)
        if y is None:
            log("No ward in Strike multiplies the ATK of ghoul allies by 1.4 (or the event is over). Stopping.")
            raise Finished("no_strike_ward")
        self.entered = True
        self.bonus_tries = 0
        return {"tap_at": (DETAILS_X, y), "label": "open_strike_ward (x1.4 ATK)"}

    def strike_ward(self, screen):
        if dimmed(screen):
            # Wait for the popup's own rule; reading the dimmed panel would
            # see too few souls.
            self.waits += 1
            if self.waits > MAX_WAITS:
                save_unknown(screen)
                log("A popup the bot does not know covers the Strike ward's screen. "
                    "The screen is saved in unknown/. Stopping.")
                raise Finished("stuck")
            return {"tap": False, "label": "wait_for_popup", "name": "wait_for_popup"}
        self.waits = 0
        if not self.entered:
            label = "back_to_strike_list"
            return {"tap_at": BACK_BUTTON, "label": label, "name": label}
        lit = lit_flames(screen)
        if lit < 5:
            self.bonus_tries += 1
            if self.bonus_tries > 6:
                log(f"The Soul Bonus stays at x{lit} and will not go up to x5. Stopping.")
                raise Finished("no_souls")
            # its own name, so the rule's cooldown does not hold back Rematch
            label = "soul_bonus_up"
            return {"tap_at": SOUL_RIGHT, "label": f"{label} ({lit}/5 lit)", "name": label}
        self.bonus_tries = 0
        if not has_five_souls(screen, self.souls_tpl):
            log("Fewer than 5 souls left for the x5 Soul Bonus. They refill over time; "
                "the bot does not buy souls with Kaku gems. Stopping.")
            raise Finished("no_souls")
        return {"tap_at": REMATCH, "label": "rematch (Soul Bonus x5)"}

    def cleared(self, count, runs):
        """Log line after a quest is cleared."""
        log(f"Strike run {count}/{runs} done" if runs else f"Strike run {count} done")

    def describe(self, screen, action):
        if action == "strike_list":
            return f"Details of the x1.4 ATK ward at y={bonus_row(screen, self.bonus_tpl)}"
        return (f"Soul Bonus flames lit: {lit_flames(screen)}/5, "
                f"souls read as x5: {has_five_souls(screen, self.souls_tpl)}")
