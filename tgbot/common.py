"""Small things every part of the bot uses."""
import subprocess
import time

# Start helper programs (adb, shutdown) without a console window. The bot runs
# without a console when started from the app, and then Windows would open a
# new console window, and take focus, for every adb call.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_hidden(cmd, timeout=20):
    """Run a command with no window; return its stdout bytes."""
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=timeout, creationflags=NO_WINDOW).stdout


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Finished(Exception):
    """The run is over; `reason` says why ("runs", "story_done", ...)."""

    def __init__(self, reason, message=""):
        super().__init__(message)
        self.reason = reason


def shutdown_pc(delay=60):
    """Ask Windows to shut down in `delay` seconds; `shutdown /a` cancels.
    Returns True if Windows accepted it. The app follows the log line."""
    try:
        done = subprocess.run(["shutdown", "/s", "/t", str(delay), "/c",
                               "Tokyo Ghoul bot stopped. Run 'shutdown /a' to cancel."],
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=20,
                              creationflags=NO_WINDOW)
        if done.returncode == 0:
            log(f"Shutting the PC down in {delay} seconds. To cancel, run:  shutdown /a")
            return True
        log(f"Windows refused to shut down (exit code {done.returncode}).")
    except Exception as e:
        log(f"Could not ask Windows to shut down ({e}).")
    return False


def cancel_shutdown():
    """Cancel a shutdown scheduled by shutdown_pc. True if one was cancelled."""
    try:
        return subprocess.run(["shutdown", "/a"], capture_output=True, stdin=subprocess.DEVNULL,
                              timeout=20, creationflags=NO_WINDOW).returncode == 0
    except Exception:
        return False
