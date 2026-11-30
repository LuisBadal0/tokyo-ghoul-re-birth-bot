"""Windows notifications: tell you when the bot stops without you.

Shown through Windows PowerShell's toast support, so nothing extra has to be
installed. A notification never stops the bot: if it cannot be shown, the
reason is logged and the bot carries on (for example, with the shutdown).
"""
import re
from xml.sax.saxutils import escape

from .common import log, run_hidden

# Windows only shows toasts from registered apps; Windows PowerShell is one.
APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('{xml}')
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


def notify(title, message):
    """Show a Windows notification. Returns True if Windows accepted it."""
    # The XML goes inside a single-quoted PowerShell string: double any '.
    # Characters XML cannot hold (e.g. from an error message) would break it.
    title, message = (re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s) for s in (title, message))
    xml = toast_xml(title, message).replace("'", "''")
    # The app id first: the message itself could contain the text "{app}".
    script = SCRIPT.replace("{app}", APP_ID).replace("{xml}", xml)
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
    "stuck": ("Tokyo Ghoul bot stopped",
              "Stuck on a screen it does not know, or one where tapping does nothing. "
              "The screen is saved in unknown/."),
    "no_wards": ("Tokyo Ghoul bot stopped", "None of the queued wards has an active incident: nothing was played."),
    "wards_changed": ("Tokyo Ghoul bot stopped",
                      "The game's wards seem to have changed: none of the queued wards was played. "
                      "The screens are saved in unknown/."),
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
