"""The "Human-like behaviour" window: how the bot plays at a person's pace.

It edits a copy of the settings (tgbot/pacing.py says what each one does)
and hands them back on Save; Cancel or closing the window keeps them as
they were. They apply from the next Start.
"""
import tkinter as tk

from . import pacing, ui


class HumanWindow(tk.Toplevel):
    def __init__(self, master, settings, on_save):
        super().__init__(master, bg=ui.BG)
        self.withdraw()
        self.title("Human-like behaviour")
        self.transient(master)
        self.resizable(False, False)
        self.on_save = on_save
        s = pacing.normalise(settings)
        self.vars = {
            "on": tk.BooleanVar(self, s["on"]),
            "waits": tk.BooleanVar(self, s["waits"]),
            "pause_chance": tk.StringVar(self, s["pause_chance"]),
            "pause_max": tk.StringVar(self, s["pause_max"]),
            "breaks": tk.BooleanVar(self, s["breaks"]),
            "every_lo": tk.StringVar(self, s["break_every"][0]),
            "every_hi": tk.StringVar(self, s["break_every"][1]),
            "minutes_lo": tk.StringVar(self, s["break_minutes"][0]),
            "minutes_hi": tk.StringVar(self, s["break_minutes"][1]),
            "tap_spread": tk.StringVar(self, s["tap_spread"]),
            "max_hours": tk.StringVar(self, s["max_hours"]),
        }
        v = self.vars

        tk.Label(self, text="Human-like behaviour", bg=ui.BG, fg=ui.TEXT,
                 font=("Bahnschrift SemiBold", 17)).pack(anchor="w", padx=24, pady=(20, 4))
        tk.Label(self, text="Plays less like a bot, so it is harder to notice. Using a bot can still "
                            "break the game's rules.", bg=ui.BG, fg=ui.MUTED, font=ui.font(9),
                 wraplength=520, justify="left").pack(anchor="w", padx=24, pady=(0, 12))

        box = tk.Frame(self, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER)
        box.pack(fill="x", padx=24)
        top = tk.Frame(box, bg=ui.PANEL)
        top.pack(fill="x", padx=18, pady=(14, 10))
        ui.Toggle(top, "Play like a person", v["on"]).pack(side="left")
        tk.Frame(box, bg=ui.BORDER, height=1).pack(fill="x", padx=18)
        self.body = tk.Frame(box, bg=ui.PANEL)
        self.body.pack(fill="x", padx=18, pady=(6, 14))

        self._row("Longer waits", v["waits"],
                  [(v["pause_chance"], 1, 50, 1), "% of taps wait up to", (v["pause_max"], 1, 10, 1), "s more"],
                  "Now and then a tap is followed by a pause, as when a person looks away.")
        self._row("Breaks", v["breaks"],
                  ["every", (v["every_lo"], 1, 200, 1), "to", (v["every_hi"], 1, 200, 1), "quests, for",
                   (v["minutes_lo"], 1, 120, 1), "to", (v["minutes_hi"], 1, 120, 1), "minutes"],
                  "Only after a cleared quest, never in a battle. Each number is drawn again every time.")
        self._row("Tap spread", None,
                  ["taps land up to", (v["tap_spread"], 0, pacing.MAX_TAP_SPREAD, 1), "px from a button's centre"],
                  "A person never taps the same pixel twice. Wider than this could miss small buttons.")
        self._row("Time limit", None,
                  ["stop after", (v["max_hours"], 0, 24, 1), "hours of play  (0 = no limit)"],
                  "Stops once the quest in play is cleared. A ward queue continues from there next time.",
                  last=True)

        footer = tk.Frame(self, bg=ui.BG)
        footer.pack(fill="x", padx=24, pady=(14, 20))
        tk.Label(footer, text="Applies from the next Start.", bg=ui.BG, fg=ui.MUTED,
                 font=ui.font(9)).pack(side="left")
        ui.Button(footer, "Save", self.save).pack(side="right")
        ui.Button(footer, "Cancel", self.destroy, kind="ghost").pack(side="right", padx=(0, 10))
        ui.Button(footer, "Defaults", self.defaults, kind="ghost").pack(side="right", padx=(0, 10))

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = max(600, self.winfo_reqwidth()), self.winfo_reqheight()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - w) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        ui.dark_title_bar(self)
        self.deiconify()
        self.grab_set()
        self.focus_set()

    def _row(self, title, switch, parts, note, last=False):
        """A setting: its name (with an on/off switch, or none), its numbers
        in a sentence, and a note under them."""
        row = tk.Frame(self.body, bg=ui.PANEL)
        row.pack(fill="x", pady=(8, 0 if last else 4))
        head = tk.Frame(row, bg=ui.PANEL)
        head.pack(fill="x")
        if switch is not None:
            ui.Toggle(head, title, switch).pack(side="left")
        else:
            tk.Label(head, text=title, bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10, "bold")).pack(side="left")
        line = tk.Frame(row, bg=ui.PANEL)
        line.pack(fill="x", pady=(6, 2), padx=(44 if switch is not None else 0, 0))
        for i, part in enumerate(parts):
            if isinstance(part, str):
                tk.Label(line, text=part, bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10)).pack(
                    side="left", padx=(0 if i == 0 else 6, 6))
            else:
                var, lo, hi, step = part
                ui.Stepper(line, var, lo=lo, hi=hi, step=step, width=3).pack(side="left")
        tk.Label(row, text=note, bg=ui.PANEL, fg=ui.MUTED, font=ui.font(9), wraplength=500,
                 justify="left").pack(anchor="w", padx=(44 if switch is not None else 0, 0))

    def values(self):
        """The settings as the window shows them, put right (pacing.normalise)."""
        v = self.vars
        return pacing.normalise({
            "on": v["on"].get(), "waits": v["waits"].get(), "breaks": v["breaks"].get(),
            "pause_chance": v["pause_chance"].get(), "pause_max": v["pause_max"].get(),
            "break_every": [v["every_lo"].get(), v["every_hi"].get()],
            "break_minutes": [v["minutes_lo"].get(), v["minutes_hi"].get()],
            "tap_spread": v["tap_spread"].get(), "max_hours": v["max_hours"].get(),
        })

    def defaults(self):
        d = pacing.DEFAULTS
        for key in ("on", "waits", "breaks", "pause_chance", "pause_max", "tap_spread", "max_hours"):
            self.vars[key].set(d[key])
        self.vars["every_lo"].set(d["break_every"][0])
        self.vars["every_hi"].set(d["break_every"][1])
        self.vars["minutes_lo"].set(d["break_minutes"][0])
        self.vars["minutes_hi"].set(d["break_minutes"][1])

    def save(self):
        values = self.values()
        self.grab_release()
        self.destroy()
        self.on_save(values)
