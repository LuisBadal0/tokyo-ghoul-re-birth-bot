"""Raid mode: raid targets picked at random, on the difficulty you choose
(C, B or A), one after another, until the souls run out.

Territory > Raid lists the raid targets: a boss in a ward, with its HP. Each
time the bot comes to the list it scrolls it a random distance (with ADB
taps), then opens the Details of a target picked at random among those on
screen. On the target's screen it selects the difficulty (C costs 1 soul a
run, B 2 and A 3; default C) and presses Commence Raid, then Commence Raid again on the
team screen (modes/raid.json). The battle plays on Auto and its results go
by with the shared rules. When the target still has HP the game comes back
to its screen; when the players together brought its HP to 0, it says "Raid
Target Defeated" and goes back to the Territory map, and the bot opens Raid
again.

Souls: one refills an hour, up to 9. With too few left, Commence Raid opens
"Recover Souls?", then "Confirm Soul Recovery" (1 Kaku Gem for 5 souls), the
same popups as Strike's. By default the bot closes the offer and stops. With
buying turned on (--buy-souls) it answers Yes to both, up to --max-refills
times, only when the price reads exactly 1 Kaku Gem and only for an offer its
own Commence Raid opened; any other price gets No and the bot stops.
"""
import random

import cv2

from .common import Finished, log
from .strike import (CONFIRM_NO, CONFIRM_YES, PRICE_LOOKS, PRICE_REFUSED, RECOVER_CLOSE, RECOVER_YES,
                     WAIT_FOR_PRICE, costs_one_gem)
from .vision import looks

# The Raid list: the Details button of each target.
LIST_REGION = [40, 440, 1040, 1480]
DETAILS_THRESHOLD = 0.9
SCROLL_FROM = (540, 1300)
MAX_SCROLL = 900  # pixels; past the end the list just stops

# The target's screen: difficulty buttons C, B and A, with their soul cost.
# The one selected is bright cyan (brightness about 190), the others dark
# teal (about 75); it is read on the bar left of the letter.
BUTTON_Y = 1230
DIFFICULTIES = {"C": (336, 1), "B": (538, 2), "A": (742, 3)}  # x of the button, souls a run
SELECTED_ABOVE = 130
COMMENCE = (540, 1618)
MAX_SELECT_TRIES = 6


def button(difficulty):
    """(x, y) of a difficulty's button."""
    return DIFFICULTIES[difficulty][0], BUTTON_Y


def selected(screen, difficulty):
    """True when `difficulty` (C, B or A) is the one selected."""
    x = DIFFICULTIES[difficulty][0]
    bar = screen[BUTTON_Y - 15:BUTTON_Y + 15, x - 60:x - 30]
    return cv2.cvtColor(bar, cv2.COLOR_BGR2HSV)[:, :, 2].mean() > SELECTED_ABOVE


