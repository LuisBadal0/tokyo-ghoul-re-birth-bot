"""Signed in-app updates for TokyoGhoulBot.exe (modelled on the Haier AC app).

Each GitHub release carries update.json (version, exe file name, SHA-256 and
size), signed in CI with the project's private RSA key as update.json.sig. The
app accepts an update only when:

1. the signature checks out against the public key built into the app,
2. the version is newer than the running one,
3. the downloaded exe matches the signed size and SHA-256, and
4. the downloaded exe passes its own --self-test.

Only then, after you click "Restart to update", a small helper waits for the
app to close, swaps the exe (keeping the old one until the new one is in
place, and putting it back if the swap fails), and starts the new version. On
the next start the app reports how it went and tidies up.

Updates are only offered for the released exe, not when run from source.
"""
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

from . import __version__

REPOSITORY = "LuisBadal0/tokyo-ghoul-re-birth-bot"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
MANIFEST_URL = f"https://github.com/{REPOSITORY}/releases/latest/download/update.json"
SIGNATURE_URL = MANIFEST_URL + ".sig"
EXECUTABLE = "TokyoGhoulBot.exe"
MAX_MANIFEST = 16 * 1024
MAX_SIGNATURE = 4096
MAX_EXE = 400 * 1024 * 1024
CHECK_EVERY_MS = 6 * 60 * 60 * 1000  # also checked 20 s after start
FIRST_CHECK_MS = 20 * 1000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# The matching private key is only the UPDATE_SIGNING_KEY secret in CI;
# packaging/update-signing-key.pub is the same key (tests check they match).
PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAvzbPkOjlrJGSMMXrcmGZ
N6Yfcx4B+hdc+kUsm8ZbZq1Y9gSlPJPtDHVQTVcWXX6+AePtsQE0Hlfee6C2QQhu
50PjcdlJgRWmxjFUCezIGVwQ18tGbCODopxae8HQxEGvhXaGV22+d30lcrEzmRA2
301x1PBXNxBrhea6tqeexekhNukqnVIfqW4v12GBRhZi/IhNvhFnJ8yMiQfn0EpM
83Wi3eIZjcSAyO9Ma2pT6LMHwDDesIqt5hRrWPW3MoE/P7SS8vberbJieh0o94Aa
qmiuCfDgVICfl2G1cY/dr8aqDHqAiwgMogOxk7Od6ifHMv4C+iABGziKKn5E6pxB
8CqLpo6lcuApIwYViQDDXehyb+bgAcEIGZEqfbD8eLAKMH/BYnGEswo4EVp0Of49
tWR+NXCL16d4aoR88UaARZAHRGyhYRd8XjScyK4pLB/Y/LUOLaaHqljz19RJxIhk
McmpexpW5CGIky2h+uzh+/OZJ2w47Vr+bvHjYGnGjSwZAgMBAAE=
-----END PUBLIC KEY-----
"""

VERSION = re.compile(r"^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})$")


class UpdateError(Exception):
    """A reason the update stopped, for the person; the app is unchanged."""


def parse_version(text):
    match = VERSION.match(text) if isinstance(text, str) else None
    if not match:
        raise UpdateError("The update information is not valid.")
    return tuple(int(part) for part in match.groups())


def asset_name(version):
    return f"TokyoGhoulBot-{version}-Windows-x64.exe"


def download_url(tag, name):
    return f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"


def verify_signature(data, signature, public_key=PUBLIC_KEY):
    """RSA-PSS with SHA-256 and a 32-byte salt (what CI's openssl writes)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    try:
        key = serialization.load_pem_public_key(public_key)
        key.verify(signature, data, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
                   hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError):
        raise UpdateError("The update is not signed by Tokyo Ghoul bot. It was not installed.") from None


def read_manifest(data, signature, public_key=PUBLIC_KEY):
    """Verify first, then check every field; nothing unsigned is parsed."""
    verify_signature(data, signature, public_key)
    try:
        manifest = json.loads(data.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise UpdateError("The update information is not valid.") from None
    if not isinstance(manifest, dict) or manifest.get("schema") != 1:
        raise UpdateError("This update needs a newer version of the app. Download it from the releases page.")
    version = manifest.get("version")
    parse_version(version)
    exe = manifest.get("exe")
    if (
        manifest.get("tag") != f"v{version}"
        or not isinstance(exe, dict)
        or exe.get("name") != asset_name(version)
        or not isinstance(exe.get("sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", exe["sha256"])
        or not isinstance(exe.get("size"), int)
        or isinstance(exe.get("size"), bool)
        or not 0 < exe["size"] <= MAX_EXE
    ):
        raise UpdateError("The update information is not valid.")
    tag = manifest["tag"]
    return {"version": version, "tag": tag, "name": exe["name"], "sha256": exe["sha256"], "size": exe["size"],
            "url": download_url(tag, exe["name"]), "notes": f"{RELEASES_PAGE}/tag/{tag}"}


def is_newer(release, current):
    return parse_version(release["version"]) > parse_version(current)


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    """GitHub sends downloads elsewhere; never to a plain http address."""

    def redirect_request(self, request, fp, code, message, headers, url):
        if not url.lower().startswith("https://"):
            raise UpdateError("The update download was redirected to an insecure address.")
        return super().redirect_request(request, fp, code, message, headers, url)


_opener = urllib.request.build_opener(HttpsOnly)


def open_url(url, timeout=30):
    request = urllib.request.Request(url, headers={"User-Agent": "TokyoGhoulBot-Updater"})
    return _opener.open(request, timeout=timeout)


def fetch(url, limit, opener=open_url):
    with opener(url) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("The update information is not valid.")
    return data


def check(current, opener=open_url, public_key=PUBLIC_KEY):
    """The signed release if it is newer than `current`, else None."""
    data = fetch(MANIFEST_URL, MAX_MANIFEST, opener)
    signature = fetch(SIGNATURE_URL, MAX_SIGNATURE, opener)
    release = read_manifest(data, signature, public_key)
    return release if is_newer(release, current) else None


NOT_SIGNED = "The downloaded update does not match its signature. It was not installed."
CUT_OFF = "The update could not be downloaded. Check your internet connection and try again."


def download(release, target, progress=lambda done, total: None, cancelled=lambda: False, opener=open_url):
    """Stream the exe to `target`, enforcing the signed size and SHA-256.
    A connection that fails or ends early is a network problem; a file that
    cannot be written, a disk problem; other contents, an unsigned update."""
    partial = target.with_name(target.name + ".part")
    digest, done = hashlib.sha256(), 0
    try:
        try:
            response = opener(release["url"], timeout=60)
        except OSError:  # no connection, a refused address, an HTTP error
            raise UpdateError(CUT_OFF) from None
        with response, partial.open("wb") as handle:
            while True:
                if cancelled():
                    raise UpdateError("The update was cancelled.")
                try:
                    chunk = response.read(256 * 1024)
                except OSError:  # the connection dropped or timed out
                    raise UpdateError(CUT_OFF) from None
                if not chunk:
                    break
                done += len(chunk)
                if done > release["size"]:
                    raise UpdateError(NOT_SIGNED)
                digest.update(chunk)
                handle.write(chunk)
                progress(done, release["size"])
        if done < release["size"]:  # the server closed the connection early
            raise UpdateError(CUT_OFF)
        if done != release["size"] or digest.hexdigest() != release["sha256"]:
            raise UpdateError(NOT_SIGNED)
        os.replace(partial, target)
        return target
    except OSError:
        raise UpdateError("The update could not be saved on this computer. Check free disk space.") from None
    finally:
        partial.unlink(missing_ok=True)


def fresh_environment(extra=None):
    """This process's environment for starting another exe, without what the
    one-file exe set up for its own Python (_PYI_*, _MEIPASS2). Started with
    those, an exe at the same path takes itself for this app's child and loads
    Python from this app's temporary folder, which is deleted when the app
    exits: "Failed to load Python DLL ... _MEI...\\python313.dll"."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_PYI_", "_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # and tell the new exe to start afresh
    env.update(extra or {})
    return env


def self_test(exe, version, run=subprocess.run):
    """The new exe must start, pass its offline checks and report its version."""
    # The report goes beside the download, not in Temp, which may be cleared.
    updates = updates_folder()
    updates.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=updates, prefix="self-test-") as folder:
        report = Path(folder) / "self-test.json"
        try:
            result = run([str(exe), "--self-test", str(report)], timeout=180, creationflags=NO_WINDOW,
                         env=fresh_environment())
            outcome = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            outcome, result = {}, None
    if not (result is not None and result.returncode == 0 and outcome.get("ok") is True
            and outcome.get("version") == version and outcome.get("updates") is True):
        raise UpdateError("The new version did not pass its checks. Nothing was changed.")


# ---------- swapping the exe ----------

def exe_location(executable=None, frozen=None):
    """The running TokyoGhoulBot.exe, or None when run from source."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if not frozen:
        return None
    exe = Path(executable or sys.executable).resolve()
    return exe if exe.is_file() else None


def updates_folder():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "TokyoGhoulBot" / "updates"


def staged(exe):
    return exe.with_name(exe.name + ".new")


def previous(exe):
    return exe.with_name(exe.name + ".old")


def writable(folder):
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".write-check-"):
            return True
    except OSError:
        return False


# Static ASCII; paths only reach it through environment variables, so spaces
# and accents in folder names are safe. It waits for both processes of the
# one-file exe (its small launcher and the app) to exit, then checks the new
# exe's SHA-256 once more against the signed value (Windows' certutil) right
# before moving anything, so a file changed after the app checked it is never
# put in place.
HELPER = r"""@echo off
setlocal DisableDelayedExpansion
if not defined UPDATE_TRIES set UPDATE_TRIES=15
set /a WAITED=0
:wait
set BUSY=0
tasklist /FI "PID eq %UPDATE_PID%" /NH 2>nul | find " %UPDATE_PID% " >nul && set BUSY=1
if defined UPDATE_PARENT tasklist /FI "PID eq %UPDATE_PARENT%" /NH 2>nul | find " %UPDATE_PARENT% " >nul && set BUSY=1
if "%BUSY%"=="1" (
    if %WAITED% geq 120 goto gave_up
    set /a WAITED+=1
    ping -n 2 127.0.0.1 >nul
    goto wait
)
if not defined UPDATE_SHA256 goto changed
certutil -hashfile "%UPDATE_STAGED%" SHA256 2>nul | findstr /i /x "%UPDATE_SHA256%" >nul
if errorlevel 1 goto changed
if exist "%UPDATE_OLD%" del /f /q "%UPDATE_OLD%" >nul 2>&1
set /a TRIES=0
:swap
move /y "%UPDATE_CURRENT%" "%UPDATE_OLD%" >nul 2>&1
if not errorlevel 1 goto place
if %TRIES% geq %UPDATE_TRIES% goto failed
set /a TRIES+=1
ping -n 2 127.0.0.1 >nul
goto swap
:place
move /y "%UPDATE_STAGED%" "%UPDATE_CURRENT%" >nul 2>&1
if not errorlevel 1 goto done
move /y "%UPDATE_OLD%" "%UPDATE_CURRENT%" >nul 2>&1
if not errorlevel 1 goto failed
rem Neither exe is in place: the app cannot start to say so, so leave a note.
> "%UPDATE_RESULT%" echo {"ok": false, "version": "%UPDATE_VERSION%", "reason": "missing"}
> "%UPDATE_NOTE%" echo The update could not be finished. Rename TokyoGhoulBot.exe.old back to TokyoGhoulBot.exe to get the bot back, then try the update again.
exit /b 1
:changed
del /f /q "%UPDATE_STAGED%" >nul 2>&1
> "%UPDATE_RESULT%" echo {"ok": false, "version": "%UPDATE_VERSION%", "reason": "changed"}
if not "%UPDATE_LAUNCH%"=="0" start "" "%UPDATE_CURRENT%"
exit /b 1
:done
> "%UPDATE_RESULT%" echo {"ok": true, "version": "%UPDATE_VERSION%"}
if not "%UPDATE_LAUNCH%"=="0" start "" "%UPDATE_CURRENT%"
exit /b 0
:failed
> "%UPDATE_RESULT%" echo {"ok": false, "version": "%UPDATE_VERSION%", "reason": "busy"}
if not "%UPDATE_LAUNCH%"=="0" start "" "%UPDATE_CURRENT%"
exit /b 1
:gave_up
> "%UPDATE_RESULT%" echo {"ok": false, "version": "%UPDATE_VERSION%", "reason": "timeout"}
exit /b 1
"""


def note_path(exe):
    """Written next to the exe only if an update left no exe in place."""
    return exe.with_name("UPDATE FAILED - read me.txt")


def launch_helper(exe, version, sha256, folder=None, pid=None, parent=None, popen=subprocess.Popen, extra=None):
    """Start the swap helper; it acts once this app has exited, and only if the
    staged exe still has the signed `sha256`.
    `extra` adds environment settings for tests (UPDATE_LAUNCH=0, UPDATE_TRIES)."""
    folder = folder or updates_folder()
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "apply-update.cmd"
    script.write_text(HELPER.replace("\n", "\r\n"), encoding="ascii", newline="")
    (folder / "result.json").unlink(missing_ok=True)
    if parent is None and getattr(sys, "frozen", False):
        parent = os.getppid()  # the one-file exe's launcher, which also holds the file
    # The helper starts the new exe (or the old one again) after this app exits.
    environment = fresh_environment({
        "UPDATE_PID": str(pid or os.getpid()),
        "UPDATE_CURRENT": str(exe),
        "UPDATE_STAGED": str(staged(exe)),
        "UPDATE_OLD": str(previous(exe)),
        "UPDATE_RESULT": str(folder / "result.json"),
        "UPDATE_NOTE": str(note_path(exe)),
        "UPDATE_VERSION": version,
        "UPDATE_SHA256": sha256,
        **({"UPDATE_PARENT": str(parent)} if parent else {}),
        **(extra or {}),
    })
    flags = NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    comspec = os.environ.get("ComSpec", "cmd.exe")
    return popen([comspec, "/d", "/c", ".\\" + script.name], cwd=str(folder), env=environment,
                 creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def finish(exe, current, folder=None):
    """At start-up: how the last update went (a message, or None), and tidy up."""
    folder = folder or updates_folder()
    result = folder / "result.json"
    message = None
    try:
        outcome = json.loads(result.read_text(encoding="utf-8"))
        if outcome.get("ok") and outcome.get("version") == current:
            message = f"Updated to version {current}."
        elif outcome.get("reason") == "busy":
            message = ("The update could not be installed because the exe was in use. Close every "
                       "Tokyo Ghoul bot window and try again.")
        elif outcome.get("reason") == "changed":
            message = ("The downloaded update changed after it was checked, so it was not installed. "
                       f"The bot is still on version {current}; try the update again.")
        else:
            message = f"The update could not be installed. The bot is still on version {current}."
    except (OSError, ValueError, AttributeError):
        pass
    result.unlink(missing_ok=True)
    if exe is not None:
        for leftover in (previous(exe), staged(exe), note_path(exe)):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                pass
    return message


# ---------- state for the window ----------

class Updater:
    """Update state for the app. Network and disk work runs on a thread;
    `poll()` applies the results on the Tk thread and returns True on a change.

    state: idle, checking, current, available, downloading, verifying, ready, failed
    """

    def __init__(self, current=__version__, exe=None):
        self.current = current
        self.exe = exe_location() if exe is None else exe
        self.state = "idle"
        self.release = None
        self.progress = 0.0
        self.error = None
        self.quiet = False
        self.applied = False
        self.events = queue.Queue()
        self.cancel = threading.Event()

    @property
    def supported(self):
        return self.exe is not None

    @property
    def busy(self):
        return self.state in ("checking", "downloading", "verifying")

    def _run(self, work):
        def target():
            try:
                self.events.put(("done", work()))
            except UpdateError as error:
                self.events.put(("failed", str(error)))
            except Exception:
                self.events.put(("failed", "Could not reach the update service. Check your internet connection."))

        threading.Thread(target=target, name="tg-update", daemon=True).start()

    def check(self, quiet=False):
        if not self.supported or self.busy or self.state == "ready":
            return False
        self.state, self.error, self.quiet = "checking", None, quiet
        self._run(lambda: ("checked", check(self.current)))
        return True

    def install(self):
        """Download, verify and self-test; the swap waits for `apply`."""
        if not self.supported or self.busy or not self.release:
            return False
        if not writable(self.exe.parent):
            self.state = "failed"
            self.error = ("The bot cannot write to its folder. Move TokyoGhoulBot.exe to a folder you own, "
                          "or download the update from the releases page.")
            return False
        release, target = self.release, staged(self.exe)
        self.state, self.error, self.progress = "downloading", None, 0.0
        self.cancel.clear()

        def work():
            download(release, target, lambda done, total: self.events.put(("progress", done / total)),
                     self.cancel.is_set)
            self.events.put(("verifying", None))
            try:
                self_test(target, release["version"])
            except BaseException:
                target.unlink(missing_ok=True)
                raise
            return ("installed", None)

        self._run(work)
        return True

    def apply(self):
        """Hand over to the helper; the caller closes the app straight after."""
        if self.state != "ready" or self.applied or self.release is None:
            return False
        try:
            launch_helper(self.exe, self.release["version"], self.release["sha256"])
        except OSError:
            # The app keeps running on the current version; the button offers a retry.
            self.state = "failed"
            self.error = "The update could not be started on this computer. Nothing was changed."
            return False
        self.applied = True
        return True

    def close(self):
        self.cancel.set()

    def poll(self):
        changed = False
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                return changed
            changed = True
            if kind == "progress":
                self.progress = value
            elif kind == "verifying":
                self.state = "verifying"
            elif kind == "failed":
                quiet = self.state == "checking" and self.quiet
                self.state, self.error = ("idle", None) if quiet else ("failed", value)
            elif kind == "done":
                result, payload = value
                if result == "checked":
                    self.release = payload
                    self.state = "available" if payload else "current"
                elif result == "installed":
                    self.state = "ready"
