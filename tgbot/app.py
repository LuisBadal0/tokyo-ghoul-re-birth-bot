"""The launcher window (TokyoGhoulBot.exe, or  python app.py).

Click wards to queue them, in the order you want them played, set how many
runs and which difficulty, and press Start. The bot runs as a second process of the same
program (`--bot ...`), so its output can be shown here and Stop can end it.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from . import __version__, pacing, paths, release_notes, ui, updater, wards
from .banner import banner_path
from .common import NO_WINDOW, cancel_shutdown, run_hidden, shutdown_pc
from .human import HumanWindow
from .shutdown_window import ShutdownWindow
from .notify import notify_stop
from .story import BOOKS

FROZEN = getattr(sys, "frozen", False)
TITLE = "Tokyo Ghoul bot"


class WhatsNew(tk.Toplevel):
    """"What's new in vX.Y.Z": this version's CHANGELOG.md section, shown the
    first time a version starts. Without notes it links to the release page."""

    def __init__(self, master, version, notes, on_close):
        super().__init__(master, bg=ui.BG)
        self.withdraw()
        self.title(f"What's new in v{version}")
        self.transient(master)
        self.resizable(True, True)
        self.minsize(480, 320)
        self.on_close = on_close

        tk.Label(self, text=f"What's new in v{version}", bg=ui.BG, fg=ui.TEXT,
                 font=("Bahnschrift SemiBold", 17)).pack(anchor="w", padx=24, pady=(20, 10))
        footer = tk.Frame(self, bg=ui.BG)
        footer.pack(side="bottom", fill="x", padx=24, pady=(10, 20))
        ui.Button(footer, "Got it", self.close).pack(side="right")
        ui.Button(footer, "Release page", lambda: webbrowser.open(release_notes.release_url(version)),
                  kind="ghost").pack(side="right", padx=(0, 10))

        box = tk.Frame(self, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER)
        box.pack(fill="both", expand=True, padx=24)
        self.text = tk.Text(box, bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10), relief="flat", wrap="word",
                            padx=18, pady=14, spacing1=2, spacing3=2, cursor="arrow",
                            highlightthickness=0, width=70, height=20)
        bar = ttk.Scrollbar(box, orient="vertical", command=self.text.yview, style="Dark.Vertical.TScrollbar")
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("heading", font=ui.font(11, "bold"), foreground=ui.ACCENT,
                                spacing1=12, spacing3=4)
        self.text.tag_configure("bullet", lmargin1=6, lmargin2=22, spacing3=6)
        self.text.tag_configure("paragraph", spacing3=8)
        self.text.tag_configure("bold", font=ui.font(10, "bold"))
        self.text.tag_configure("code", font=(ui.MONO, 10), foreground=ui.BLUE)
        self.show(notes)
        self.text.configure(state="disabled")

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Return>", lambda e: self.close())
        self.update_idletasks()
        w, h = 680, 560
        x = master.winfo_rootx() + max(0, (master.winfo_width() - w) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        ui.dark_title_bar(self)
        self.deiconify()
        self.grab_set()
        self.focus_set()

    def show(self, notes):
        if not notes:
            self.text.insert("end", "This version's notes are on the release page.", "paragraph")
            return
        first = True
        for kind, parts in release_notes.parse(notes):
            if not first:
                self.text.insert("end", "\n")
            first = False
            if kind == "bullet":
                self.text.insert("end", "•  ", ("bullet",))
            for text, style in parts:
                self.text.insert("end", text, (kind,) + ((style,) if style else ()))

    def close(self):
        self.grab_release()
        self.destroy()
        self.on_close()


class WardCard(tk.Frame):
    """One ward: order badge, banner, editable name, runs and difficulty.
    Clicking the card (not its inputs) adds it to or removes it from the queue."""

    def __init__(self, master, app, number, info):
        super().__init__(master, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER)
        self.app, self.number = app, number
        self.selected = self.hovered = self.changed = False
        self.runs = tk.StringVar(value="10")
        self.diff = tk.StringVar(value="A")
        self.name = tk.StringVar(value=info.get("name", ""))

        self.strip = tk.Frame(self, width=4, bg=ui.CARD)
        self.strip.pack(side="left", fill="y")
        body = tk.Frame(self, bg=ui.CARD)
        body.pack(side="left", fill="both", expand=True, padx=(10, 14), pady=10)
        body.grid_columnconfigure(2, weight=1)

        self.badge = ui.Badge(body, ui.CARD)
        self.badge.grid(row=0, column=0, padx=(0, 12))
        banner = self.banner = tk.Label(body, bg=ui.CARD, cursor="hand2")
        self.set_banner()
        banner.grid(row=0, column=1, padx=(0, 16))

        text = tk.Frame(body, bg=ui.CARD, cursor="hand2")
        text.grid(row=0, column=2, sticky="w")
        numrow = tk.Frame(text, bg=ui.CARD, cursor="hand2")
        numrow.pack(anchor="w")
        num = tk.Label(numrow, text=f"WARD #{number}", bg=ui.CARD, fg=ui.ACCENT, font=ui.font(8, "bold"),
                       cursor="hand2")
        num.pack(side="left")
        # Shown when the bot found this ward is no longer what its name says.
        self.changed_lbl = tk.Label(numrow, text="CHANGED", bg=ui.CARD, fg=ui.AMBER, font=ui.font(8, "bold"),
                                    cursor="hand2")
        # The name the game gives the ward; the bot keeps it up to date.
        name = tk.Label(text, textvariable=self.name, bg=ui.CARD, fg=ui.TEXT, font=ui.font(11, "bold"),
                        cursor="hand2")
        name.pack(anchor="w", pady=(2, 2))
        rew = self.reward = tk.Label(text, bg=ui.CARD, fg=ui.MUTED, font=ui.font(9), cursor="hand2")
        self._show_reward(info)
        rew.pack(anchor="w")

        runs_box = tk.Frame(body, bg=ui.CARD)
        runs_box.grid(row=0, column=3, padx=(12, 16))
        runs_lbl = tk.Label(runs_box, text="RUNS", bg=ui.CARD, fg=ui.FAINT, font=ui.font(8, "bold"))
        runs_lbl.pack(anchor="w")
        self.stepper = ui.Stepper(runs_box, self.runs, lo=1)
        self.stepper.pack(pady=(3, 0))

        diff_box = tk.Frame(body, bg=ui.CARD)
        diff_box.grid(row=0, column=4)
        diff_lbl = tk.Label(diff_box, text="DIFFICULTY", bg=ui.CARD, fg=ui.FAINT, font=ui.font(8, "bold"))
        diff_lbl.pack(anchor="w")
        ui.Segmented(diff_box, [("C", "C"), ("B", "B"), ("A", "A")], self.diff, small=True).pack(pady=(3, 0))

        self.paintable = [self, self.strip, body, self.badge, banner, text, numrow, num, self.changed_lbl, name,
                          rew, runs_box, runs_lbl, diff_box, diff_lbl]
        for w in (self, body, self.badge, banner, text, numrow, num, self.changed_lbl, name, rew):
            w.bind("<Button-1>", lambda e: app.toggle(self.number))
        for w in self.paintable:
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
        for v in (self.runs, self.diff):
            v.trace_add("write", lambda *a: app.update_summary())
        self._paint()

    def _enter(self, _):
        if not self.hovered:
            self.hovered = True
            self._paint()

    def _leave(self, e):
        if not ui.inside(self, self.winfo_containing(e.x_root, e.y_root)):
            self.hovered = False
            self._paint()

    def set_order(self, position):
        """position: 1, 2, ... in the queue, or None."""
        self.selected = position is not None
        self.badge.set(position)
        self._paint()

    def set_banner(self):
        """Show the ward's banner: the one captured from the game, else the shipped one."""
        path = banner_path(self.number)
        self.image = tk.PhotoImage(file=path).subsample(3, 3) if path else None
        self.banner.configure(image=self.image or "")

    def _show_reward(self, info):
        reward = info.get("reward", "")
        self.reward.configure(text=f"Rewards: {reward}" if reward else " ")

    def set_info(self, info):
        """The ward's name, reward and banner again, after it was updated."""
        self.name.set(info.get("name", ""))
        self._show_reward(info)
        self.set_banner()

    def set_changed(self, changed):
        """Mark the ward as changed in the game (or clear the mark)."""
        self.changed = changed
        if changed:
            self.changed_lbl.pack(side="left", padx=(8, 0))
        else:
            self.changed_lbl.pack_forget()

    def _paint(self):
        if self.selected:
            bg = "#311a21" if self.hovered else ui.CARD_ON
        else:
            bg = ui.CARD_HOVER if self.hovered else ui.CARD
        for w in self.paintable:
            w.configure(bg=bg)
        self.strip.configure(bg=ui.ACCENT if self.selected else bg)
        self.configure(highlightbackground=ui.ACCENT_DARK if self.selected else ui.BORDER)

    def runs_value(self):
        return self.stepper.value()


class BookCard(tk.Frame):
    """One story book (its title art and name); click to choose it."""

    def __init__(self, master, key, variable):
        super().__init__(master, bg=ui.CARD_HOVER, highlightthickness=2, highlightbackground=ui.BORDER,
                         cursor="hand2")
        self.key, self.var = key, variable
        inner = tk.Frame(self, bg=ui.CARD_HOVER, width=262, height=112, cursor="hand2")
        inner.pack(padx=2, pady=2)
        inner.pack_propagate(False)
        art = tk.Label(inner, bg=ui.CARD_HOVER, cursor="hand2")
        path = os.path.join(paths.TEMPLATES, "story", f"book_{key.replace('-', '_')}.png")
        if os.path.exists(path):
            self.image = tk.PhotoImage(file=path).zoom(3).subsample(8)  # 37.5 %
            art.configure(image=self.image)
        art.pack(expand=True, pady=(10, 0))
        name = tk.Label(inner, text=BOOKS[key], bg=ui.CARD_HOVER, fg=ui.TEXT, font=ui.font(10, "bold"),
                        cursor="hand2")
        name.pack(pady=(4, 10))
        self.parts = [self, inner, art, name]
        for w in self.parts:
            w.bind("<Button-1>", lambda e: self.var.set(self.key))
        variable.trace_add("write", lambda *a: self._paint())
        self._paint()

    def _paint(self):
        on = self.var.get() == self.key
        bg = ui.CARD_ON if on else ui.CARD_HOVER
        for w in self.parts:
            w.configure(bg=bg)
        self.configure(highlightbackground=ui.ACCENT if on else ui.BORDER)


