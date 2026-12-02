"""The emulator: screenshots over ADB, taps and swipes over ADB or the mouse.

Screenshots always come from ADB (exact 1080x1920 frames, even if the window
is small or covered). They come as raw pixels, which is about twice as quick
as a PNG the emulator has to compress; PNG is the fallback.

Taps go through ADB too when BlueStacks allows it (Settings > Advanced >
Android Debug Bridge turned on). Then the bot never touches your mouse.
With that setting off, BlueStacks answers "error: closed" to `adb shell`,
so the bot falls back to real mouse clicks on the BlueStacks window, and
waits while you are using the mouse or keyboard.
"""
import ctypes
import os
import shutil
import struct
import time

import cv2
import numpy as np
import win32api
import win32con
import win32gui

from .common import run_hidden

try:  # use real pixel coordinates on scaled / multi-monitor setups
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

BLUESTACKS_ADB = [
    r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
    r"C:\Program Files\BlueStacks\HD-Adb.exe",
]


def find_adb():
    for path in BLUESTACKS_ADB + [shutil.which("adb")]:
        if path and os.path.exists(path):
            return path
    raise SystemExit("Could not find adb. Install BlueStacks 5 or Android platform-tools.")


RGBA_FORMATS = (1, 2)  # Android's RGBA_8888 and RGBX_8888: 4 bytes a pixel, R first


def decode_raw(data):
    """The picture in `screencap`'s raw output, or None if `data` is not one.

    It is a header (width, height, pixel format, then on Android 12 and later
    a colour space) followed by the pixels, 4 bytes each.
    """
    if len(data) < 12:
        return None
    w, h, fmt = struct.unpack_from("<3I", data)
    size = w * h * 4
    if fmt not in RGBA_FORMATS or not size or len(data) - size not in (12, 16):
        return None
    rgba = np.frombuffer(data, np.uint8, count=size, offset=len(data) - size).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def _idle_ms():
    """Milliseconds since the last mouse or keyboard input on this PC."""
    return win32api.GetTickCount() - win32api.GetLastInputInfo()


