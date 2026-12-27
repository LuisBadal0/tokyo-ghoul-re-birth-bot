"""Strike mode: the Strike ward with the highest ATK bonus, played over and
over with the full x5 Soul Bonus.

Territory > Strike lists four wards. Some rows carry a yellow line such as
"Multiplies the ATK of ghoul allies by 1.2" (or human allies, or all allies);
the bot opens the row whose line ends in the highest multiplier: 1.4 when a
row has it, else 1.3, 1.2 or 1.1. On the ward's screen it sets the Soul Bonus to five lit
flames and presses Rematch, then Commence Strike, and picks the Weak
opponent (modes/strike.json); after the results the game comes back to the
same ward's screen and it goes again. A ward screen already open when the
bot starts is played as it is, keeping its Win Streak.

Each run with the x5 bonus uses 5 souls, which refill over time. The game
now shows a soul panel instead of the flames: a red flame and the souls left
("x7"; at "x0" also the time until they refill), strike_souls_panel. There
the bot presses Rematch and lets the game check the souls: with fewer than 5
Rematch opens "Recover Souls?", then "Confirm Soul Recovery" (1 Kaku
Gem for 5 souls). By default the bot stops before Rematch and never opens
that offer. With buying turned on (--buy-souls) it presses Rematch anyway,
answers Yes to both, up to --max-refills times, and only when the price
reads exactly 1 Kaku Gem; any other price gets No (after a few looks, as the
popup fades in) and the bot stops.

Those two popups are rules in data/rules.json, ahead of the shared Yes and
Close rules, so in every mode a soul offer is only accepted from here.
"""
import cv2

from .common import Finished, log
from .vision import find, find_any, look, looks, save_unknown

# The Strike list: the yellow bonus line sits above the row's Details button.
# Since version 2.0 the list sits higher: the first row's line is at y 530.
LIST_REGION = [440, 490, 1060, 1500]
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
# The soul panel: the red flame left of the soul count.
SOULS_PANEL_REGION = [420, 1300, 620, 1420]
# A popup over the ward's screen (or one still fading in) dims it. Before
# version 2.0 the soul panel read brightness about 90 normally and under 20
# behind a popup. Version 2.0 draws the panel black (about 6), so a popup is
# told by the pink Rematch button as well: about 215 normally, about 42
# behind a popup (before 2.0 it read 66, and 13 behind a popup). Both dark
# means a popup.
PANEL_REGION = (1330, 1460, 140, 940)  # y1, y2, x1, x2
DIMMED_BELOW = 60
REMATCH_REGION = (1615, 1665, 400, 690)  # y1, y2, x1, x2
REMATCH_DIMMED_BELOW = 120
MAX_WAITS = 60  # screenshots (about a minute) before a popup counts as one the bot does not know

# The soul offer: "Recover Souls?" (Close / Yes), then "Confirm Soul Recovery"
# (No / Yes) with the price.
RECOVER_CLOSE, RECOVER_YES = (300, 1270), (780, 1270)
CONFIRM_NO, CONFIRM_YES = (300, 1208), (780, 1208)
COST_REGION = [300, 760, 780, 870]  # "It will cost 1 Kaku Gem"
# The number between "cost" and "Kaku Gem" in the price's pictures. The words
# around it carry the whole line's score (0.97 with no number at all), so it is
# compared alone as well: a "1" scores over 0.94, any other digit under 0.7.
COST_NUMBER = (148, 178)  # x1, x2
COST_NUMBER_THRESHOLD = 0.85
# The popup fades in, and its title is known before its price can be read: a
# price that does not read as 1 Kaku Gem gets No only after this many looks.
PRICE_LOOKS = 10
WAIT_FOR_PRICE = {"tap": False, "label": "wait_for_soul_price", "name": "wait_for_soul_price"}
PRICE_REFUSED = "The price of the souls does not read as 1 Kaku Gem: not buying. Stopping."


# The bonus line pictures ("...llies by 1.4"). They match ghoul, human and
# all allies alike. Bonuses run from x1.1 to x1.4; there is no picture of
# x1.3 yet, so a bonus line whose last digit is none of these is taken as it.
BONUSES = (("1.4", "strike_atk_1_4"), ("1.2", "strike_atk_1_2"), ("1.1", "strike_atk_1_1"))
UNKNOWN_BONUS = "1.3"
# The game has drawn the list in two fonts: each font's pictures are one look
# of these templates, and "...llies by 1." without the last digit is as wide
# in every picture of a font.
FONTS = (("", 130), ("2-font", 136))  # (look tag, prefix width)
LINE_THRESHOLD = 0.9  # finding a bonus line by its start
# Only the red channel is compared: the yellow text is bright in it and every
# teal the game has drawn behind the text is dark, so a redrawn row still
# matches (a line's start scores 0.93 or more, anything else about 0.6).
RED = 2
# The whole line against its own picture: low enough for the small differences
# in how the game places the letters. The last digit alone tells lines apart.
WHOLE_THRESHOLD = 0.9
# The last digit alone: its own picture scores 0.85 or more, another under 0.7.
DIGIT_THRESHOLD = 0.8
ROW_GAP = 150         # bonus lines are a row (233 px) apart


