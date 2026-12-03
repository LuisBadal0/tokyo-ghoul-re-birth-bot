"""Playing at a person's pace (--breaks, the app's "Take breaks").

A bot that taps to the same rhythm for hours on end is easy to tell from a
person. With breaks on:

- after a tap it now and then waits a little longer: 1 tap in 10 waits
  0.5 to 2.5 s more;
- after every 12 to 25 cleared quests it stops for 3 to 10 minutes.

Each number is drawn again every time. A break only comes right after a
cleared quest, so a battle is never left half-way, and never after the last
quest, when the bot is about to stop anyway.
"""
import random

HESITATE_CHANCE = 0.1      # share of taps followed by a longer wait
HESITATE = (0.5, 2.5)      # seconds added to such a wait
CLEARS_BETWEEN = (12, 25)  # cleared quests between two breaks
BREAK_MINUTES = (3, 10)    # length of a break


class Pacing:
    def __init__(self, on, rng=None):
        self.on = on
        self.rng = rng or random.Random()
        self.until_break = self._clears_to_next()

    def _clears_to_next(self):
        return self.rng.randint(*CLEARS_BETWEEN)

    def extra_wait(self):
        """Seconds to wait after a tap on top of the usual wait."""
        if self.on and self.rng.random() < HESITATE_CHANCE:
            return self.rng.uniform(*HESITATE)
        return 0.0

    def cleared(self, last=False):
        """A quest was cleared: the seconds of break to take now, or 0.
        last: it was the last quest of the session (no break then)."""
        if not self.on or last:
            return 0.0
        self.until_break -= 1
        if self.until_break > 0:
            return 0.0
        self.until_break = self._clears_to_next()
        return self.rng.uniform(*BREAK_MINUTES) * 60