def all_details(screen, template, threshold=DETAILS_THRESHOLD):
    """[(x, y)] of every Details button in the Raid list, top to bottom."""
    if template is None:
        return []
    x1, y1, x2, y2 = LIST_REGION
    area = screen[y1:y2, x1:x2]
    th, tw = template.shape[:2]
    if th > area.shape[0] or tw > area.shape[1]:
        return []
    scores = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
    found = []
    while True:
        _, best, _, (x, y) = cv2.minMaxLoc(scores)
        if best < threshold:
            return sorted(found, key=lambda p: p[1])
        scores[max(0, y - th):y + th] = -1  # one button per row
        found.append((x1 + x + tw // 2, y1 + y + th // 2))


class Raid:
    """Handles the "raid_list" and "raid_target" actions of modes/raid.json,
    and the soul offer while it plays.

    Each returns how to change the rule's tap: {"tap_at", "tap", "label",
    "name"}; an empty dict keeps the rule as it is.
    """

    def __init__(self, templates, buy_souls=False, max_refills=0, pick=random.choice, difficulty="C"):
        self.difficulty = difficulty.upper()
        self.details_tpls = looks(templates, "raid_details")  # every look of the button
        self.cost_tpl = looks(templates, "soul_cost_1_gem")
        self.buy_souls = buy_souls
        self.max_refills = max_refills  # 0 = no limit
        self.refills = 0         # souls bought this session
        self.pick = pick         # chooses the target (and the scroll); random
        self.scrolled = False    # the list was scrolled on this visit
        self.commenced = False   # Commence Raid pressed: an offer now means no souls
        self.buying = False      # Yes on the offer: its Confirm may spend a gem
        self.price_looks = 0     # looks at an offer whose price does not read as 1 Kaku Gem
        self.select_tries = 0
        self.finish = None       # stop once back on the target's screen

    def announce(self):
        cost = DIFFICULTIES[self.difficulty][1]
        log(f"Raid: a raid target picked at random, difficulty {self.difficulty} "
            f"({cost} soul{'' if cost == 1 else 's'} a run), until the souls run out")
        if self.buy_souls:
            limit = f"up to {self.max_refills} time{'' if self.max_refills == 1 else 's'}" if self.max_refills \
                else "with no limit"
            log(f"Out of souls, it buys 5 for 1 Kaku Gem, {limit}.")

    def _details(self, screen):
        """The targets' Details buttons, in whichever look the game draws them."""
        for template in self.details_tpls:
            buttons = all_details(screen, template)
            if buttons:
                return buttons
        return []

    def _may_buy(self):
        return self.buy_souls and (not self.max_refills or self.refills < self.max_refills)

    def raid_list(self, screen, dev=None):
        if not self.scrolled and getattr(dev, "adb_input", False):
            # Once per visit, so targets further down can be picked too.
            self.scrolled = True
            distance = self.pick(range(0, MAX_SCROLL + 1, 100))
            if distance:
                x, y = SCROLL_FROM
                dev.swipe(x, y, x, y - distance, 600)
                # its own name, so the rule's cooldown does not hold back opening a target
                return {"tap": False, "label": f"scroll_raid_list ({distance} px)", "name": "scroll_raid_list"}
        buttons = self._details(screen)
        if not buttons:
            log("The Raid list has no target to open (or the Territory Battle is over). Stopping.")
            raise Finished("no_raid")
        chosen = self.pick(buttons)
        row = buttons.index(chosen) + 1
        return {"tap_at": chosen, "label": f"open_raid_target (row {row} of {len(buttons)} on screen)"}

    def raid_target(self, screen):
        if self.finish:
            raise self.finish
        self.scrolled = False  # the next visit to the list scrolls again
        if any(selected(screen, each) for each in DIFFICULTIES):
            # Not dimmed by a popup (one difficulty always shows as selected):
            # an offer left open is closed by now.
            self.buying, self.price_looks = False, 0
        d = self.difficulty
        if not selected(screen, d):
            self.select_tries += 1
            if self.select_tries > MAX_SELECT_TRIES:
                log(f"Difficulty {d} will not stay selected (is it locked?). Stopping.")
                raise Finished("stuck")
            # its own name, so the rule's cooldown does not hold back Commence Raid
            name = f"select_difficulty_{d.lower()}"
            return {"tap_at": button(d), "label": name, "name": name}
        self.select_tries = 0
        self.commenced = True
        return {"tap_at": COMMENCE, "label": f"commence_raid (difficulty {d})"}

    def _out_of_souls(self):
        if self.buy_souls:
            log(f"Too few souls left for a raid, and {self.refills} refill{'' if self.refills == 1 else 's'} "
                "bought: the limit is reached. Stopping.")
        else:
            log("Too few souls left for a raid. One refills an hour; buying souls with Kaku gems is off. Stopping.")
        return Finished("no_raid_souls")

    def recover_souls(self):
        """ "You do not have enough Souls. Recover Souls?" """
        commenced, self.commenced = self.commenced, False
        if commenced and self._may_buy():
            self.buying = True
            return {"tap_at": RECOVER_YES, "label": "recover_souls_yes"}
        self.buying = False
        if commenced:  # the bot's Commence Raid found no souls
            self.finish = self._out_of_souls()
        return {"tap_at": RECOVER_CLOSE, "label": "recover_souls_close"}

    def confirm_soul_recovery(self, screen):
        """ "Confirm Soul Recovery": the tap that spends a Kaku Gem.

        Since version 2.0 the bot's Commence Raid with too few souls opens
        this popup straight away, without "Recover Souls?" first: that
        counts as Yes on "Recover Souls?" when buying, else the bot stops."""
        commenced, self.commenced = self.commenced, False
        if commenced:
            if not self._may_buy():
                self.buying = False
                self.finish = self._out_of_souls()
                return {"tap_at": CONFIRM_NO, "label": "confirm_soul_recovery_no"}
            self.buying = True
        buying, self.buying = self.buying, False
        if not (buying and self._may_buy()):
            return {"tap_at": CONFIRM_NO, "label": "confirm_soul_recovery_no"}
        if not costs_one_gem(screen, self.cost_tpl):
            self.price_looks += 1
            if self.price_looks < PRICE_LOOKS:
                self.buying = True  # the next look may read it
                return dict(WAIT_FOR_PRICE)
            self.price_looks = 0
            log(PRICE_REFUSED)
            self.finish = Finished("no_raid_souls")
            return {"tap_at": CONFIRM_NO, "label": "confirm_soul_recovery_no (price changed)"}
        self.price_looks = 0
        self.refills += 1
        limit = f"/{self.max_refills}" if self.max_refills else ""
        log(f"Bought 5 souls for 1 Kaku Gem (refill {self.refills}{limit}).")
        return {"tap_at": CONFIRM_YES, "label": "confirm_soul_recovery_yes"}

    def cleared(self, count, runs):
        """Log line after a raid is cleared."""
        log(f"Raid run {count}/{runs} done" if runs else f"Raid run {count} done")

    def describe(self, screen, action):
        if action == "raid_list":
            buttons = self._details(screen)
            return "No raid target in the list" if not buttons else f"Targets' Details on screen at {buttons}"
        return f"Difficulty {self.difficulty} selected: {selected(screen, self.difficulty)}"