def _font_lines(area, pictures, prefix_width):
    """[(multiplier, top y in `area`, height)] of the bonus lines in one font.
    A line is found by its start, then read by the picture that matches it: the
    whole line and also its last digit alone, because lines that differ only in
    that digit score up to 0.97 on the whole (x1.3 against the x1.2 picture)."""
    h, w = pictures[0][1].shape[:2]
    scores = cv2.matchTemplate(area, pictures[0][1][:, :prefix_width], cv2.TM_CCOEFF_NORMED)
    lines = []
    while True:
        _, best, _, (x, y) = cv2.minMaxLoc(scores)
        if best < LINE_THRESHOLD:
            return lines
        scores[max(0, y - ROW_GAP):y + ROW_GAP] = -1  # one line per row
        line = area[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
        read = UNKNOWN_BONUS
        if line.shape[0] >= h and line.shape[1] >= w:
            for multiplier, picture in pictures:
                digit = picture[:, prefix_width - 1:]
                if (cv2.matchTemplate(line, picture, cv2.TM_CCOEFF_NORMED).max() >= WHOLE_THRESHOLD
                        and cv2.matchTemplate(line[:, prefix_width - 1:], digit,
                                              cv2.TM_CCOEFF_NORMED).max() >= DIGIT_THRESHOLD):
                    read = multiplier
                    break
        lines.append((read, y, h))


def bonus_lines(screen, templates):
    """[(multiplier, centre y)] of every bonus line in the list, in either font."""
    x1, y1, x2, y2 = LIST_REGION
    area = screen[y1:y2, x1:x2, RED]
    lines = []
    for tag, prefix_width in FONTS:
        pictures = [(m, look(templates, name, tag)) for m, name in BONUSES]
        pictures = [(m, p[:, :, RED]) for m, p in pictures if p is not None]
        if not pictures:
            continue
        for read, y, h in _font_lines(area, pictures, prefix_width):
            centre = y1 + y + h // 2
            same_row = [i for i, (_, c) in enumerate(lines) if abs(c - centre) < ROW_GAP]
            if not same_row:
                lines.append((read, centre))
            elif lines[same_row[0]][0] == UNKNOWN_BONUS and read != UNKNOWN_BONUS:
                lines[same_row[0]] = (read, centre)  # the font that could read it
    return lines


def bonus_row(screen, templates):
    """(multiplier, y of the Details button) of the row with the highest ATK
    bonus, or None when no row has one."""
    lines = bonus_lines(screen, templates)
    if not lines:
        return None
    multiplier, y = max(lines, key=lambda line: float(line[0]))
    return multiplier, y + DETAILS_BELOW_BONUS


def lit_flames(screen):
    """How many Soul Bonus flames are lit (0-5)."""
    hsv = cv2.cvtColor(screen[FLAME_Y - 15:FLAME_Y + 15], cv2.COLOR_BGR2HSV)
    return sum(hsv[:, x - 12:x + 12, 1].mean() > 100 for x in FLAME_XS)


def costs_one_gem(screen, template, threshold=0.95):
    """True when the recovery price reads exactly "1 Kaku Gem". `template`
    is the price's picture, or a list of its looks (one per font and size)."""
    pictures = template if isinstance(template, list) else [template]
    x1, x2 = COST_NUMBER
    for picture in pictures:
        found = find(screen, picture, threshold, COST_REGION)
        if found:
            height, width = picture.shape[:2]
            left, top = found[1] - width // 2, found[2] - height // 2
            number = screen[top:top + height, left + x1:left + x2]
            if find(number, picture[:, x1:x2], COST_NUMBER_THRESHOLD):
                return True
    return False


def dimmed(screen):
    """True when a popup covers the ward's screen."""
    def brightness(region):
        y1, y2, x1, x2 = region
        return cv2.cvtColor(screen[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)[:, :, 2].mean()
    return brightness(PANEL_REGION) < DIMMED_BELOW and brightness(REMATCH_REGION) < REMATCH_DIMMED_BELOW


def soul_panel(screen, template, threshold=0.9):
    """True when the ward's screen shows the soul panel (red flame and count).
    `template` is the flame's picture, or a list of its looks."""
    pictures = template if isinstance(template, list) else [template]
    return find_any(screen, pictures, threshold, SOULS_PANEL_REGION) is not None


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

    def __init__(self, templates, buy_souls=False, max_refills=0):
        self.templates = templates
        self.souls_tpl = templates.get("soul_count_5")
        self.cost_tpl = looks(templates, "soul_cost_1_gem")
        self.panel_tpl = looks(templates, "strike_souls_panel")
        self.buy_souls = buy_souls
        self.max_refills = max_refills  # 0 = no limit
        self.refills = 0      # souls bought this session
        self.buying = False   # Rematch was pressed to open the soul offer
        self.rematched = False  # Rematch on the soul panel: an offer now means too few souls
        self.finish = None    # stop once back on the ward screen
        self.waits = 0        # screenshots in a row with a popup over the ward's screen
        self.price_looks = 0  # looks at an offer whose price does not read as 1 Kaku Gem
        self.bonus_tries = 0

    def announce(self):
        log("Strike: the ward with the highest ATK bonus (x1.1 to x1.4), Soul Bonus x5, Weak opponent")
        if self.buy_souls:
            limit = (f"up to {self.max_refills} time{'' if self.max_refills == 1 else 's'}"
                     if self.max_refills else "with no limit")
            log(f"Out of souls, it buys 5 for 1 Kaku Gem, {limit}.")

    def _may_buy(self):
        return self.buy_souls and (not self.max_refills or self.refills < self.max_refills)

    def strike_list(self, screen):
        best = bonus_row(screen, self.templates)
        if best is None:
            log("No ward in Strike has an ATK bonus (or the event is over). Stopping.")
            raise Finished("no_strike_ward")
        multiplier, y = best
        self.bonus_tries = 0
        return {"tap_at": (DETAILS_X, y), "label": f"open_strike_ward (x{multiplier} ATK)"}

    def strike_ward(self, screen):
        if self.finish:
            raise self.finish
        if dimmed(screen):
            # Wait for the popup's own rule; reading the dimmed panel would
            # see too few souls. A soul offer the bot opened stays open.
            self.waits += 1
            if self.waits > MAX_WAITS:
                save_unknown(screen)
                log("A popup the bot does not know covers the Strike ward's screen. "
                    "The screen is saved in unknown/. Stopping.")
                raise Finished("stuck")
            return {"tap": False, "label": "wait_for_popup", "name": "wait_for_popup"}
        self.waits = self.price_looks = 0
        self.buying = False
        if soul_panel(screen, self.panel_tpl):
            # The game checks the souls: too few, and Rematch opens the offer.
            self.buying = self._may_buy()
            self.rematched = True
            return {"tap_at": REMATCH, "label": "rematch"}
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
            return self._too_few_souls()
        return {"tap_at": REMATCH, "label": "rematch (Soul Bonus x5)"}

    def _too_few_souls(self):
        """Rematch to open the soul offer when buying, else stop."""
        if self._may_buy():
            self.buying = True  # Rematch opens the soul offer
            label = "rematch_to_buy_souls"
            return {"tap_at": REMATCH, "label": f"{label} (fewer than 5 souls)", "name": label}
        raise self._out_of_souls()

    def _out_of_souls(self):
        if self.buy_souls:
            log(f"Fewer than 5 souls left, and {self.refills} refill{'' if self.refills == 1 else 's'} "
                "bought: the limit is reached. Stopping.")
        else:
            log("Fewer than 5 souls left for the x5 Soul Bonus. They refill over time; "
                "buying souls with Kaku gems is off. Stopping.")
        return Finished("no_souls")

    def recover_souls(self):
        """ "You do not have enough Souls. Recover Souls?" """
        if self.buying and self._may_buy():
            self.rematched = False
            return {"tap_at": RECOVER_YES, "label": "recover_souls_yes"}
        if self.rematched:  # the bot's Rematch found too few souls
            self.rematched = False
            self.finish = self._out_of_souls()
        return {"tap_at": RECOVER_CLOSE, "label": "recover_souls_close"}

    def confirm_soul_recovery(self, screen):
        """ "Confirm Soul Recovery": the tap that spends a Kaku Gem.

        Since version 2.0 the bot's Rematch with too few souls opens this
        popup straight away, without "Recover Souls?" first."""
        rematched, self.rematched = self.rematched, False
        if not (self.buying and self._may_buy()):
            if rematched:  # the bot's Rematch found too few souls
                self.finish = self._out_of_souls()
            return {"tap_at": CONFIRM_NO, "label": "confirm_soul_recovery_no"}
        if not costs_one_gem(screen, self.cost_tpl):
            self.price_looks += 1
            if self.price_looks < PRICE_LOOKS:
                return dict(WAIT_FOR_PRICE)  # still buying: the next look may read it
            self.price_looks = 0
            log(PRICE_REFUSED)
            self.finish = Finished("no_souls")
            self.buying = False
            return {"tap_at": CONFIRM_NO, "label": "confirm_soul_recovery_no (price changed)"}
        self.price_looks = 0
        self.refills += 1
        self.buying = False
        limit = f"/{self.max_refills}" if self.max_refills else ""
        log(f"Bought 5 souls for 1 Kaku Gem (refill {self.refills}{limit}).")
        return {"tap_at": CONFIRM_YES, "label": "confirm_soul_recovery_yes"}

    def cleared(self, count, runs):
        """Log line after a quest is cleared."""
        log(f"Strike run {count}/{runs} done" if runs else f"Strike run {count} done")

    def describe(self, screen, action):
        if action == "strike_list":
            best = bonus_row(screen, self.templates)
            return ("No ward with an ATK bonus" if best is None
                    else f"Details of the x{best[0]} ATK ward at y={best[1]}")
        return (f"Soul Bonus flames lit: {lit_flames(screen)}/5, "
                f"souls read as x5: {has_five_souls(screen, self.souls_tpl)}")