class Device:
    """Takes screenshots from the emulator and taps on it."""

    raw = True  # False once a raw screenshot did not read: PNG from then on

    def __init__(self, serial="127.0.0.1:5555", window_title="BlueStacks",
                 force_mouse=False, idle_seconds=2.0):
        self.adb = find_adb()
        self.preferred = serial
        self.serial = serial
        self.window_title = window_title
        if not self.reconnect():
            raise SystemExit(
                f"adb could not reach BlueStacks at {serial}.\n"
                "In BlueStacks: Settings > Advanced > turn on 'Android Debug Bridge',\n"
                "then pass the address it shows with --device 127.0.0.1:<port>."
            )
        self.width, self.height = 1080, 1920
        self.screenshot()  # sets the real resolution
        # Every button image and tap position is for 1080x1920: at another
        # size nothing matches, and the bot would only give up after minutes.
        if (self.width, self.height) != (1080, 1920):
            raise SystemExit(f"BlueStacks must be set to 1080x1920 (portrait). "
                             f"It is {self.width}x{self.height}.")
        self.idle_ms = int(idle_seconds * 1000)
        self._own_input_at = 0  # tick count of the bot's last mouse click
        self.adb_input = not force_mouse and self._shell(["echo", "ok"]).strip() == "ok"

    def _shell(self, args):
        try:
            return self._run(["shell"] + args).decode(errors="ignore")
        except Exception:
            return ""

    def _run(self, args, use_serial=True):
        cmd = [self.adb] + (["-s", self.serial] if use_serial else []) + args
        return run_hidden(cmd)

    def _online_devices(self):
        out = self._run(["devices"], use_serial=False).decode(errors="ignore")
        return [line.split()[0] for line in out.splitlines()[1:]
                if line.strip().endswith("\tdevice")]

    def reconnect(self):
        """(Re)attach to BlueStacks. ADB sometimes drops 127.0.0.1:<port>
        while the emulator keeps running; then reconnect, or fall back to
        any other BlueStacks entry adb still lists (e.g. emulator-5554)."""
        self._run(["connect", self.preferred], use_serial=False)
        online = self._online_devices()
        for candidate in [self.preferred] + online:
            if candidate in online:
                self.serial = candidate
                return True
        return False

    def _grab(self):
        if self.raw:
            data = self._run(["exec-out", "screencap"])
            if not data:
                return None  # no answer: screenshot() reconnects
            img = decode_raw(data)
            if img is not None:
                return img
            self.raw = False
        data = self._run(["exec-out", "screencap", "-p"])
        if not data:
            return None
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    def screenshot(self):
        img = self._grab()
        if img is None:
            old = self.serial
            if self.reconnect():
                img = self._grab()
                if img is not None and self.serial != old:
                    print(f"  (adb reconnected via {self.serial})", flush=True)
        if img is None:
            raise RuntimeError("no picture from adb (is BlueStacks running?)")
        self.height, self.width = img.shape[:2]
        return img

    def _render_window(self):
        """The child window BlueStacks draws Android into."""
        found = []

        def child(hwnd, _):
            if win32gui.GetClassName(hwnd) == "BlueStacksApp":
                found.append(hwnd)

        def top(hwnd, _):
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd).startswith(self.window_title):
                win32gui.EnumChildWindows(hwnd, child, None)

        win32gui.EnumWindows(top, None)
        if not found:
            raise RuntimeError(f"No '{self.window_title}' window found. Is BlueStacks open?")
        return found[0]

    @staticmethod
    def _bring_to_front(top):
        if win32gui.IsIconic(top):
            win32gui.ShowWindow(top, win32con.SW_RESTORE)
        # Windows only lets the foreground app change focus; a tap of Alt
        # makes this process count as active for that call.
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        try:
            win32gui.SetForegroundWindow(top)
        except Exception:
            pass
        time.sleep(0.4)

    def _screen_point(self, hwnd, x, y):
        """Screen position of Android pixel (x, y), allowing for black bars
        when the window's shape does not match the game's."""
        _, _, cw, ch = win32gui.GetClientRect(hwnd)
        scale = min(cw / self.width, ch / self.height)
        ox = (cw - self.width * scale) / 2
        oy = (ch - self.height * scale) / 2
        return win32gui.ClientToScreen(hwnd, (int(ox + x * scale), int(oy + y * scale)))

    def tap(self, x, y):
        """Tap Android pixel (x, y): over ADB if allowed, else with the mouse."""
        if self.adb_input:
            self._shell(["input", "tap", str(int(x)), str(int(y))])
        else:
            self._wait_for_user()
            self._mouse_tap(x, y)
            self._own_input_at = win32api.GetTickCount()

    def swipe(self, x1, y1, x2, y2, ms=600):
        """Drag from (x1, y1) to (x2, y2), to scroll lists. Needs ADB taps."""
        if not self.adb_input:
            raise RuntimeError("scrolling needs BlueStacks' ADB setting turned on")
        self._shell(["input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(ms)])

    def _wait_for_user(self):
        """Hold the click while you are using the mouse or keyboard.

        Input newer than the bot's own last click is yours; the bot waits
        until there has been none for idle_seconds.
        """
        told = False
        while True:
            last = win32api.GetLastInputInfo()
            yours = last > self._own_input_at + 300
            if not yours or _idle_ms() >= self.idle_ms:
                return
            if not told:
                print("  (you are using the PC, the bot waits until you stop)", flush=True)
                told = True
            time.sleep(0.25)

    def _mouse_tap(self, x, y):
        """Click Android pixel (x, y), then put the mouse back where it was.

        The click is a real mouse click, so whatever window is on top at that
        spot gets it. If that is not BlueStacks, BlueStacks is brought to the
        front first.
        """
        hwnd = self._render_window()
        top = win32gui.GetAncestor(hwnd, win32con.GA_ROOT)
        sx, sy = self._screen_point(hwnd, x, y)
        if win32gui.IsIconic(top) or win32gui.GetAncestor(win32gui.WindowFromPoint((sx, sy)), win32con.GA_ROOT) != top:
            self._bring_to_front(top)
            sx, sy = self._screen_point(hwnd, x, y)
            if win32gui.GetAncestor(win32gui.WindowFromPoint((sx, sy)), win32con.GA_ROOT) != top:
                print("  ! another window covers BlueStacks here; move it away so the click lands")
        old = win32api.GetCursorPos()
        win32api.SetCursorPos((sx, sy))
        time.sleep(0.05)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)
        time.sleep(0.07)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)
        time.sleep(0.05)
        win32api.SetCursorPos(old)