class NowText:
    """What the bot is doing right now ("Ward #3 Kanei"), or how the last run
    ended. The line under the title shows it; configure/cget like a Label."""

    def __init__(self, text=""):
        self.text = text

    def configure(self, text=None, **_):
        if text is not None:
            self.text = text

    def cget(self, _key):
        return self.text


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        # Stay hidden until built and dark: otherwise Windows shows a light
        # window and title bar first.
        self.withdraw()
        self._loading = True  # skip summary updates while the cards are filled in
        self.title(TITLE)
        self.configure(bg=ui.BG)
        self.geometry("960x1000")
        self.minsize(900, 760)
        if os.path.exists(paths.ICON):
            try:
                self.iconbitmap(default=paths.ICON)
            except tk.TclError:
                pass
        ui.style_scrollbars(self)

        self.proc = None
        self.lines = queue.Queue()
        self.info = wards.load_info()
        self.order = []  # ward numbers in play order
        self.cards = {}
        self.mode = tk.StringVar(value="wards")
        self.story_runs = tk.StringVar(value="0")
        self.book = tk.StringVar(value="tg")
        self.story_diff = tk.StringVar(value="normal")
        self.strike_runs = tk.StringVar(value="0")
        self.buy_souls = tk.BooleanVar(value=False)
        self.max_refills = tk.StringVar(value="5")
        self.raid_runs = tk.StringVar(value="0")
        self.raid_diff = tk.StringVar(value="C")
        self.raid_buy_souls = tk.BooleanVar(value=False)
        self.raid_max_refills = tk.StringVar(value="5")
        self.shutdown = tk.BooleanVar()
        self.auto_repeat = tk.BooleanVar(value=False)  # ward queue: the game's AutoRepeat, 10 runs at a time
        self.human = pacing.normalise({})  # how the bot plays at a person's pace (tgbot/human.py)
        self.delay = tk.StringVar(value="60")
        self.total = 0  # quests this run will play (0 = open-ended)
        self.stop_reason = None
        self.error_detail = ""
        self.run_shutdown = False  # the shutdown choice of the run in progress
        self.run_delay = 60
        self.running = False           # a bot process is going (until its output ends)
        self.bot_started = False       # it got past set-up ("Running." line)
        self.shutdown_pending = False  # a shutdown is counting down; Stop cancels it
        # The ward queue being played: [{"ward", "runs", "diff", "base", "done"}],
        # base = runs done before this session, done = runs done in all.
        self.run_queue = []
        self.run_pos = 0     # index of the ward being played
        self.count_base = 0  # runs of the queue done before this session
        self.seen_version = None  # the last version whose "What's new" was shown

        self._build_header()
        self._build_log()
        self._build_footer()
        self._build_body()
        self._restore()
        self._loading = False
        self.update_summary()
        ui.dark_title_bar(self)
        ui.fast_resize(self)
        self.deiconify()
        self.bind_all("<MouseWheel>", self._wheel)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(150, self._pump)
        self.updater = updater.Updater()
        self._start_updates()
        self.after(300, self._whats_new)

    def _whats_new(self):
        """After an update (or the first start), show this version's notes once."""
        if self.seen_version == __version__:
            return

        def seen():
            self.seen_version = __version__
            self._store()

        WhatsNew(self, __version__, release_notes.for_version(__version__), seen)

    # ---------- layout ----------
    def _build_header(self):
        top = tk.Frame(self, bg=ui.BG)
        top.pack(fill="x", padx=24, pady=(18, 0))
        ui.Tile(top, ui.BG).pack(side="left")
        words = tk.Frame(top, bg=ui.BG)
        words.pack(side="left", padx=(14, 0))
        line = tk.Frame(words, bg=ui.BG)
        line.pack(anchor="w")
        tk.Label(line, text="TOKYO GHOUL", bg=ui.BG, fg=ui.TEXT, font=("Bahnschrift SemiBold", 21)).pack(side="left")
        tk.Label(line, text="re:BIRTH", bg=ui.ACCENT, fg="#ffffff", font=("Bahnschrift SemiBold", 9),
                 padx=6, pady=0).pack(side="left", padx=(10, 0), pady=(6, 0))
        # The line under the title is the status: what the bot is doing, how
        # the last run ended, or (when idle) just the version.
        self.pill = ui.StatusLine(words, ui.BG)
        self.pill.pack(anchor="w")
        self.now_lbl = NowText("Not running")
        self.finish_text = ""  # how the last run ended, shown until the next Start

        # Always there: checks for a new version on demand, then offers the update.
        upd = tk.Frame(top, bg=ui.BG)
        upd.pack(side="right")
        self.update_note = tk.Label(upd, bg=ui.BG, fg=ui.MUTED, font=ui.font(9))
        self.update_note.pack(side="left", padx=(0, 8))
        self.update_btn = ui.DownloadButton(upd, self._update_clicked, ui.BG)
        self.update_btn.pack(side="left")
        self.restart_btn = ui.Button(upd, "\u21bb  RESTART", self._update_clicked, kind="success", size=10,
                                     padx=14, pady=6)
        self._update_tip = ""
        ui.Tooltip(self.update_btn, lambda: self._update_tip)
        ui.Tooltip(self.restart_btn, lambda: self._update_tip)
        self._note_job = None
        self._manual_check = False  # the last check was a click: say how it went

        # A thin progress line across the window, under the header.
        self.bar = ui.ProgressBar(self, ui.BG, height=3)
        self.bar.pack(fill="x", pady=(14, 0))

        bar = tk.Frame(self, bg=ui.BG)
        bar.pack(fill="x", padx=24, pady=(14, 6))
        # Shown under the header when the bot finds a ward the game changed.
        self.changed_bar = tk.Frame(self, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.AMBER)
        tk.Label(self.changed_bar, text="⚠  The game's wards seem to have changed.", bg=ui.PANEL,
                 fg=ui.AMBER, font=ui.font(10, "bold"), anchor="w").pack(side="left", padx=12, pady=8)
        tk.Label(self.changed_bar, text="Wards marked CHANGED are skipped. Their screens are saved in unknown/.",
                 bg=ui.PANEL, fg=ui.MUTED, font=ui.font(9), anchor="w").pack(side="left", pady=8)
        ui.Button(self.changed_bar, "Update wards", self.scan_wards, kind="ghost", size=9, padx=10,
                  pady=3).pack(side="right", padx=10)
        self._mode_bar = bar
        self.mode_switch = ui.Segmented(bar, [("wards", "Territory wards"), ("story", "Story"),
                                              ("strike", "Strike"), ("raid", "Raid")], self.mode,
                                        command=self._mode_changed)
        self.mode_switch.pack(side="left")
        self.summary = tk.Label(bar, bg=ui.BG, fg=ui.MUTED, font=ui.font(10), anchor="e")
        self.summary.pack(side="right")

    def _build_body(self):
        self.body = tk.Frame(self, bg=ui.BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=(6, 8))

        # Territory wards: a scrolling list of cards.
        self.wards_panel = tk.Frame(self.body, bg=ui.BG)
        head = tk.Frame(self.wards_panel, bg=ui.BG)
        head.pack(fill="x", pady=(0, 8))
        tk.Label(head, text="Click wards to queue them.", bg=ui.BG, fg=ui.MUTED, font=ui.font(9)).pack(side="left")
        update = ui.Button(head, "Update wards", self.scan_wards, kind="subtle", size=9, padx=10, pady=3)
        update.pack(side="right")
        ui.Tooltip(update, "Open every ward in Territory > Incident, update the ones the game changed "
                           "and add new ones (the bot taps Details and Back only)")
        ui.Button(head, "Clear queue", self._clear, kind="subtle", size=9, padx=10, pady=3).pack(side="right",
                                                                                                 padx=(0, 6))
        # Runs for every ward at once.
        self.all_runs = tk.StringVar(value="10")
        ui.Button(head, "Set all", self._set_all_runs, kind="subtle", size=9, padx=10,
                  pady=3).pack(side="right", padx=(6, 16))
        ui.Stepper(head, self.all_runs, lo=1).pack(side="right")
        tk.Label(head, text="ALL RUNS", bg=ui.BG, fg=ui.FAINT, font=ui.font(8, "bold")).pack(side="right", padx=(0, 8))
        # Difficulty for every ward: clicking C, B or A applies it at once.
        self.all_diff = tk.StringVar(value="")
        ui.Segmented(head, [("C", "C"), ("B", "B"), ("A", "A")], self.all_diff, command=self._set_all_diff,
                     small=True).pack(side="right", padx=(0, 16))
        tk.Label(head, text="ALL DIFFICULTY", bg=ui.BG, fg=ui.FAINT,
                 font=ui.font(8, "bold")).pack(side="right", padx=(0, 8))

        row = tk.Frame(self.wards_panel, bg=ui.BG)
        row.pack(fill="both", expand=True)
        self._build_queue_panel(row)
        area = tk.Frame(row, bg=ui.BG)
        area.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg=ui.BG, highlightthickness=0)
        bar = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview, style="Dark.Vertical.TScrollbar")
        self._card_items, self._cards_width, self._cards_job = [], 0, None
        self.canvas.bind("<Configure>", self._list_resized)
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y", padx=(8, 0))
        self.list_area = area

        # Only wards listed in wards.json are offered. Their label images in
        # data/wards/labels stay either way: the bot needs every label to tell
        # look-alike rows (#3 / #8) apart in the Incident list.
        # Each card is its own item on the canvas (not one tall frame holding
        # them all), so Tk hides the cards scrolled out of view, and only
        # the visible ones are redrawn when the window is restored or resized.
        for n in wards.by_colour(self.info):
            self.cards[n] = WardCard(self.canvas, self, n, self.info[n])
        self._layout_cards()

        # Story: which book, which difficulty, and a run limit.
        self.story_panel = tk.Frame(self.body, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER)
        box = tk.Frame(self.story_panel, bg=ui.CARD)
        box.pack(fill="x", padx=24, pady=22)
        tk.Label(box, text="Main story", bg=ui.CARD, fg=ui.TEXT, font=ui.font(15, "bold")).pack(anchor="w")
        tk.Label(box, bg=ui.CARD, fg=ui.MUTED, font=ui.font(10), justify="left", wraplength=840,
                 text="The bot opens Story from any screen with the bottom menu, picks the book and difficulty "
                      "below, and plays the first stage that is not cleared, then the next episode and chapter "
                      "until it catches up with the story.").pack(anchor="w", pady=(6, 18))

        tk.Label(box, text="BOOK", bg=ui.CARD, fg=ui.FAINT, font=ui.font(8, "bold")).pack(anchor="w")
        books = tk.Frame(box, bg=ui.CARD)
        books.pack(anchor="w", pady=(6, 18))
        self.book_cards = {}
        for i, key in enumerate(BOOKS):
            card = BookCard(books, key, self.book)
            card.grid(row=0, column=i, padx=(0, 10))
            self.book_cards[key] = card

        row = tk.Frame(box, bg=ui.CARD)
        row.pack(anchor="w", fill="x")
        left = tk.Frame(row, bg=ui.CARD)
        left.pack(side="left", anchor="n")
        tk.Label(left, text="DIFFICULTY", bg=ui.CARD, fg=ui.FAINT, font=ui.font(8, "bold")).pack(anchor="w")
        ui.Segmented(left, [("normal", "Normal"), ("hard", "Hard"), ("hell", "Hell")], self.story_diff).pack(anchor="w", pady=(6, 4))
        tk.Label(left, text="A locked difficulty is skipped: the bot\nplays the one that is selected instead.",
                 bg=ui.CARD, fg=ui.MUTED, font=ui.font(9), justify="left").pack(anchor="w")
        right = tk.Frame(row, bg=ui.CARD)
        right.pack(side="left", anchor="n", padx=(48, 0))
        tk.Label(right, text="STOP AFTER", bg=ui.CARD, fg=ui.FAINT, font=ui.font(8, "bold")).pack(anchor="w")
        steps = tk.Frame(right, bg=ui.CARD)
        steps.pack(anchor="w", pady=(6, 4))
        ui.Stepper(steps, self.story_runs, lo=0).pack(side="left")
        tk.Label(steps, text="quests", bg=ui.CARD, fg=ui.TEXT, font=ui.font(10)).pack(side="left", padx=(8, 0))
        tk.Label(right, text="0 = until the story is caught up", bg=ui.CARD, fg=ui.MUTED,
                 font=ui.font(9)).pack(anchor="w")
        for v in (self.story_runs, self.book, self.story_diff):
            v.trace_add("write", lambda *a: self.update_summary())

        # Strike: the ward with the highest ATK bonus, with the x5 Soul Bonus, and a run limit.
        self.strike_panel, tiles = self._play_panel(
            "Strike", "The ward with the highest ATK bonus, again and again.",
            ["Territory › Strike", "Best ATK bonus", "Soul Bonus x5", "Weak opponent"])
        self._runs_tile(tiles, self.strike_runs)
        self._souls_tile(tiles, self.buy_souls, self.max_refills)
        for v in (self.strike_runs, self.buy_souls, self.max_refills):
            v.trace_add("write", lambda *a: self.update_summary())

        # Raid: a raid target at random on the chosen difficulty, a run limit, and buying souls.
        self.raid_panel, tiles = self._play_panel(
            "Raid", "Raid targets picked at random, again and again.",
            ["Territory › Raid", "Random target", "Your difficulty", "Auto battle"])
        tile = self._tile(tiles, "DIFFICULTY")
        ui.Segmented(tile, [("C", "C"), ("B", "B"), ("A", "A")], self.raid_diff, small=True).pack(anchor="w")
        cost = self._hint(tile, "")
        self.raid_diff.trace_add("write", lambda *a: cost.configure(text=self._raid_cost()))
        cost.configure(text=self._raid_cost())
        self._runs_tile(tiles, self.raid_runs)
        self._souls_tile(tiles, self.raid_buy_souls, self.raid_max_refills)
        for v in (self.raid_runs, self.raid_diff, self.raid_buy_souls, self.raid_max_refills):
            v.trace_add("write", lambda *a: self.update_summary())

    # ---------- Strike and Raid panels ----------
    def _play_panel(self, title, tagline, flow):
        """A mode's card: its title and one line, its steps as chips, and a
        row for setting tiles. Returns (panel, row)."""
        panel = tk.Frame(self.body, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER)
        box = tk.Frame(panel, bg=ui.CARD)
        box.pack(fill="x", padx=24, pady=(20, 22))
        tk.Label(box, text=title, bg=ui.CARD, fg=ui.TEXT, font=ui.font(15, "bold")).pack(anchor="w")
        tk.Label(box, text=tagline, bg=ui.CARD, fg=ui.MUTED, font=ui.font(10)).pack(anchor="w", pady=(2, 14))
        chips = tk.Frame(box, bg=ui.CARD)
        chips.pack(anchor="w", pady=(0, 18))
        for i, step in enumerate(flow):
            if i:
                tk.Label(chips, text="›", bg=ui.CARD, fg=ui.FAINT, font=ui.font(11, "bold")).pack(side="left",
                                                                                                  padx=6)
            tk.Label(chips, text=step, bg=ui.INPUT, fg=ui.TEXT if i == 0 else ui.MUTED, font=ui.font(9, "bold"),
                     padx=10, pady=4).pack(side="left")
        row = tk.Frame(box, bg=ui.CARD)
        row.pack(fill="x")
        return panel, row

    def _tile(self, row, label):
        """One setting in a mode's card: a small label over its control."""
        outer = tk.Frame(row, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER)
        outer.pack(side="left", fill="y", padx=(0, 12))
        tile = tk.Frame(outer, bg=ui.PANEL)
        tile.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(tile, text=label, bg=ui.PANEL, fg=ui.FAINT, font=ui.font(8, "bold")).pack(anchor="w",
                                                                                          pady=(0, 8))
        return tile

    @staticmethod
    def _hint(tile, text):
        hint = tk.Label(tile, text=text, bg=ui.PANEL, fg=ui.MUTED, font=ui.font(9))
        hint.pack(anchor="w", pady=(8, 0))
        return hint

    def _runs_tile(self, row, variable):
        tile = self._tile(row, "STOP AFTER")
        line = tk.Frame(tile, bg=ui.PANEL)
        line.pack(anchor="w")
        ui.Stepper(line, variable, lo=0).pack(side="left")
        tk.Label(line, text="quests", bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10)).pack(side="left", padx=(8, 0))
        self._hint(tile, "0 = until out of souls")

    def _souls_tile(self, row, buy, refills):
        """Buying souls: the switch, and the limit, dimmed while buying is off."""
        tile = self._tile(row, "OUT OF SOULS")
        switch = ui.Toggle(tile, "Buy 5 for 1 Kaku Gem", buy, bg=ui.PANEL)
        switch.pack(anchor="w")
        ui.Tooltip(switch, "Only at exactly 1 Kaku Gem: any other price stops the bot.")
        line = tk.Frame(tile, bg=ui.PANEL)
        line.pack(anchor="w", pady=(8, 0))
        words = [tk.Label(line, text="at most", bg=ui.PANEL, font=ui.font(10))]
        words[0].pack(side="left", padx=(0, 8))
        ui.Stepper(line, refills, lo=0, width=3).pack(side="left")
        words.append(tk.Label(line, text="times  (0 = no limit)", bg=ui.PANEL, font=ui.font(10)))
        words[1].pack(side="left", padx=(8, 0))

        def dim(*_):
            for w in words:
                w.configure(fg=ui.TEXT if buy.get() else ui.FAINT)
        buy.trace_add("write", dim)
        dim()

    def _raid_cost(self):
        souls = {"C": 1, "B": 2, "A": 3}.get(self.raid_diff.get(), 1)
        return f"{souls} soul{'' if souls == 1 else 's'} a run"

    def _build_footer(self):
        foot = tk.Frame(self, bg=ui.BG)
        foot.pack(side="bottom", fill="x", padx=24, pady=(0, 12))
        # Two chips that say how the bot plays and what happens when it stops;
        # each opens its window.
        self.human_btn = ui.Button(foot, "", self._open_human, kind="ghost", size=10, padx=14, pady=8)
        self.human_btn.pack(side="left", padx=(0, 10))
        ui.Tooltip(self.human_btn, "Human-like behaviour: longer waits now and then, breaks, tap spread "
                                   "and a time limit")
        self.shutdown_btn = ui.Button(foot, "", self._open_shutdown, kind="ghost", size=10, padx=14, pady=8)
        self.shutdown_btn.pack(side="left")
        ui.Tooltip(self.shutdown_btn, "Shut the PC down when the bot stops by itself (finished, stuck or "
                                      "an error), not when you press Stop")
        self._refresh_chips()
        # Changed while the bot runs, either one applies when it stops.
        for v in (self.shutdown, self.delay):
            v.trace_add("write", lambda *a: (self._shutdown_changed(), self._refresh_chips()))
        self.start_btn = ui.Button(foot, "\u25b6  START", self._start, kind="primary", size=11, padx=28, pady=9)
        self.start_btn.pack(side="right")
        self.stop_btn = ui.Button(foot, "\u25a0  STOP", self._stop, kind="ghost", size=11, padx=20, pady=8)
        self.stop_btn.pack(side="right", padx=(0, 10))
        self.stop_btn.set_enabled(False)
        self.pause_btn = ui.Button(foot, self.PAUSE_TEXT, self._pause, kind="ghost", size=11, padx=20, pady=8)
        self.pause_btn.pack(side="right", padx=(0, 10))
        ui.Tooltip(self.pause_btn, "Pause or resume: F8")
        ui.Tooltip(self.stop_btn, lambda: "" if self.shutdown_pending and not self.running else "Stop: F10")
        self.pause_btn.set_enabled(False)
        self.paused = False

    def _build_log(self):
        box = tk.Frame(self, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER)
        box.pack(side="bottom", fill="x", padx=24, pady=(0, 20))
        head = tk.Frame(box, bg=ui.PANEL, cursor="hand2")
        head.pack(fill="x", padx=12, pady=(8, 6))
        # Click the header to fold the log to one line (its latest entry) and back.
        self.log_folded = tk.BooleanVar(value=False)
        self.log_chevron = tk.Label(head, bg=ui.PANEL, fg=ui.MUTED, font=ui.font(11), width=2, anchor="w",
                                    cursor="hand2")
        self.log_chevron.pack(side="left")
        title = tk.Label(head, text="ACTIVITY", bg=ui.PANEL, fg=ui.FAINT, font=ui.font(8, "bold"), cursor="hand2")
        title.pack(side="left")
        self.history = []  # every line from the bot; taps are shown only with "Show taps"
        self.show_taps = tk.BooleanVar(value=False)
        ui.Toggle(head, "Show taps", self.show_taps, bg=ui.PANEL).pack(side="right")
        self.log_last = tk.Label(head, bg=ui.PANEL, fg=ui.MUTED, font=(ui.MONO, 9), anchor="w", cursor="hand2")
        for w in (head, self.log_chevron, title, self.log_last):
            w.bind("<Button-1>", lambda e: self.log_folded.set(not self.log_folded.get()))
            w.bind("<Enter>", lambda e: title.configure(fg=ui.MUTED))
            w.bind("<Leave>", lambda e: title.configure(fg=ui.FAINT))
        self.log_folded.trace_add("write", lambda *a: self._fold_log())
        self.show_taps.trace_add("write", lambda *a: self._redraw_log())
        self.log = tk.Text(box, height=9, font=(ui.MONO, 9), bg="#0b0b0f", fg=ui.TEXT, relief="flat",
                           padx=12, pady=8, wrap="word", insertbackground=ui.TEXT, highlightthickness=0,
                           state="disabled", cursor="arrow")
        self.log.pack(fill="both", expand=True)
        self._fold_log()
        for tag, colour in (("time", ui.FAINT), ("err", ui.ACCENT), ("ok", ui.GREEN), ("ward", ui.BLUE),
                            ("cmd", ui.AMBER), ("act", ui.MUTED), ("msg", ui.TEXT)):
            self.log.tag_configure(tag, foreground=colour)
        self.log.configure(state="normal")
        self.log.insert("end", "The bot's log shows up here when it runs.\n", "time")
        self.log.configure(state="disabled")

    def _fold_log(self):
        folded = self.log_folded.get()
        self.log_chevron.configure(text="\u25b8" if folded else "\u25be")
        if folded:
            self.log.pack_forget()
            self.log_last.pack(side="left", fill="x", expand=True, padx=(10, 10))
        else:
            self.log_last.pack_forget()
            self.log.pack(fill="both", expand=True)

    # A size change bigger than this is a maximize / restore, not a drag:
    # follow it at once instead of waiting for the drag to pause.
    BIG_RESIZE = 60

    def _list_resized(self, e):
        """Stretch the ward cards to the list's width. During a window drag
        it waits until the drag pauses; it is skipped when only the height
        changed."""
        if e.width == self._cards_width or e.width <= 1:
            return
        jump = abs(e.width - self._cards_width) > self.BIG_RESIZE or not self.winfo_viewable()
        self._cards_width = e.width
        if self._cards_job:
            self.after_cancel(self._cards_job)
            self._cards_job = None
        if jump:
            self._fit_cards()
        else:
            self._cards_job = self.after(120, self._fit_cards)

    def _layout_cards(self):
        """Put the cards on the canvas, one under the other, in self.cards' order."""
        for item in self._card_items:
            self.canvas.delete(item)
        self._card_items = []
        self.update_idletasks()  # card heights
        y = 0
        for card in self.cards.values():
            item = self.canvas.create_window((0, y), window=card, anchor="nw")
            if self._cards_width:
                self.canvas.itemconfigure(item, width=self._cards_width)
            self._card_items.append(item)
            y += card.winfo_reqheight() + 8
        self.canvas.configure(scrollregion=(0, 0, 1, y))

    # ---------- updating a ward ----------
    def reload_wards(self, ward):
        """After the bot updated `ward`: its card shows what it is now (a new
        ward gets a card, a ward gone from the game loses its card) and it is
        no longer marked CHANGED."""
        self.info = wards.load_info()
        for n in [n for n in self.cards if n not in self.info]:
            self.cards.pop(n).destroy()
            if n in self.order:
                self.order.remove(n)
        for n, info in self.info.items():
            if n in self.cards:
                self.cards[n].set_info(info)
            else:
                self.cards[n] = WardCard(self.canvas, self, n, info)
        self.cards = {n: self.cards[n] for n in wards.by_colour(self.cards)}
        if ward in self.cards:
            self.cards[ward].set_changed(False)
        if not any(card.changed for card in self.cards.values()):
            self.changed_bar.pack_forget()
        self._layout_cards()
        self._refresh_order()

    def program(self):
        """This program: the .exe itself, or python app.py."""
        launcher = [] if FROZEN else [os.path.join(paths.ROOT, "app.py")]
        return [sys.executable] + launcher

    def _fit_cards(self):
        self._cards_job = None
        for item in self._card_items:
            self.canvas.itemconfigure(item, width=self._cards_width)

    def _wheel(self, e):
        if self.mode.get() == "wards" and ui.inside(self.list_area, self.winfo_containing(e.x_root, e.y_root)):
            self.canvas.yview_scroll(-e.delta // 120, "units")

    # ---------- queue ----------
    def toggle(self, n):
        if n in self.order:
            self.order.remove(n)
        else:
            self.order.append(n)
        self._refresh_order()

    def _refresh_order(self):
        for n, card in self.cards.items():
            card.set_order(self.order.index(n) + 1 if n in self.order else None)
        self.update_summary()

    def _set_all_runs(self):
        """Give every ward the runs in the ALL RUNS box."""
        try:
            runs = max(1, int(self.all_runs.get()))
        except ValueError:
            runs = 10
        self.all_runs.set(str(runs))
        self._loading = True  # one panel refresh at the end, not one per card
        for card in self.cards.values():
            card.runs.set(str(runs))
        self._loading = False
        self.update_summary()

    def _set_all_diff(self):
        """Give every ward the difficulty just clicked. The button lights
        briefly, then clears: cards can still be changed one by one."""
        diff = self.all_diff.get()
        if not diff:
            return
        self._loading = True
        for card in self.cards.values():
            card.diff.set(diff)
        self._loading = False
        self.update_summary()
        if getattr(self, "_diff_job", None):
            self.after_cancel(self._diff_job)
        self._diff_job = self.after(300, lambda: self.all_diff.set(""))

    def _clear(self):
        self.order.clear()
        self._refresh_order()

    def _story_runs(self):
        try:
            return max(0, int(self.story_runs.get()))
        except ValueError:
            return 0

    def _strike_runs(self):
        try:
            return max(0, int(self.strike_runs.get()))
        except ValueError:
            return 0

    def _raid_runs(self):
        try:
            return max(0, int(self.raid_runs.get()))
        except ValueError:
            return 0

    def _max_refills(self, var=None):
        try:
            return max(0, int((var or self.max_refills).get()))
        except ValueError:
            return 5

    def update_summary(self):
        if not hasattr(self, "summary") or self._loading:
            return
        if self.mode.get() in ("story", "strike", "raid"):
            text = ""  # the line under the title says it
        else:
            text = ""  # wards: the queue panel beside the list shows it all
            self._refresh_queue_panel()
        self.summary.configure(text=text)
        self._refresh_subtitle()

    def _refresh_subtitle(self):
        """The line under the title and the progress line under the header:
        what the bot is doing, how the last run ended, or (idle) the version."""
        if not hasattr(self, "pill"):
            return
        sep = "  \u00b7  "
        done = getattr(self, "done", 0)
        if self.running:
            parts = [self.now_lbl.cget("text")]
            if self.total:
                parts.append(f"{done}/{self.total}")
            elif done:
                parts.append(f"{done} quest{'' if done == 1 else 's'}")
            self.pill.show("Paused" if self.paused else "Running", sep.join(p for p in parts if p))
            self.bar.set(done / self.total if self.total else 0, ui.AMBER if self.paused else ui.ACCENT)
        elif self.finish_text:
            word, _, detail = self.finish_text.partition(": ")
            self.pill.show(word, detail)
            finished = self.pill.state == "finished"
            self.bar.set(1 if finished else 0, ui.BLUE if finished else ui.ACCENT)
        else:
            self.pill.show("", f"v{__version__}")
            self.bar.set(0)

    # ---------- the queue panel (right of the ward list) ----------
    QUEUE_WIDTH = 232

    def _build_queue_panel(self, master):
        panel = tk.Frame(master, bg=ui.PANEL, highlightthickness=1, highlightbackground=ui.BORDER,
                         width=self.QUEUE_WIDTH)
        panel.pack(side="right", fill="y", padx=(12, 0))
        panel.pack_propagate(False)
        self.queue_head = tk.Label(panel, text="QUEUE", bg=ui.PANEL, fg=ui.FAINT, font=ui.font(8, "bold"),
                                   anchor="w")
        self.queue_head.pack(fill="x", padx=12, pady=(10, 4))
        foot = tk.Frame(panel, bg=ui.PANEL)
        foot.pack(side="bottom", fill="x", padx=12, pady=(4, 10))
        tk.Frame(panel, bg=ui.BORDER, height=1).pack(side="bottom", fill="x", padx=12)
        self._build_repeat_card(panel)
        self.queue_left = tk.Label(foot, bg=ui.PANEL, fg=ui.TEXT, font=ui.font(10, "bold"))
        self.queue_left.pack(side="left")
        self.queue_right = tk.Label(foot, bg=ui.PANEL, fg=ui.MUTED, font=ui.font(9))
        self.queue_right.pack(side="right")
        self.queue_rows = tk.Frame(panel, bg=ui.PANEL)
        self.queue_rows.pack(fill="both", expand=True)
        self._rows_height = 0
        self.queue_rows.bind("<Configure>", self._queue_resized)

    def _build_repeat_card(self, panel):
        """The Auto-repeat card at the foot of the queue: its switch, and a
        line saying what it does now."""
        card = tk.Frame(panel, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.BORDER)
        card.pack(side="bottom", fill="x", padx=12, pady=(6, 10))
        head = tk.Frame(card, bg=ui.CARD)
        head.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(head, text="⟳  AUTO-REPEAT", bg=ui.CARD, fg=ui.TEXT, font=ui.font(8, "bold")).pack(side="left")
        switch = ui.Toggle(head, "", self.auto_repeat, bg=ui.CARD)
        switch.pack(side="right")
        self.repeat_note = tk.Label(card, bg=ui.CARD, fg=ui.MUTED, font=ui.font(9), anchor="w", justify="left",
                                    wraplength=self.QUEUE_WIDTH - 50)
        self.repeat_note.pack(fill="x", padx=10, pady=(0, 8))
        ui.Tooltip(card, "Uses the game's AutoRepeat button: while 10 or more runs of a ward are left, the "
                         "game plays them 10 at a time; the rest are played one by one.")
        self.auto_repeat.trace_add("write", lambda *a: self._repeat_changed())
        self._repeat_changed()

    def _repeat_changed(self):
        on = self.auto_repeat.get()
        self.repeat_note.configure(text="The game plays 10 runs at a time." if on else "One run at a time.",
                                   fg=ui.BLUE if on else ui.MUTED)
        self._queue_key = None
        self._refresh_queue_panel()

    def _repeat_on(self):
        var = getattr(self, "auto_repeat", None)
        return bool(var.get()) if var is not None else False

    @staticmethod
    def repeat_plan(runs):
        """How Auto-repeat plays `runs`: "4 × 10", "2 × 10 + 5", or "" under 10."""
        blocks, rest = divmod(max(0, runs), wards.AUTOREPEAT_RUNS)
        if not blocks:
            return ""
        return f"{blocks} × {wards.AUTOREPEAT_RUNS}" + (f" + {rest}" if rest else "")

    def _queue_resized(self, e):
        """Rebuild for the new height once resizing pauses, not on every
        pixel of a window drag."""
        if e.height == self._rows_height or e.height <= 1:
            return
        jump = abs(e.height - self._rows_height) > self.BIG_RESIZE
        self._rows_height = e.height
        if getattr(self, "_resize_job", None):
            self.after_cancel(self._resize_job)
            self._resize_job = None
        if jump:
            self._refresh_queue_panel()  # maximize / restore: at once
        else:
            self._resize_job = self.after(120, self._refresh_queue_panel)

    def _queue_items(self):
        """[(ward, runs, diff, done)] for the queue on screen, the index of
        the ward being played (or next up) or None, and whether it runs."""
        running = bool(self.run_queue and self.proc and self.proc.poll() is None)
        if running:
            items = [(q["ward"], q["runs"], q["diff"], min(q["done"], q["runs"]), q.get("skipped", False))
                     for q in self.run_queue]
            return items, self.run_pos, True
        saved = self._saved_done()
        items = [(n, self.cards[n].runs_value(), self.cards[n].diff.get(), saved.get(n, 0), False)
                 for n in self.order]
        now = next((i for i, it in enumerate(items) if it[3] < it[1]), None) if saved else None
        return items, now, False

    def _short_name(self, ward):
        name = self.info.get(ward, {}).get("name", "")
        name = name[:-5] if name.endswith(" Ward") else name
        text = f"#{ward} {name}".strip()
        return text if len(text) <= 21 else text[:20].rstrip() + "\u2026"

    def _refresh_queue_panel(self):
        if not hasattr(self, "queue_rows"):
            return
        self._resize_job = None
        items, now, running = self._queue_items()
        total = sum(it[1] for it in items)
        done = sum(it[3] for it in items)

        state = ("PAUSED" if self.paused else "RUNNING") if running else ("SAVED PROGRESS" if done else "")
        self.queue_head.configure(text="QUEUE" + (f"  \u00b7  {state}" if state else ""),
                                  fg=ui.AMBER if running and self.paused else ui.FAINT)
        if running or done:
            self.queue_left.configure(text=f"{done} / {total} runs")
            self.queue_right.configure(text=f"{total - done} left" if running else "Start continues")
        elif items:
            self.queue_left.configure(text=f"{total} quests")
            blocks = sum(it[1] // wards.AUTOREPEAT_RUNS for it in items) if self._repeat_on() else 0
            self.queue_right.configure(text=f"{blocks} block{'' if blocks == 1 else 's'} of 10" if blocks
                                       else f"{len(items)} ward{'' if len(items) == 1 else 's'}")
        else:
            self.queue_left.configure(text="")
            self.queue_right.configure(text="")

        # As many lines as fit, worked out from the row heights (measured
        # once), so the rows are built only once.
        lines = len(items)
        if self._rows_height > 1:
            while lines > 1 and self._lines_height(self._queue_layout(items, now, lines), now) > self._rows_height:
                lines -= 1
        key = (tuple(items), now, lines, tuple(self._short_name(it[0]) for it in items), self._repeat_on())
        if key == getattr(self, "_queue_key", None):
            return  # nothing on the panel would change (e.g. a resize)
        self._queue_key = key
        for w in self.queue_rows.winfo_children():
            w.destroy()
        if not items:
            tk.Label(self.queue_rows, text="Click wards on the left\nto queue them.", bg=ui.PANEL, fg=ui.MUTED,
                     font=ui.font(9), justify="left").pack(anchor="w", padx=12, pady=6)
            return
        self._queue_lines(items, now, lines)

    def _row_heights(self):
        """Pixel heights of a plain row, the highlighted row and a note line,
        measured once by building one of each."""
        if getattr(self, "_heights", None) is None:
            heights = []
            for build in (lambda: self._queue_row(1, 0, 10, "A", 0, False),
                          lambda: self._queue_row(1, 0, 10, "A", 3, True),
                          lambda: self._queue_note("x", ui.MUTED)):
                for w in self.queue_rows.winfo_children():
                    w.destroy()
                build()
                self.queue_rows.update_idletasks()
                heights.append(sum(w.winfo_reqheight() + (12 if isinstance(w, tk.Label) else 0)
                                   for w in self.queue_rows.winfo_children()))
            for w in self.queue_rows.winfo_children():
                w.destroy()
            self._queue_key = None
            self._heights = heights
        return self._heights

    def _lines_height(self, layout, now):
        row, now_row, note = self._row_heights()
        first, shown, hidden_after = layout
        return (note * (bool(first) + bool(hidden_after))
                + sum(now_row if i == now else row for i in range(first, first + len(shown))))

    @staticmethod
    def _queue_layout(items, now, lines):
        """Which rows go in `lines` lines: (first shown, rows, rows left out after)."""
        first = 0
        if len(items) > lines and now:
            # Keep the last finished ward in view too, when there is room.
            first = now - 1 if lines >= 5 and now > 1 else now
        room = lines - (1 if first else 0)
        shown = items[first:] if len(items) - first <= room else items[first:first + room - 1]
        return first, shown, len(items) - first - len(shown)

    def _queue_lines(self, items, now, lines):
        """Up to `lines` rows: the ward before the one being played onwards,
        with "N wards done" / "N more wards" lines for what is left out."""
        first, shown, hidden_after = self._queue_layout(items, now, lines)
        if first:
            self._queue_note(f"\u2713  {first} ward{'' if first == 1 else 's'} done", ui.GREEN)
        for i, (ward, runs, diff, d, skipped) in enumerate(shown, start=first):
            self._queue_row(i + 1, ward, runs, diff, d, i == now, skipped)
        if hidden_after:
            self._queue_note(f"\u2026  {hidden_after} more ward{'' if hidden_after == 1 else 's'}", ui.MUTED)

    def _queue_note(self, text, colour):
        tk.Label(self.queue_rows, text=text, bg=ui.PANEL, fg=colour, font=ui.font(9),
                 anchor="w").pack(fill="x", padx=12, pady=(6, 6))

    def _queue_row(self, pos, ward, runs, diff, done, is_now, skipped=False):
        changed = skipped == "changed" and done < runs  # left out: the game changed it
        skipped = skipped and done < runs  # left out: no active incident, or changed
        finished = done >= runs or skipped
        bg = ui.CARD_ON if is_now else ui.PANEL
        row = tk.Frame(self.queue_rows, bg=bg)
        row.pack(fill="x")
        inner = tk.Frame(row, bg=bg)
        inner.pack(fill="x", padx=12, pady=6)
        inner.grid_columnconfigure(1, weight=1)
        mark, colour = ("\u2013", ui.AMBER) if skipped else ("\u2713", ui.GREEN) if finished else (str(pos), ui.ACCENT)
        tk.Label(inner, text=mark, bg=bg, width=2, anchor="w",
                 fg=colour, font=ui.font(10, "bold")).grid(row=0, column=0, sticky="nw")
        tk.Label(inner, text=self._short_name(ward), bg=bg, fg=ui.FAINT if finished else ui.TEXT,
                 font=ui.font(10, "bold"), anchor="w").grid(row=0, column=1, sticky="w")
        sub = f"{diff}  \u00b7  {done} / {runs}" if done or is_now else f"{diff}  \u00b7  {runs} run{'' if runs == 1 else 's'}"
        tk.Label(inner, text=sub, bg=bg, fg=ui.FAINT if finished else ui.MUTED, font=ui.font(9),
                 anchor="w").grid(row=1, column=1, sticky="w")
        right = "changed" if changed else "skipped" if skipped else "done" if finished else (f"{runs - done} left" if is_now or done else "")
        tk.Label(inner, text=right, bg=bg, fg=ui.FAINT if finished else ui.MUTED,
                 font=ui.font(9)).grid(row=0, column=2, sticky="ne")
        plan = self.repeat_plan(runs - done) if self._repeat_on() and not finished else ""
        if plan:
            tk.Label(inner, text=plan, bg=bg, fg=ui.BLUE, font=ui.font(8, "bold")).grid(
                row=1, column=2, sticky="e")
        if is_now and not finished:
            bar = ui.ProgressBar(inner, bg, height=4)
            bar.grid(row=2, column=1, columnspan=2, sticky="ew", pady=(4, 0))
            bar.set(done / runs if runs else 0)
        if not is_now:
            tk.Frame(self.queue_rows, bg=ui.BORDER, height=1).pack(fill="x", padx=12)

    def _ward_progress(self, ward, done):
        """The bot reports it is on `ward` with `done` runs of it finished in
        this session. Saved at once, so a stop, crash or power cut keeps it."""
        for i, q in enumerate(self.run_queue):
            if q["ward"] == ward and i >= self.run_pos:
                self.run_pos = i
                q["done"] = max(q["done"], q["base"] + done)
                self._save_progress()
                self.update_summary()
                return

    # ---------- progress, to continue after a stop ----------
    def _load_progress(self):
        try:
            with open(paths.PROGRESS, encoding="utf-8") as f:
                p = json.load(f)
            return [int(n) for n in p["order"]], {int(k): int(v) for k, v in p["done"].items()}
        except Exception:
            return None

    def _save_progress(self):
        data = {"order": [q["ward"] for q in self.run_queue],
                "done": {str(q["ward"]): q["done"] for q in self.run_queue}}
        try:
            paths.ensure_folder(paths.PROGRESS)
            with open(paths.PROGRESS, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError:
            pass

    def _clear_progress(self):
        try:
            os.remove(paths.PROGRESS)
        except OSError:
            pass

    def _saved_done(self):
        """{ward: runs done} saved for the queue as it is set up now (same
        wards, same order), or {} when there is nothing to continue."""
        saved = self._load_progress()
        if not saved or saved[0] != self.order:
            return {}
        done = {n: min(saved[1].get(n, 0), self.cards[n].runs_value()) for n in self.order}
        if not any(done.values()) or all(done[n] >= self.cards[n].runs_value() for n in self.order):
            return {}
        return done

    def _ask_continue(self):
        """{ward: runs done} to continue from, {} to start over, None to cancel."""
        done = self._saved_done()
        if not done:
            return {}
        total = sum(self.cards[n].runs_value() for n in self.order)
        where = next(n for n in self.order if done[n] < self.cards[n].runs_value())
        answer = messagebox.askyesnocancel(
            TITLE, f"Last time this queue got to {sum(done.values())} of {total} runs "
                   f"(ward #{where}: {done[where]} of {self.cards[where].runs_value()} done).\n\n"
                   "Yes: continue from there\nNo: start the queue over\nCancel: do not start")
        if answer is None:
            return None
        return done if answer else {}

    def _mode_changed(self):
        panels = {"wards": self.wards_panel, "story": self.story_panel, "strike": self.strike_panel,
                  "raid": self.raid_panel}
        for mode, panel in panels.items():
            if mode != self.mode.get():
                panel.pack_forget()
        if self.mode.get() == "wards":
            self.wards_panel.pack(fill="both", expand=True)
        else:
            panels[self.mode.get()].pack(fill="x", anchor="n")
        self.update_summary()

    # ---------- settings ----------
    def _restore(self):
        try:
            with open(paths.SETTINGS, encoding="utf-8") as f:
                s = json.load(f)
        except Exception:
            s = {}
        self.mode.set(s.get("mode") if s.get("mode") in ("wards", "story", "strike", "raid") else "wards")
        self.story_runs.set(str(s.get("story_runs", 0)))
        self.strike_runs.set(str(s.get("strike_runs", 0)))
        self.buy_souls.set(bool(s.get("strike_buy_souls", False)))
        self.max_refills.set(str(s.get("strike_max_refills", 5)))
        self.raid_runs.set(str(s.get("raid_runs", 0)))
        self.raid_diff.set(s.get("raid_difficulty") if s.get("raid_difficulty") in ("C", "B", "A") else "C")
        self.raid_buy_souls.set(bool(s.get("raid_buy_souls", False)))
        self.raid_max_refills.set(str(s.get("raid_max_refills", 5)))
        self.book.set(s.get("story_book", "tg") if s.get("story_book") in BOOKS else "tg")
        diff = s.get("story_difficulty")
        self.story_diff.set(diff if diff in ("normal", "hard", "hell") else "normal")
        self.shutdown.set(s.get("shutdown", False))
        self.auto_repeat.set(bool(s.get("auto_repeat", False)))
        self.human = pacing.normalise(s.get("human", {}))
        self._refresh_chips()
        self.delay.set(str(s.get("delay", 60)))
        self.seen_version = s.get("seen_version")
        self.log_folded.set(bool(s.get("activity_folded", False)))
        for n, r in s.get("wards", {}).items():
            card = self.cards.get(int(n))
            if card:
                card.runs.set(str(r.get("runs", 10)))
                card.diff.set(r.get("diff", "A"))
        self.order = [n for n in s.get("order", []) if n in self.cards]
        self._refresh_order()
        self._mode_changed()

    def _store(self):
        data = {
            "mode": self.mode.get(), "story_runs": self._story_runs(),
            "story_book": self.book.get(), "story_difficulty": self.story_diff.get(),
            "strike_runs": self._strike_runs(),
            "strike_buy_souls": self.buy_souls.get(), "strike_max_refills": self._max_refills(),
            "raid_runs": self._raid_runs(), "raid_difficulty": self.raid_diff.get(), "raid_buy_souls": self.raid_buy_souls.get(),
            "raid_max_refills": self._max_refills(self.raid_max_refills),
            "shutdown": self.shutdown.get(), "delay": self._delay(), "human": self.human,
            "auto_repeat": self.auto_repeat.get(),
            "order": self.order, "seen_version": self.seen_version,
            "activity_folded": self.log_folded.get(),
            "wards": {str(n): {"runs": c.runs_value(), "diff": c.diff.get()} for n, c in self.cards.items()},
        }
        try:
            paths.ensure_folder(paths.SETTINGS)
            with open(paths.SETTINGS, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError:
            pass  # e.g. the exe sits in a folder you cannot write to: it still runs

    def _human_text(self):
        return "≈  Human-like: " + ("On" if self.human["on"] else "Off")

    def _shutdown_text(self):
        return f"⏻  Shutdown in {self._delay()} s" if self.shutdown.get() else "⏻  Shutdown: Off"

    def _refresh_chips(self):
        """The footer chips' text and colour: blue for Human-like on, amber
        for a shutdown to come (it turns the PC off), plain when off."""
        for btn, text, on, colour in (
                (getattr(self, "human_btn", None), self._human_text(), self.human["on"], ui.BLUE),
                (getattr(self, "shutdown_btn", None), self._shutdown_text(), self.shutdown.get(), ui.AMBER)):
            if btn is None:
                continue
            btn.fg = colour if on else ui.MUTED
            btn.configure(text=text, highlightbackground=colour if on else ui.BORDER)
            if btn.enabled:
                btn.configure(fg=btn.fg)

    def _open_shutdown(self):
        ShutdownWindow(self, self.shutdown, self.delay)

    def _open_human(self):
        def saved(values):
            self.human = values
            self._refresh_chips()
            self._store()
        HumanWindow(self, self.human, saved)

    def _delay(self):
        try:
            return max(10, int(self.delay.get()))
        except ValueError:
            return 60

    # ---------- running the bot ----------
    def _command(self, done=None):
        """The bot's command line. done: {ward: runs already done} to continue
        a ward queue; those runs are left out."""
        # The same program runs the bot when given --bot: the .exe itself, or app.py.
        cmd = self.program() + ["--bot", "--control"]
        self.run_queue, self.run_pos, self.count_base = [], 0, 0
        if self.mode.get() == "story":
            cmd += ["--book", self.book.get(), "--story-difficulty", self.story_diff.get()]
            self.total = self._story_runs()
            if self.total:
                cmd += ["--runs", str(self.total)]
        elif self.mode.get() == "strike":
            cmd += ["--mode", "strike"]
            if self.buy_souls.get():
                cmd += ["--buy-souls", "--max-refills", str(self._max_refills())]
            self.total = self._strike_runs()
            if self.total:
                cmd += ["--runs", str(self.total)]
        elif self.mode.get() == "raid":
            cmd += ["--mode", "raid", "--raid-difficulty", self.raid_diff.get()]
            if self.raid_buy_souls.get():
                cmd += ["--buy-souls", "--max-refills", str(self._max_refills(self.raid_max_refills))]
            self.total = self._raid_runs()
            if self.total:
                cmd += ["--runs", str(self.total)]
        else:
            if not self.order:
                raise ValueError("Click at least one ward to queue it.")
            done = done or {}
            self.run_queue = [{"ward": n, "runs": self.cards[n].runs_value(), "diff": self.cards[n].diff.get(),
                               "base": done.get(n, 0), "done": done.get(n, 0)} for n in self.order]
            todo = [q for q in self.run_queue if q["done"] < q["runs"]]
            cmd += ["--wards"] + [f"{q['ward']}:{q['runs'] - q['done']}:{q['diff']}" for q in todo]
            if self.auto_repeat.get():
                cmd += ["--auto-repeat"]
            self.run_pos = self.run_queue.index(todo[0])
            self.total = sum(q["runs"] for q in self.run_queue)
            self.count_base = sum(q["done"] for q in self.run_queue)
        cmd += pacing.bot_args(self.human)
        if self.shutdown.get():
            cmd += ["--shutdown", "--shutdown-delay", str(self._delay())]
        return cmd

    def _start(self):
        try:
            done = self._ask_continue() if self.mode.get() == "wards" else {}
            if done is None:
                return  # cancelled
            cmd = self._command(done)
        except ValueError as e:
            messagebox.showwarning(TITLE, str(e))
            return
        self._launch(cmd)

    def scan_wards(self):
        """Start the bot in scan mode: it opens every ward in the Incident
        list and updates the ones the game changed or added. The cards follow
        its log; the ward queue and its saved progress are left alone."""
        if self.running:
            messagebox.showinfo(TITLE, "Stop the bot first: the scan needs the game to itself.")
            return
        self.run_queue, self.run_pos, self.count_base, self.total = [], 0, 0, 0
        self._launch(self.program() + ["--bot", "--control", "--mode", "scan"])
        self.run_shutdown = False  # a scan is started at the PC, and short
        self.now_lbl.configure(text="Scanning the wards")
        self._refresh_subtitle()

    def _launch(self, cmd):
        """Run the bot with `cmd` and follow it."""
        self._store()
        if self.run_queue:
            self._save_progress()  # starting over clears the old counts
        self._clear_log()
        if self.shutdown_pending:
            # A shutdown from the last run is counting down: you are here and
            # starting again, so it must not turn the PC off mid-run.
            self._cancel_shutdown()
        self._clear_changed()  # this run reads the banners again
        self._moves = None  # wards the game moved, as this run finds them (_ward_moved)
        self._write("> bot " + " ".join(cmd[cmd.index("--control") + 1:]) + "\n")
        self.stop_reason = None
        self.error_detail = ""  # the bot's "Error: ..." line, if it could not start
        self.finish_text = ""
        self.running, self.bot_started = True, False
        self.run_shutdown, self.run_delay = self.shutdown.get(), self._delay()
        self.proc = subprocess.Popen(cmd, cwd=paths.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace",
                                     stdin=subprocess.PIPE, creationflags=NO_WINDOW)
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
        self.update_summary()
        self.start_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)
        self._show_paused(False)
        self.pause_btn.set_enabled(True)
        self.pill.set("running")
        self.now_lbl.configure(text="Starting\u2026")
        self._set_count(self.count_base)
        if self.count_base:
            self._write(f"Continuing: {self.count_base} of {self.total} runs were already done.\n")

    def _reader(self, proc):
        for line in proc.stdout:
            self.lines.put(line)
        proc.wait()
        self.lines.put(("ended", proc))  # which bot ended: an old one must not end a new run

    PAUSE_TEXT, RESUME_TEXT = "\u25ae\u25ae  PAUSE", "▶  RESUME"

    def _pause(self):
        """Pause or resume the running bot. It keeps its place in the queue,
        and the button changes when the bot confirms (F8 works too)."""
        if not (self.proc and self.proc.poll() is None):
            return
        try:
            self.proc.stdin.write("resume\n" if self.paused else "pause\n")
            self.proc.stdin.flush()
        except OSError:
            pass

    def _shutdown_changed(self):
        """The switch or the delay changed: tell the bot that is running, so it
        shuts the PC down (or stays on) as the window now says when it stops."""
        if not (self.running and self.proc and self.proc.poll() is None):
            return  # nothing to tell: Start uses the choice as it is then
        self.run_shutdown, self.run_delay = self.shutdown.get(), self._delay()
        try:
            self.proc.stdin.write(f"shutdown on {self.run_delay}\n" if self.run_shutdown
                                  else "shutdown off\n")
            self.proc.stdin.flush()
        except OSError:
            pass

    def _show_paused(self, paused):
        self.paused = paused
        self.pause_btn.configure(text=self.RESUME_TEXT if paused else self.PAUSE_TEXT)
        self.update_summary()  # the queue panel says PAUSED / RUNNING

    STOP_TEXT, CANCEL_SHUTDOWN_TEXT = "■  STOP", "✕  KEEP PC ON"

    def _stop(self):
        if self.running:
            self.stop_reason = "quit"
            self._kill_bot()  # same as quitting: never shuts the PC down
            # If the bot's output never closes (it could not be ended), do
            # not leave the window stuck on RUNNING.
            proc = self.proc
            self.after(5000, lambda: self.running and self.proc is proc and self._finished())
        elif self.shutdown_pending:
            self._cancel_shutdown()

    def _set_shutdown_pending(self, pending):
        """While a shutdown counts down, the Stop button cancels it."""
        self.shutdown_pending = pending
        if pending and not self.running:
            self.stop_btn.configure(text=self.CANCEL_SHUTDOWN_TEXT)
            self.stop_btn.set_enabled(True)
        else:
            self.stop_btn.configure(text=self.STOP_TEXT)
            self.stop_btn.set_enabled(self.running)

    def _cancel_shutdown(self):
        if cancel_shutdown():
            self._write("Shutdown cancelled.\n")
        else:
            self._write("No shutdown to cancel (it may have been cancelled already).\n")
        self._set_shutdown_pending(False)

    def _kill_bot(self):
        """End the bot and its child processes. The one-file .exe runs as a
        small launcher plus the real program; ending only the launcher would
        leave the bot playing."""
        try:
            run_hidden(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], timeout=10)
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.kill()

    def _pump(self):
        try:
            while True:
                item = self.lines.get_nowait()
                if isinstance(item, tuple):  # ("ended", proc)
                    if item[1] is self.proc and self.running:
                        self._finished()
                else:
                    self._write(item)
                    self._track(item)
        except queue.Empty:
            pass
        except Exception as e:
            # One bad line must not stop the window from following the bot
            # (and from noticing when it ends).
            try:
                self._write(f"(could not show a log line: {e})\n")
            except Exception:
                pass
        finally:
            self.after(150, self._pump)

    def _finished(self):
        if not self.running:
            return
        self.running = False
        self.start_btn.set_enabled(True)
        self._show_paused(False)
        self.pause_btn.set_enabled(False)
        reason = self.stop_reason
        if reason is None:
            # The bot ended without saying why (and not through Stop): it was
            # killed or crashed too hard to report it. It could not notify or
            # shut down by itself, so the app does.
            reason = "crash"
            code = self.proc.returncode if self.proc else None
            self._write(f"The bot ended unexpectedly (exit code {code}).\n")
            self._after_crash(f"The bot process ended unexpectedly (exit code {code}).")
        state, text = {
            "runs": ("finished", "Finished: every quest in the queue is done"),
            "time_limit": ("finished", "Finished: played as long as Human-like behaviour allows"),
            "story_done": ("finished", "Finished: the story is caught up"),
            "scan_done": ("finished", "Finished: every ward in the Incident list is checked"),
            "no_souls": ("finished", "Finished: fewer than 5 souls left"),
            "no_strike_ward": ("error", "Stopped: no Strike ward has an ATK bonus"),
            "no_raid_souls": ("finished", "Finished: no souls left for a raid"),
            "no_raid": ("error", "Stopped: the Raid list has no target"),
            "stuck": ("error", "Stopped: stuck on a screen it does not know"),
            "error": ("error", "Stopped: the emulator stopped answering"),
            "stop_rule": ("error", "Stopped: a stop rule was hit"),
            "no_wards": ("error", "Stopped: none of the queued wards has an active incident"),
            "wards_changed": ("error", "Stopped: the game's wards changed"),
            "setup_error": ("error", "Could not start: is BlueStacks open? (see the log)"),
            "crash": ("error", "Stopped: the bot hit an error (see the log)"),
        }.get(reason, ("idle", "Stopped"))
        if reason == "setup_error" and self.error_detail:
            text = f"Could not start: {self.error_detail}"  # e.g. the wrong BlueStacks size
        self.pill.set(state)
        self.now_lbl.configure(text=text)
        self.finish_text = "" if reason == "quit" else text  # you stopped it: back to "Ready"
        self._write("-- bot stopped --\n")
        if reason == "runs" and self.run_queue:
            self._clear_progress()  # the whole ward queue is done: nothing to continue
        elif self.run_queue and any(q["done"] for q in self.run_queue):
            self._write("Progress is saved: Start continues from here.\n")
        self._set_shutdown_pending(self.shutdown_pending)  # Stop turns into Cancel shutdown
        self.update_summary()  # back to the queue as set up

    def _after_crash(self, detail):
        """Notify, and shut down if this run asked for it. Only after the bot
        got going: a failure at start-up happens while you are at the PC."""
        delay = self.run_delay if self.run_shutdown and self.bot_started else None
        if delay is not None:
            # Started here, at once: the notification below can take seconds,
            # and closing the window meanwhile must not lose the shutdown.
            if shutdown_pc(delay):
                self._write(f"Shutting the PC down in {delay} seconds.\n")
                self.shutdown_pending = True
            else:
                delay = None
        threading.Thread(target=notify_stop, args=("crash", detail, delay), daemon=True).start()

    def _set_count(self, done):
        self.done = done
        self._refresh_subtitle()

    def _track(self, line):
        """Update the progress panel from the bot's log lines."""
        msg = re.sub(r"^\[\d\d:\d\d:\d\d\] ", "", line.strip())
        m = re.match(r"(Ward #\d+.*?) \((\w)\): starting run (\d+)/(\d+)", msg)
        progress = re.match(r"Ward #(\d+).*?: (\d+)/\d+ runs done", msg)
        nxt = re.match(r"Next: Ward #(\d+)", msg)
        if m:
            ward, run = int(re.search(r"#(\d+)", m.group(1)).group(1)), int(m.group(3))
            self._ward_progress(ward, run - 1)
            # Its runs are in the queue panel; the header adds the queue's count.
            self.now_lbl.configure(text=m.group(1))
        elif progress:
            self._ward_progress(int(progress.group(1)), int(progress.group(2)))
        elif nxt:
            self._ward_progress(int(nxt.group(1)), 0)
        elif msg.startswith("Playing "):
            self.now_lbl.configure(text=msg)
        elif msg.startswith("Strike: "):
            self.now_lbl.configure(text="Strike  ·  highest ATK bonus ward  ·  Soul Bonus x5")
        elif msg.startswith("Raid: "):
            diff = re.search(r"difficulty (\w)", msg)
            self.now_lbl.configure(text=f"Raid  ·  random raid target  ·  difficulty {diff.group(1) if diff else 'C'}")
        elif msg.startswith("Quests cleared this session:"):
            self._set_count(self.count_base + int(msg.split(":")[1]))
        elif msg.startswith("Paused"):
            self.pill.set("paused")
            self._show_paused(True)
        elif msg.startswith("Taking a break: "):
            self.before_break = self.now_lbl.cget("text")
            until = re.search(r"until about (\d\d:\d\d)", msg)
            self.now_lbl.configure(text=f"On a break until {until.group(1)}" if until else "On a break")
        elif msg.startswith("Break over"):
            self.now_lbl.configure(text=getattr(self, "before_break", "") or "Playing")
        elif msg.startswith("Resumed"):
            self.pill.set("running")
            self._show_paused(False)
        elif msg.startswith("Error: "):
            self.error_detail = msg[len("Error: "):]
        elif msg.startswith("Stopped ("):
            self.stop_reason = msg[len("Stopped ("):].rstrip(").")
        elif msg.startswith("Running. F8"):
            self.bot_started = True  # past set-up: an error from now on is mid-run
        elif msg.startswith("Shutting the PC down in"):
            self._set_shutdown_pending(True)
        elif msg.startswith("Pause/Resume is not available"):
            self.pause_btn.set_enabled(False)
        elif re.match(r"(Updated|Added|Removed) ward #\d+", msg):
            # The bot saved what the game changed: show it on the cards now.
            self.reload_wards(int(re.search(r"#(\d+)", msg).group(1)))
        elif re.match(r"The .+ is now Ward #\d+ \(it was Ward #\d+\)", msg):
            new, old = map(int, re.findall(r"Ward #(\d+)", msg))
            self._ward_moved(old, new)
        elif re.match(r"Ward #(\d+) is no longer the ", msg):
            self._ward_changed(int(re.match(r"Ward #(\d+)", msg).group(1)))
        elif re.match(r"Ward #(\d+) is not in the Incident list", msg):
            ward = int(re.match(r"Ward #(\d+)", msg).group(1))
            for q in self.run_queue:
                if q["ward"] == ward:
                    q["skipped"] = True
            self.update_summary()
        elif re.search(r"\(score [\d.]+\)$", msg):
            if self.mode.get() == "story" and self.now_lbl.cget("text").startswith("Starting"):
                self.now_lbl.configure(text=f"{BOOKS[self.book.get()]}  ·  {self.story_diff.get().title()}")
        self._refresh_subtitle()

    def _ward_moved(self, old, new):
        """The game moved a queued ward from `old` to `new` and the bot plays
        it there: its queue entry (and saved progress) follow it, and so does
        its place in the queue, with its runs and difficulty, when no other
        queued ward stays on `new`.

        The bot reports one move at a time. When the game swapped queued
        wards, the moves are applied together: an entry is found by the ward
        it was queued as, never by one an earlier move gave it."""
        for i, q in enumerate(self.run_queue):
            if q.setdefault("queued", q["ward"]) == old and q["ward"] == old and i >= self.run_pos:
                q["ward"] = new
                break
        if getattr(self, "_moves", None) is None:
            # The queue as it was before the game moved anything this run.
            self._moves, self._order_before = {}, list(self.order)
            self._settings_before = {n: (self.cards[n].runs.get(), self.cards[n].diff.get())
                                     for n in self.order if n in self.cards}
        self._moves[old] = new
        order = [self._moves.get(n, n) for n in self._order_before]
        if len(set(order)) == len(order) and all(n in self.cards for n in order):
            self.order = order
            for was, now in self._moves.items():
                if was in self._settings_before:
                    runs, diff = self._settings_before[was]
                    self.cards[now].runs.set(runs)
                    self.cards[now].diff.set(diff)
        self._save_progress()
        self._refresh_order()

    def _ward_changed(self, ward):
        """The bot skipped `ward`: the game changed it."""
        if ward in self.cards:
            self.cards[ward].set_changed(True)
        for q in self.run_queue:
            if q["ward"] == ward:
                q["skipped"] = "changed"
        if not self.changed_bar.winfo_ismapped():
            self.changed_bar.pack(fill="x", padx=24, pady=(0, 6), after=self._mode_bar)
        self.update_summary()

    def _clear_changed(self):
        for card in self.cards.values():
            card.set_changed(False)
        self.changed_bar.pack_forget()

    def _clear_log(self):
        self.history.clear()
        self.log_last.configure(text="")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    # Bot lines that are taps or set-up chatter: shown only with "Show taps".
    DETAIL = re.compile(r"\(score [\d.]+\)$|^Quests cleared this session|^Actions:|^Taps go through"
                        r"|^ADB taps are blocked|^Turn on BlueStacks|^Running\. F8|^> bot")

    def _write(self, text):
        self.history.append(text)
        self._show(text)

    def _show(self, text):
        m = re.match(r"(\[\d\d:\d\d:\d\d\] )(.*)", text, re.S)
        stamp, msg = (m.group(1), m.group(2)) if m else ("", text)
        if not self.show_taps.get() and self.DETAIL.search(msg.strip()):
            return
        self.log.configure(state="normal")
        if stamp:
            self.log.insert("end", stamp, "time")
        self.log.insert("end", msg, self._tag(msg))
        self.log.see("end")
        self.log.configure(state="disabled")
        if msg.strip():  # the folded header shows the latest line
            self.log_last.configure(text=(stamp + msg.strip().splitlines()[-1]).strip(),
                                    fg=ui.ACCENT if self._tag(msg) == "err" else ui.MUTED)

    def _redraw_log(self):
        self.log_last.configure(text="")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        for text in self.history:
            self._show(text)

    @staticmethod
    def _tag(msg):
        if msg.startswith("> "):
            return "cmd"
        if re.search(r"failed|Stopping|Stuck|unexpectedly|not in the Incident|will not select|Traceback|Error", msg):
            return "err"
        if re.search(r"cleared|runs done|[Rr]un \d+(/\d+)? done|finished all|is done|caught up", msg):
            return "ok"
        if re.search(r"Ward #|Next:|Ward queue|^Playing |^Story:|^Strike:|^Raid:|open_ward|leave_ward", msg):
            return "ward"
        if re.search(r"\(score [\d.]+\)", msg):
            return "act"
        return "msg"

    # ---------- updates ----------
    def _start_updates(self):
        """Report how the last update went, then check for a new version
        quietly 20 s after start and every few hours."""
        message = updater.finish(self.updater.exe, __version__)
        if message:
            self._write(message + "\n")
        self._show_update()
        if self.updater.supported:
            self.after(updater.FIRST_CHECK_MS, self._check_updates)
            self.after(250, self._poll_updates)

    def _check_updates(self):
        self.updater.check(quiet=True)
        self.after(updater.CHECK_EVERY_MS, self._check_updates)

    def _poll_updates(self):
        try:
            if self.updater.poll():
                self._show_update()
        finally:
            self.after(250, self._poll_updates)

    def _show_update(self):
        u = self.updater
        version = u.release["version"] if u.release else ""
        # (symbol colour, green dot, clickable, note beside it, tooltip)
        fg, badge, enabled, note, tip = {
            "idle": (ui.MUTED, False, True, "", f"v{__version__}: check for updates"),
            "checking": (ui.MUTED, False, False, "Checking\u2026", "Checking for updates\u2026"),
            "current": (ui.MUTED, False, True, "", f"v{__version__} is up to date. Click to check again."),
            "available": (ui.GREEN, True, True, "", f"v{version} is available. Click to install it."),
            "downloading": (ui.MUTED, False, False, f"Downloading {int(u.progress * 100)}%",
                            f"Downloading v{version}"),
            "verifying": (ui.MUTED, False, False, "Checking update\u2026", f"Checking v{version}"),
            "ready": (ui.GREEN, False, True, "", f"v{version} is ready: restart to finish updating."),
            "failed": (ui.ACCENT, False, True, "Update failed",
                       f"Update failed: {(u.error or '').rstrip('.')}. Click to retry."),
        }[u.state]
        if self._manual_check and u.state == "current":
            self._manual_check = False
            self._write(f"You have the latest version (v{__version__}).\n")
            self._flash_note("\u2713  Up to date")
        elif not self._note_job or note:
            self._set_note(note, ui.ACCENT if u.state == "failed" else ui.MUTED)
        if u.state in ("available", "failed", "ready") and getattr(self, "_update_said", None) != (u.state, version):
            self._update_said = (u.state, version)
            self._write({"available": f"Version {version} is available: click the update button "
                                      "(top right) to install it.\n",
                         "ready": f"Version {version} is ready: click Restart to update.\n",
                         "failed": f"Update: {u.error}\n"}[u.state])
        self._update_tip = tip
        if u.state == "ready":
            self.update_btn.pack_forget()
            self.restart_btn.pack(side="left")
        else:
            self.restart_btn.pack_forget()
            self.update_btn.pack(side="left")
            self.update_btn.set(fg=fg, badge=badge, enabled=enabled)

    def _set_note(self, text, colour):
        if self._note_job:
            self.after_cancel(self._note_job)
            self._note_job = None
        self.update_note.configure(text=text, fg=colour)

    def _flash_note(self, text):
        """A note beside the update button that goes away by itself."""
        self._set_note(text, ui.GREEN)
        self._note_job = self.after(2500, lambda: self._set_note("", ui.MUTED))

    def _update_clicked(self):
        u = self.updater
        if not u.supported:
            self._write("Updates are installed by the released TokyoGhoulBot.exe; this copy runs from "
                        f"the source. New versions: {updater.RELEASES_PAGE}\n")
            return
        if u.state in ("idle", "current") or (u.state == "failed" and not u.release):
            self._manual_check = True
            u.check()  # not quiet: a failure is shown
            self._show_update()
            return
        if u.state == "ready":
            if self.running:
                messagebox.showinfo(TITLE, "Stop the bot first: the update restarts the app.")
                return
            if u.apply():
                self._store()
                self.destroy()  # the helper swaps the exe once the app has closed
            else:
                self._show_update()  # says it failed, and offers a retry
            return
        u.install()
        self._show_update()

    def _close(self):
        self.updater.close()
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno(TITLE, "The bot is running. Stop it and close?"):
                return
            self.stop_reason = "quit"  # you stopped it: never a crash, never a shutdown
            self._kill_bot()
        self._store()
        self.destroy()


def _from_handle(number, mode, flags):
    """A standard stream rebuilt from the handle the app passed (the windowed
    .exe starts without them), or None."""
    import ctypes
    import msvcrt

    get = ctypes.windll.kernel32.GetStdHandle
    get.restype = ctypes.c_void_p
    handle = get(number)
    if not handle or handle == ctypes.c_void_p(-1).value:
        return None
    try:
        return open(msvcrt.open_osfhandle(handle, flags), mode, encoding="utf-8",
                    **({"buffering": 1} if mode == "w" else {}))
    except OSError:
        return None


def _output_to_app():
    """Send this child process's output back to the app through the pipe."""
    if sys.stdout is None:
        sys.stdout = sys.stderr = _from_handle(-11, "w", 0)
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (AttributeError, ValueError):
            pass


def run_bot(argv):
    """Bot mode of the .exe: output goes back to the app through the pipe,
    and Pause / Resume come in through stdin. In the windowed .exe Python
    starts without these streams, so they are rebuilt from the handles the
    app passed. Nothing here may stop the bot from starting."""
    _output_to_app()
    if sys.stdin is None:
        sys.stdin = _from_handle(-10, "r", os.O_RDONLY)
        if sys.stdin is None and "--control" in argv:
            print("Pause/Resume is not available in this window; F8 still works.", flush=True)
    from . import bot
    bot.main(argv)


def main(argv):
    if argv and argv[0] == "--bot":
        run_bot(argv[1:])
    elif argv and argv[0] == "--self-test":
        from . import selftest
        selftest.main(argv[1] if len(argv) > 1 else "self-test.json")
    else:
        App().mainloop()
