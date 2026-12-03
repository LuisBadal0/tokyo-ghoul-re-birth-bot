"""Playing at a person's pace: the app's "Human-like behaviour" window.

A bot that taps to the same rhythm for hours on end is easy to tell from a
person. Each part is set on its own (bot options in brackets):

- longer waits (--pause-chance, --pause-max): that share of taps waits
  0.5 s up to that many seconds more;
- breaks (--break-every, --break-minutes): after a number of cleared quests
  drawn from the range, a break of a length drawn from the other;
- tap spread (--tap-spread): how far from a button's centre a tap may land;
- a time limit (--max-hours): stop once the bot has played that long.

Numbers are drawn again every time. Breaks and the time limit only come right
after a cleared quest, so a battle is never left half-way; no break follows
the last quest, when the bot is about to stop anyway.
"""
import random
import time

TAP_SPREAD = 6        # pixels, without --tap-spread (as before this window)
PAUSE_MIN = 0.5       # seconds: the shortest longer wait
MAX_TAP_SPREAD = 15   # further, small buttons could be missed

# The app's settings ("human" in app_settings.json): what it starts with, and
# the limits of each number (lowest, highest).
DEFAULTS = {"on": True, "waits": True, "pause_chance": 10, "pause_max": 3,
            "breaks": True, "break_every": [12, 25], "break_minutes": [3, 10],
            "tap_spread": TAP_SPREAD, "max_hours": 0}
LIMITS = {"pause_chance": (1, 50), "pause_max": (1, 10), "break_every": (1, 200), "break_minutes": (1, 120),
          "tap_spread": (0, MAX_TAP_SPREAD), "max_hours": (0, 24)}


def _number(value, default, lo, hi):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(lo, min(hi, n))


def normalise(saved):
    """The human-like settings from app_settings.json (or the window), with
    anything missing or out of range put right: numbers within LIMITS, and
    a range smallest first."""
    saved = saved if isinstance(saved, dict) else {}
    out = {}
    for key, default in DEFAULTS.items():
        value = saved.get(key, default)
        if isinstance(default, bool):
            out[key] = bool(value)
        elif isinstance(default, list):
            pair = value if isinstance(value, (list, tuple)) and len(value) == 2 else default
            lo, hi = (_number(v, d, *LIMITS[key]) for v, d in zip(pair, default))
            out[key] = sorted([lo, hi])
        else:
            out[key] = _number(value, default, *LIMITS[key])
    return out


def bot_args(settings):
    """The bot's options for these settings: none when "on" is off, so the
    bot plays as fast as it goes."""
    s = normalise(settings)
    if not s["on"]:
        return []
    args = []
    if s["waits"]:
        args += ["--pause-chance", str(s["pause_chance"]), "--pause-max", str(s["pause_max"])]
    if s["breaks"]:
        args += ["--break-every", "{}-{}".format(*s["break_every"]),
                 "--break-minutes", "{}-{}".format(*s["break_minutes"])]
    args += ["--tap-spread", str(s["tap_spread"])]
    if s["max_hours"]:
        args += ["--max-hours", str(s["max_hours"])]
    return args


def parse_range(text):
    """ "12-25" -> (12, 25); "15" -> (15, 15). ValueError when it is not
    one or two whole numbers of 1 or more, smallest first."""
    parts = str(text).replace(" ", "").split("-")
    if len(parts) not in (1, 2) or not all(p.isdigit() for p in parts):
        raise ValueError(f"{text!r} is not a number or a range such as 12-25")
    lo, hi = int(parts[0]), int(parts[-1])
    if lo < 1 or hi < lo:
        raise ValueError(f"{text!r}: use numbers of 1 or more, smallest first")
    return lo, hi


class Pacing:
    def __init__(self, pause_chance=0, pause_max=0, break_every=None, break_minutes=None, max_hours=0,
                 rng=None, clock=None):
        self.pause_chance = max(0, min(100, pause_chance)) / 100
        self.pause_max = max(PAUSE_MIN, pause_max)
        self.break_every, self.break_minutes = break_every, break_minutes
        self.max_hours = max_hours
        self.rng = rng or random.Random()
        self.clock = clock or (lambda: time.time())
        self.started = self.clock()
        self.until_break = self._quests_to_next()

    @classmethod
    def from_args(cls, args):
        """The pace the bot's options ask for (none: as fast as it goes)."""
        return cls(getattr(args, "pause_chance", 0) or 0, getattr(args, "pause_max", 0) or 0,
                   getattr(args, "break_every", None), getattr(args, "break_minutes", None),
                   getattr(args, "max_hours", 0) or 0)

    def _quests_to_next(self):
        return self.rng.randint(*self.break_every) if self.break_every and self.break_minutes else 0

    def extra_wait(self):
        """Seconds to wait after a tap on top of the usual wait."""
        if self.pause_chance and self.rng.random() < self.pause_chance:
            return self.rng.uniform(PAUSE_MIN, self.pause_max)
        return 0.0

    def cleared(self, last=False):
        """A quest was cleared: the seconds of break to take now, or 0.
        last: it was the last quest of the session (no break then)."""
        if not self.until_break or last:
            return 0.0
        self.until_break -= 1
        if self.until_break > 0:
            return 0.0
        self.until_break = self._quests_to_next()
        return self.rng.uniform(*self.break_minutes) * 60

    def time_up(self):
        """Whether the bot has played as long as --max-hours allows."""
        return bool(self.max_hours) and self.clock() - self.started >= self.max_hours * 3600
