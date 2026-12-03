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
        "success": (GREEN, "#52dca0", BG),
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
    """An on/off switch with a label (none when `text` is empty)."""

    W, H = 36, 20

    def __init__(self, master, text, variable, bg=PANEL):
        super().__init__(master, bg=bg)
        self.var = variable
        self.canvas = tk.Canvas(self, width=self.W, height=self.H, bg=bg, highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left")
        lbl = tk.Label(self, text=text, bg=bg, fg=TEXT, font=font(10), cursor="hand2")
        if text:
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
        self.colour = ACCENT
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, fraction, colour=None):
        self.fraction = max(0.0, min(1.0, fraction))
        self.colour = colour or self.colour
        self.draw()

    def draw(self):
        w, h = self.winfo_width(), int(self["height"])
        self.delete("all")
        self.create_rectangle(0, 0, w, h, fill=BORDER, outline="")
        if self.fraction > 0:
            self.create_rectangle(0, 0, max(h, w * self.fraction), h, fill=self.colour, outline="")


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


class StatusLine(tk.Frame):
    """The line under the title: a coloured dot, a bold word and a few words
    after it ("● Running · Ward #3 Kanei · 4/12"). set(state) picks the colour;
    show(word, detail) the words. Without a word it shows only the detail, dimmed."""

    COLOURS = {"idle": MUTED, "running": GREEN, "paused": AMBER, "finished": BLUE, "error": ACCENT}

    def __init__(self, master, bg):
        super().__init__(master, bg=bg)
        self.state = "idle"
        self.dot = tk.Canvas(self, width=10, height=10, bg=bg, highlightthickness=0)
        self.word = tk.Label(self, bg=bg, font=font(9, "bold"), padx=0)
        self.detail = tk.Label(self, bg=bg, fg=MUTED, font=font(9), padx=0, anchor="w")
        self.show("", "")

    def set(self, state):
        self.state = state

    def show(self, word, detail):
        colour = self.COLOURS[self.state]
        for w in (self.dot, self.word, self.detail):
            w.pack_forget()
        if word:
            self.dot.delete("all")
            self.dot.create_oval(1, 1, 9, 9, fill=colour, outline="")
            self.dot.pack(side="left", padx=(0, 6), pady=(2, 0))
            self.word.configure(text=word, fg=colour)
            self.word.pack(side="left")
        self.detail.configure(text=(f"  ·  {detail}" if word and detail else detail),
                              fg=MUTED if word else FAINT)
        self.detail.pack(side="left")


class Tooltip:
    """A small note shown under a widget while the pointer rests on it.
    text: a string, or a function that returns the current one."""

    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._later, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Button-1>", self._hide, add="+")

    def _later(self, _=None):
        self.job = self.widget.after(450, self._show)

    def _show(self):
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        tk.Label(self.tip, text=text, bg=CARD, fg=TEXT, font=font(9), padx=8, pady=4,
                 highlightthickness=1, highlightbackground=BORDER).pack()
        self.tip.update_idletasks()
        x = self.widget.winfo_rootx() + self.widget.winfo_width() - self.tip.winfo_width()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip.wm_geometry(f"+{x}+{y}")

    def _hide(self, _=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class DownloadButton(tk.Label):
    """The update button: a rounded square with a download icon (an arrow
    into a tray), and an optional green dot in its corner when an update is
    waiting. Tk draws canvas lines without smoothing, so the button is drawn
    as an anti-aliased picture (OpenCV, 4x and scaled down) instead."""

    W, H = 38, 38             # the picture, with room for the dot
    BOX = (1, 5, 33, 37)      # the button inside it: x0, y0, x1, y1
    SCALE = 4
    # The icon on a 24-unit grid: tray, arrow head, shaft.
    TRAY = [(3, 15), (3, 19), (3.6, 20.4), (5, 21), (19, 21), (20.4, 20.4), (21, 19), (21, 15)]
    HEAD = [(7, 10), (12, 15), (17, 10)]
    SHAFT = [(12, 15), (12, 3)]

    def __init__(self, master, command, bg):
        super().__init__(master, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self.bg, self.command = bg, command
        self.fg, self.badge, self.enabled, self.hover = MUTED, False, True, False
        self._pictures = {}
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", lambda e: self.enabled and self.command())
        self.draw()

    def _hover(self, on):
        self.hover = on
        self.draw()

    def set(self, fg=None, badge=None, enabled=None):
        if fg is not None:
            self.fg = fg
        if badge is not None:
            self.badge = badge
        if enabled is not None:
            self.enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
        self.draw()

    def draw(self):
        hot = self.hover and self.enabled
        fill = CARD_HOVER if hot else CARD
        border = FAINT if hot else BORDER
        if self.fg == GREEN and self.enabled:  # an update is waiting: a green tint
            fill, border = ("#1d4031" if hot else "#173327"), "#2b6e51"
        fg = (TEXT if hot and self.fg == MUTED else self.fg) if self.enabled else FAINT
        key = (fill, border, fg, self.badge)
        if key not in self._pictures:
            self._pictures[key] = tk.PhotoImage(master=self, data=self._render(*key))
        self.configure(image=self._pictures[key])

    @staticmethod
    def _bgr(colour):
        return tuple(int(colour[i:i + 2], 16) for i in (5, 3, 1))

    def _render(self, fill, border, fg, badge):
        """PNG bytes (base64) of the button in these colours."""
        import base64

        import cv2
        import numpy as np

        k, aa = self.SCALE, cv2.LINE_AA
        img = np.empty((self.H * k, self.W * k, 3), np.uint8)
        img[:] = self._bgr(self.bg)
        x0, y0, x1, y1 = (v * k for v in self.BOX)

        def rounded(x0, y0, x1, y1, r, colour):
            c = self._bgr(colour)
            cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), c, -1, aa)
            cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), c, -1, aa)
            for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
                cv2.circle(img, (cx, cy), r, c, -1, aa)

        rounded(x0, y0, x1, y1, 7 * k, border)
        rounded(x0 + k, y0 + k, x1 - k, y1 - k, 6 * k, fill)

        # The 24-unit icon, 16 px wide, in the middle of the button.
        shift = 4  # sub-pixel coordinates
        size, cx, cy = 16 * k, (x0 + x1) / 2, (y0 + y1) / 2

        def points(grid):
            return np.array([[round((cx + (gx - 12) * size / 24) * 16), round((cy + (gy - 12) * size / 24) * 16)]
                             for gx, gy in grid], np.int32)

        colour, width = self._bgr(fg), round(1.9 * k)
        for line in (self.TRAY, self.HEAD, self.SHAFT):
            pts = points(line)
            cv2.polylines(img, [pts], False, colour, width, aa, shift)
            for x, y in pts[[0, -1]]:  # round ends
                cv2.circle(img, (int(x), int(y)), width * 8, colour, -1, aa, shift)  # radius in 1/16 px
        if badge:
            bx, by = x1 - k, y0 + k
            cv2.circle(img, (bx, by), 6 * k, self._bgr(self.bg), -1, aa)
            cv2.circle(img, (bx, by), 4 * k, self._bgr(GREEN), -1, aa)
        small = cv2.resize(img, (self.W, self.H), interpolation=cv2.INTER_AREA)
        return base64.b64encode(cv2.imencode(".png", small)[1].tobytes())
