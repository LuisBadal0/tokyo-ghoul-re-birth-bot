"""Windows notifications: tell you when the bot stops without you.

Shown through Windows PowerShell's toast support, so nothing extra has to be
installed, but under the bot's own name and icon. A notification never stops
the bot: if it cannot be shown, the reason is logged and the bot carries on
(for example, with the shutdown).
"""
import base64
import os
import re
import shutil
import winreg
from xml.sax.saxutils import escape

from . import paths
from .common import log, run_hidden

# Windows only shows toasts from registered apps. An app id with a DisplayName
# and IconUri under HKCU is enough: no installer or Start-menu shortcut.
APP_ID = "TokyoGhoulBot"
APP_NAME = "Tokyo Ghoul Bot"
REGISTRY_KEY = rf"Software\Classes\AppUserModelId\{APP_ID}"
# Windows reads the icon when it shows the toast, after the exe may have
# exited and deleted its packed copy, so the icon is copied somewhere that stays.
ICON_COPY = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TokyoGhoulBot", "icon.ico")
# If that cannot be registered: Windows PowerShell, which is always registered.
FALLBACK_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{xml}')))
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{app}').Show($toast)
"""


def toast_xml(title, message):
    # "reminder" keeps the notification on screen until you dismiss it.
    return ('<toast scenario="reminder"><visual><binding template="ToastGeneric">'
            f'<text>{escape(title)}</text><text>{escape(message)}</text>'
            '</binding></visual>'
            '<actions><action content="Dismiss" arguments="dismiss" activationType="system"/></actions>'
            '<audio silent="true"/></toast>')


def register_app(icon=paths.ICON, icon_copy=ICON_COPY, key=REGISTRY_KEY):
    """Give notifications the bot's name and icon. Returns the app id to use."""
    try:
        os.makedirs(os.path.dirname(icon_copy), exist_ok=True)
        # The packed icon can be gone (its unpacked files deleted while the
        # exe runs): a copy made earlier still does.
        if os.path.exists(icon) or not os.path.exists(icon_copy):
            shutil.copyfile(icon, icon_copy)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, icon_copy)
        return APP_ID
    except OSError as e:
        log(f"Notifications will show as Windows PowerShell ({e}).")
        return FALLBACK_APP_ID


def notify(title, message):
    """Show a Windows notification. Returns True if Windows accepted it."""
    # Characters XML cannot hold (e.g. from an error message) would break it.
    title, message = (re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s) for s in (title, message))
    # The XML goes into the script as base64: the text can hold ' and the
    # curly quotes, which also end a PowerShell '...' string, and none of it
    # may be read as PowerShell.
    xml = base64.b64encode(toast_xml(title, message).encode("utf-8")).decode("ascii")
    # The app id first: the message itself could contain the text "{app}".
    script = SCRIPT.replace("{app}", register_app()).replace("{xml}", xml)
    try:
        out = run_hidden(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-Command", script + "; 'shown'"], timeout=30)
        if b"shown" in out:
            return True
        log("Could not show the Windows notification.")
    except Exception as e:
        log(f"Could not show the Windows notification ({e}).")
    return False


# Why the bot stopped -> (notification title, text). "quit" and "test" are
# you stopping it, so they get no notification.
MESSAGES = {
    "runs": ("Tokyo Ghoul bot finished", "Every quest in the queue is done."),
    "story_done": ("Tokyo Ghoul bot finished", "The story is caught up."),
    "time_limit": ("Tokyo Ghoul bot finished", "It played as long as Human-like behaviour allows."),
    "scan_done": ("Tokyo Ghoul bot finished", "The ward scan is done. The log says what changed."),
    "stuck": ("Tokyo Ghoul bot stopped",
              "Stuck on a screen it does not know, or one where tapping does nothing. "
              "The screen is saved in unknown/."),
    "no_wards": ("Tokyo Ghoul bot stopped", "None of the queued wards has an active incident: nothing was played."),
    "wards_changed": ("Tokyo Ghoul bot stopped",
                      "The game's wards seem to have changed: none of the queued wards was played. "
                      "The screens are saved in unknown/."),
    "no_souls": ("Tokyo Ghoul bot finished",
                 "Fewer than 5 souls left for the x5 Soul Bonus (see the log for any souls bought)."),
    "no_strike_ward": ("Tokyo Ghoul bot stopped",
                       "No Strike ward has an ATK bonus, or the event is over."),
    "no_raid_souls": ("Tokyo Ghoul bot finished", "No souls left for a raid (see the log for any souls bought)."),
    "no_raid": ("Tokyo Ghoul bot stopped", "The Raid list has no target, or the Territory Battle is over."),
    "setup_error": ("Tokyo Ghoul bot could not start", "Check that BlueStacks is open with the game."),
    "error": ("Tokyo Ghoul bot stopped", "The emulator stopped answering."),
    "stop_rule": ("Tokyo Ghoul bot stopped", "A stop rule was hit. The screen is saved in unknown/."),
    "crash": ("Tokyo Ghoul bot crashed", "It stopped because of an error. See the activity log."),
}


def notify_stop(reason, detail="", shutdown_delay=None):
    """Notification for a stop you did not ask for (reason as in MESSAGES)."""
    title, text = MESSAGES.get(reason, ("Tokyo Ghoul bot stopped", f"Reason: {reason}."))
    if detail:
        text += f"\n{detail}"
    if shutdown_delay is not None:
        text += f"\nThe PC shuts down in {shutdown_delay} s. To cancel: Keep PC on in the app, or run shutdown /a"
    return notify(title, text)
