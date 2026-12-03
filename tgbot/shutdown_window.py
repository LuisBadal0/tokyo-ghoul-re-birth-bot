"""The "When the bot stops" window, behind the footer's Shutdown chip.

It edits the app's own shutdown switch and delay, so a change applies at once,
also to a bot that is running (the app tells it, as before).
"""
import tkinter as tk

from . import ui


class ShutdownWindow(tk.Toplevel):
    def __init__(self, master, shutdown, delay):
        super().__init__(master, bg=ui.BG)
        self.withdraw()
        self.title("When the bot stops")
        self.transient(master)
        self.resizable(False, False)

        tk.Label(self, text="When the bot stops", bg=ui.BG, fg=ui.TEXT,
                 font=("Bahnschrift SemiBold", 17)).pack(anchor="w", padx=24, pady=(20, 4))
        tk.Label(self, text="Only when it stops by itself: finished, stuck or an error. Never when you "
                            "press Stop.", bg=ui.BG, fg=ui.MUTED, font=ui.font(9), wraplength=400,
                 justify="left").pack(anchor="w", padx=24, pady=(0, 12))

        box = tk.Frame(self, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER)
        box.pack(fill="x", padx=24)
        ui.Toggle(box, "Shut down the PC", shutdown).pack(anchor="w", padx=18, pady=(14, 8))
        line = tk.Frame(box, bg=ui.PANEL)
        line.pack(anchor="w", padx=(62, 18), pady=(0, 4))
        tk.Label(line, text="after", bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10)).pack(side="left", padx=(0, 8))
        ui.Stepper(line, delay, lo=10, hi=3600, step=10).pack(side="left")
        tk.Label(line, text="seconds", bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10)).pack(side="left", padx=8)
        tk.Label(box, text="Time to cancel: Stop turns into Keep PC on while it counts down.", bg=ui.PANEL,
                 fg=ui.MUTED, font=ui.font(9), wraplength=360, justify="left").pack(
            anchor="w", padx=(62, 18), pady=(0, 14))

        footer = tk.Frame(self, bg=ui.BG)
        footer.pack(fill="x", padx=24, pady=(14, 20))
        ui.Button(footer, "Done", self.destroy).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = max(460, self.winfo_reqwidth()), self.winfo_reqheight()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - w) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        ui.dark_title_bar(self)
        self.deiconify()
        self.grab_set()
        self.focus_set()
