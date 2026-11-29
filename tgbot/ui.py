"""Dark theme and the small custom widgets the app is built from.

Plain Tkinter widgets cannot be themed dark on Windows, so the controls here
are drawn from Labels, Frames and Canvases.
"""
import ctypes
import tkinter as tk
from tkinter import ttk

# ---------- palette ----------
BG = "#0f0f13"          # window
PANEL = "#16161c"       # sections
CARD = "#1d1d25"        # ward cards, inputs
CARD_HOVER = "#23232d"
CARD_ON = "#2a171d"     # selected card: a hint of red
INPUT = "#262631"
BORDER = "#2d2d39"
TEXT = "#ececf1"
MUTED = "#9191a1"
FAINT = "#5d5d6c"
ACCENT = "#e0263c"      # Tokyo Ghoul red
ACCENT_HOVER = "#ff3d55"
ACCENT_DARK = "#7a1522"
GREEN = "#38cc8c"
AMBER = "#f2b33d"
BLUE = "#7ea6ff"

FONT = "Segoe UI"
MONO = "Consolas"


def font(size=10, weight="normal"):
    return (FONT, size, weight)


def dark_title_bar(win):
    """Windows 10/11: dark title bar matching the window (no-op elsewhere)."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        on = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), 4) == 0:
                break
        r, g, b = (int(BG[i:i + 2], 16) for i in (1, 3, 5))
        colour = ctypes.c_int(r | g << 8 | b << 16)  # DWMWA_CAPTION_COLOR, Windows 11
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colour), 4)
    except Exception:
        pass


def fast_resize(win):
    """Make resizing the window smooth on Windows.

    Tk's window classes ask Windows to repaint the whole window, every
    widget included, at every step of a resize drag (CS_HREDRAW and
    CS_VREDRAW). With a few hundred widgets that takes ~200 ms per step. Tk
    redraws any widget whose size or place changes by itself, so these flags
    are not needed; without them a step takes ~50 ms.
    """
    try:
        user32 = ctypes.windll.user32
        get, put = user32.GetClassLongPtrW, user32.SetClassLongPtrW
        get.restype = put.restype = ctypes.c_ssize_t
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        put.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        win.update_idletasks()
        inner = win.winfo_id()  # a widget window (class TkChild)
        for hwnd in (inner, user32.GetParent(inner)):  # and the frame (TkTopLevel)
            put(hwnd, -26, get(hwnd, -26) & ~0x3)  # GCL_STYLE without CS_VREDRAW | CS_HREDRAW
    except Exception:
        pass


def style_scrollbars(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure("Dark.Vertical.TScrollbar", troughcolor=PANEL, background=BORDER, bordercolor=PANEL,
                lightcolor=BORDER, darkcolor=BORDER, arrowcolor=MUTED, gripcount=0, arrowsize=12)
    s.map("Dark.Vertical.TScrollbar", background=[("active", FAINT)])


def inside(widget, event_widget):
    """True if event_widget is `widget` or one of its children."""
    w = event_widget
    while w is not None:
        if w is widget:
            return True
        w = getattr(w, "master", None)
    return False


class Button(tk.Label):
    """Flat button. kind: primary (red), ghost (outlined), subtle (text only)."""

    KINDS = {
        "primary": (ACCENT, ACCENT_HOVER, "#ffffff"),
        "ghost": (CARD, CARD_HOVER, TEXT),
        "subtle": (PANEL, CARD, MUTED),
    }

    def __init__(self, master, text, command, kind="primary", size=10, **kw):
        self.bg, self.hover, self.fg = self.KINDS[kind]
        super().__init__(master, text=text, bg=self.bg, fg=self.fg, font=font(size, "bold"),
                         padx=kw.pop("padx", 18), pady=kw.pop("pady", 8), cursor="hand2",
                         highlightthickness=1 if kind == "ghost" else 0,
                         highlightbackground=BORDER, **kw)
        self.command = command
        self.enabled = True
        self.bind("<Enter>", lambda e: self.enabled and self.configure(bg=self.hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self.bg if self.enabled else CARD))
        self.bind("<Button-1>", lambda e: self.enabled and self.command())

    def set_enabled(self, on):
        self.enabled = on
        self.configure(bg=self.bg if on else CARD, fg=self.fg if on else FAINT,
                       cursor="hand2" if on else "arrow")


class Segmented(tk.Frame):
    """A row of options where one is selected, e.g. Wards | Story or C B A."""

    def __init__(self, master, options, variable, command=None, small=False):
        super().__init__(master, bg=BORDER)
        self.var, self.command = variable, command
        self.items = {}
        for i, (value, text) in enumerate(options):
            # small: same height as a Stepper, so they line up side by side
            lbl = tk.Label(self, text=text, font=font(10, "bold"),
                           padx=10 if small else 18, pady=4 if small else 6, cursor="hand2")
            lbl.grid(row=0, column=i, padx=(1, 1 if i == len(options) - 1 else 0), pady=1)
            lbl.bind("<Button-1>", lambda e, v=value: self.select(v))
            self.items[value] = lbl
        variable.trace_add("write", lambda *a: self.refresh())
        self.refresh()

    def select(self, value):
        self.var.set(value)
        if self.command:
            self.command()

    def refresh(self):
        for value, lbl in self.items.items():
            on = self.var.get() == value
            lbl.configure(bg=ACCENT if on else CARD, fg="#ffffff" if on else MUTED)


class Stepper(tk.Frame):
    """[-] number [+] with a text box you can also type in."""

    def __init__(self, master, variable, lo=0, hi=9999, step=1, width=4):
        super().__init__(master, bg=BORDER)
        self.var, self.lo, self.hi, self.stepsize = variable, lo, hi, step
        minus = tk.Label(self, text="−", width=2, font=font(10, "bold"), bg=INPUT, fg=MUTED, cursor="hand2")
        entry = tk.Entry(self, textvariable=variable, width=width, justify="center", font=font(10, "bold"),
                         bg=INPUT, fg=TEXT, insertbackground=TEXT, relief="flat", highlightthickness=0)
        plus = tk.Label(self, text="+", width=2, font=font(10, "bold"), bg=INPUT, fg=MUTED, cursor="hand2")
        minus.grid(row=0, column=0, padx=(1, 0), pady=1, ipady=3)
        entry.grid(row=0, column=1, padx=1, pady=1, ipady=3)
        plus.grid(row=0, column=2, padx=(0, 1), pady=1, ipady=3)
        for btn, d in ((minus, -1), (plus, 1)):
            btn.bind("<Button-1>", lambda e, d=d: self.step(d))
            btn.bind("<Enter>", lambda e, b=btn: b.configure(fg=TEXT, bg=CARD_HOVER))
            btn.bind("<Leave>", lambda e, b=btn: b.configure(fg=MUTED, bg=INPUT))
        entry.bind("<FocusOut>", lambda e: self.var.set(self.value()))

    def value(self):
        try:
            v = int(str(self.var.get()).strip())
        except (ValueError, tk.TclError):
            v = self.lo
        return max(self.lo, min(self.hi, v))

    def step(self, d):
        self.var.set(max(self.lo, min(self.hi, self.value() + d * self.stepsize)))


class Toggle(tk.Frame):
    """An on/off switch with a label."""

    W, H = 36, 20

    def __init__(self, master, text, variable, bg=PANEL):
        super().__init__(master, bg=bg)
        self.var = variable
        self.canvas = tk.Canvas(self, width=self.W, height=self.H, bg=bg, highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left")
        lbl = tk.Label(self, text=text, bg=bg, fg=TEXT, font=font(10), cursor="hand2")
        lbl.pack(side="left", padx=(8, 0))
        for w in (self.canvas, lbl):
            w.bind("<Button-1>", lambda e: self.var.set(not self.var.get()))
        variable.trace_add("write", lambda *a: self.draw())
        self.draw()

    def draw(self):
        c, w, h, on = self.canvas, self.W, self.H, bool(self.var.get())
        c.delete("all")
        fill = ACCENT if on else BORDER
        c.create_oval(0, 0, h, h, fill=fill, outline=fill)
        c.create_oval(w - h, 0, w, h, fill=fill, outline=fill)
        c.create_rectangle(h / 2, 0, w - h / 2, h, fill=fill, outline=fill)
        x = w - h + 3 if on else 3
        c.create_oval(x, 3, x + h - 6, h - 3, fill="#ffffff" if on else MUTED, outline="")


class Badge(tk.Canvas):
    """Round marker: an empty ring, or a red disc with the play order."""

    SIZE = 28

    def __init__(self, master, bg):
        super().__init__(master, width=self.SIZE, height=self.SIZE, bg=bg, highlightthickness=0, cursor="hand2")
        self.set(None)

    def set(self, number):
        s = self.SIZE
        self.delete("all")
        if number is None:
            self.create_oval(3, 3, s - 3, s - 3, outline=FAINT, width=2)
        else:
            self.create_oval(2, 2, s - 2, s - 2, fill=ACCENT, outline=ACCENT)
            self.create_text(s / 2, s / 2, text=str(number), fill="#ffffff", font=font(10, "bold"))


class ProgressBar(tk.Canvas):
    def __init__(self, master, bg, height=6):
        super().__init__(master, height=height, bg=bg, highlightthickness=0)
        self.fraction = 0.0
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, fraction):
        self.fraction = max(0.0, min(1.0, fraction))
        self.draw()

    def draw(self):
        w, h = self.winfo_width(), int(self["height"])
        self.delete("all")
        self.create_rectangle(0, 0, w, h, fill=BORDER, outline="")
        if self.fraction > 0:
            self.create_rectangle(0, 0, max(h, w * self.fraction), h, fill=ACCENT, outline="")


class Tile(tk.Canvas):
    """The app's badge: a red rounded tile with the kanji 喰 (from 喰種,
    "ghoul") and a darker lower edge, like an app icon."""

    SIZE = 46

    def __init__(self, master, bg):
        s, r = self.SIZE, 9
        super().__init__(master, width=s, height=s, bg=bg, highlightthickness=0)
        pts = [r, 0, s - r, 0, s, 0, s, r, s, s - r, s, s, s - r, s, r, s, 0, s, 0, s - r, 0, r, 0, 0]
        self.create_polygon(pts, smooth=True, fill=ACCENT_DARK, outline="")
        top = [p - 3 if i % 2 and p == s else p for i, p in enumerate(pts)]  # shows the dark edge
        self.create_polygon(top, smooth=True, fill=ACCENT, outline="")
        self.create_text(s / 2, s / 2 - 2, text="喰", fill="#ffffff", font=("Yu Gothic UI", 20, "bold"))


class StatusCard(tk.Frame):
    """Status in the header: a small card with a coloured edge, a STATUS
    label and the state (IDLE / RUNNING / PAUSED / FINISHED / ERROR)."""

    COLOURS = {"idle": MUTED, "running": GREEN, "paused": AMBER, "finished": BLUE, "error": ACCENT}

    def __init__(self, master):
        super().__init__(master, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        self.edge = tk.Frame(self, width=4, bg=MUTED)
        self.edge.pack(side="left", fill="y")
        inner = tk.Frame(self, bg=CARD)
        inner.pack(side="left", padx=(10, 14), pady=5)
        tk.Label(inner, text="STATUS", bg=CARD, fg=FAINT, font=font(7, "bold")).pack(anchor="w")
        self.word = tk.Label(inner, bg=CARD, font=("Segoe UI Semibold", 11), width=9, anchor="w")
        self.word.pack(anchor="w")
        self.set("idle")

    def set(self, state):
        colour = self.COLOURS[state]
        self.word.configure(text=state.upper(), fg=colour)
        self.edge.configure(bg=colour)
        self.configure(highlightbackground=colour if state in ("running", "error") else BORDER)
