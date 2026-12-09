"""The in-app updater: signed manifest, download checks, helper and clean-up.
Offline: a throwaway key signs test manifests; nothing is downloaded."""
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from tgbot import __version__, updater

ROOT = Path(__file__).resolve().parents[1]
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def sign(data, key=KEY):
    # Same scheme as CI's: openssl dgst -sha256 -sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:32
    return key.sign(data, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32), hashes.SHA256())


def manifest(version="9.9.9", payload=b"new exe", **changes):
    data = {"schema": 1, "version": version, "tag": f"v{version}",
            "exe": {"name": updater.asset_name(version), "sha256": hashlib.sha256(payload).hexdigest(),
                    "size": len(payload)}}
    data.update(changes)
    return json.dumps(data).encode()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def opener_for(files):
    return lambda url, timeout=30: Response(files[url])


class ManifestTests(unittest.TestCase):
    def test_signed_manifest_is_read(self):
        data = manifest()
        release = updater.read_manifest(data, sign(data), PUBLIC)
        self.assertEqual(release["version"], "9.9.9")
        self.assertEqual(release["url"], updater.download_url("v9.9.9", "TokyoGhoulBot-9.9.9-Windows-x64.exe"))

    def test_tampered_manifest_is_refused(self):
        data = manifest()
        with self.assertRaises(updater.UpdateError):
            updater.read_manifest(data.replace(b"9.9.9", b"9.9.8"), sign(data), PUBLIC)

    def test_other_key_is_refused(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        data = manifest()
        with self.assertRaises(updater.UpdateError):
            updater.read_manifest(data, sign(data, other), PUBLIC)

    def test_bad_fields_are_refused(self):
        for data in (manifest(tag="v1.0.0"), manifest(schema=2), manifest(version="1.0"),
                     manifest(exe={"name": "evil.exe", "sha256": "0" * 64, "size": 1})):
            with self.subTest(data=data), self.assertRaises(updater.UpdateError):
                updater.read_manifest(data, sign(data), PUBLIC)

    def test_check_offers_only_newer_versions(self):
        for version, offered in (("9.9.9", True), (__version__, False), ("0.0.1", False)):
            data = manifest(version)
            files = {updater.MANIFEST_URL: data, updater.SIGNATURE_URL: sign(data)}
            release = updater.check(__version__, opener_for(files), PUBLIC)
            self.assertEqual(release is not None, offered, version)

    def test_built_in_key_matches_the_committed_one(self):
        committed = (ROOT / "packaging" / "update-signing-key.pub").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(updater.PUBLIC_KEY.strip(), committed.strip())


class DownloadTests(unittest.TestCase):
    def release(self, payload):
        data = manifest(payload=payload)
        return updater.read_manifest(data, sign(data), PUBLIC)

    def test_matching_download_is_kept(self):
        release = self.release(b"new exe")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "TokyoGhoulBot.exe.new"
            updater.download(release, target, opener=opener_for({release["url"]: b"new exe"}))
            self.assertEqual(target.read_bytes(), b"new exe")

    def test_changed_download_is_thrown_away(self):
        release = self.release(b"new exe")
        for served in (b"NEW EXE", b"new exe plus more", b"new"):
            with tempfile.TemporaryDirectory() as folder, self.subTest(served=served):
                target = Path(folder) / "TokyoGhoulBot.exe.new"
                with self.assertRaises(updater.UpdateError):
                    updater.download(release, target, opener=opener_for({release["url"]: served}))
                self.assertEqual(list(Path(folder).iterdir()), [])


class Dropping(Response):
    """A download whose connection fails after the first chunk."""

    def __init__(self, data, error):
        super().__init__(data)
        self.error, self.reads = error, 0

    def read(self, size=-1):
        self.reads += 1
        if self.reads > 1:
            raise self.error
        return super().read(min(size, 3))


class DownloadProblemTests(unittest.TestCase):
    """Each way a download can fail says what went wrong, and leaves nothing behind."""
    NETWORK = "Check your internet connection"

    def download(self, payload, opener, folder=None):
        data = manifest(payload=payload)
        release = updater.read_manifest(data, sign(data), PUBLIC)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(folder or tmp) / "TokyoGhoulBot.exe.new"
            with self.assertRaises(updater.UpdateError) as failed:
                updater.download(release, target, opener=opener)
            self.assertEqual(list(Path(tmp).iterdir()), [])
        return str(failed.exception)

    def test_no_connection_is_a_network_problem(self):
        import urllib.error

        def offline(url, timeout=30):
            raise urllib.error.URLError("getaddrinfo failed")
        message = self.download(b"new exe", offline)
        self.assertIn(self.NETWORK, message)
        self.assertNotIn("disk", message)

    def test_a_connection_lost_half_way_is_a_network_problem(self):
        for error in (TimeoutError("The read operation timed out"), ConnectionResetError(10054, "reset")):
            with self.subTest(error=error):
                message = self.download(b"new exe", lambda url, timeout=30: Dropping(b"new exe", error))
                self.assertIn(self.NETWORK, message)
                self.assertNotIn("disk", message)

    def test_a_download_that_ends_early_is_not_called_unsigned(self):
        # The server closed the connection before the signed size arrived.
        message = self.download(b"new exe", opener_for({updater.download_url("v9.9.9",
                                                                             updater.asset_name("9.9.9")): b"new"}))
        self.assertIn(self.NETWORK, message)
        self.assertNotIn("signature", message)

    def test_a_download_with_other_contents_is_refused_as_unsigned(self):
        url = updater.download_url("v9.9.9", updater.asset_name("9.9.9"))
        for served in (b"NEW EXE", b"new exe plus more"):
            with self.subTest(served=served):
                self.assertIn("does not match its signature", self.download(b"new exe", opener_for({url: served})))

    def test_a_file_that_cannot_be_written_is_a_disk_problem(self):
        url = updater.download_url("v9.9.9", updater.asset_name("9.9.9"))
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no such folder"
            message = self.download(b"new exe", opener_for({url: b"new exe"}), folder=missing)
        self.assertIn("could not be saved on this computer", message)


class SwapTests(unittest.TestCase):
    def test_helper_is_plain_ascii(self):
        updater.HELPER.encode("ascii")

    def test_finish_reports_and_tidies_up(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            exe = folder / "TokyoGhoulBot.exe"
            exe.write_bytes(b"x")
            updater.previous(exe).write_bytes(b"old")
            (folder / "result.json").write_text(json.dumps({"ok": True, "version": __version__}))
            self.assertEqual(updater.finish(exe, __version__, folder), f"Updated to version {__version__}.")
            self.assertFalse(updater.previous(exe).exists())
            self.assertFalse((folder / "result.json").exists())
            self.assertIsNone(updater.finish(exe, __version__, folder))

    def run_helper(self, folder, served, signed):
        """Run the real helper on dummy files; the 'app' has already exited."""
        exe = folder / "TokyoGhoulBot.exe"
        exe.write_bytes(b"old version")
        updater.staged(exe).write_bytes(served)
        gone = subprocess.Popen([sys.executable, "-c", "pass"])  # stands in for the closed app
        gone.wait()
        helper = updater.launch_helper(exe, "9.9.9", hashlib.sha256(signed).hexdigest(), folder=folder,
                                       pid=gone.pid, parent=0, extra={"UPDATE_LAUNCH": "0", "UPDATE_TRIES": "1"})
        helper.wait(60)
        return exe, json.loads((folder / "result.json").read_text())

    @unittest.skipUnless(sys.platform == "win32", "the helper is a Windows batch file")
    def test_helper_swaps_in_the_checked_exe(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, result = self.run_helper(Path(folder), b"new version", b"new version")
            self.assertEqual(result, {"ok": True, "version": "9.9.9"})
            self.assertEqual(exe.read_bytes(), b"new version")

    @unittest.skipUnless(sys.platform == "win32", "the helper is a Windows batch file")
    def test_helper_refuses_an_exe_changed_after_the_check(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, result = self.run_helper(Path(folder), b"swapped by malware", b"new version")
            self.assertEqual(result["reason"], "changed")
            self.assertEqual(exe.read_bytes(), b"old version")
            self.assertFalse(updater.staged(exe).exists())
            self.assertIn("changed after it was checked", updater.finish(exe, __version__, Path(folder)))

    def test_restarted_exe_does_not_inherit_the_old_exes_bundle(self):
        """A one-file exe sets these for its own child process. Passed on to the
        swapped-in exe (same path), it would load Python from the old exe's
        temporary folder, which is gone by then: "Failed to load Python DLL"."""
        frozen = {"_PYI_APPLICATION_HOME_DIR": r"C:\Temp\_MEI000008682",
                  "_PYI_ARCHIVE_FILE": r"C:\Bot\TokyoGhoulBot.exe",
                  "_PYI_PARENT_PROCESS_LEVEL": "1", "_MEIPASS2": r"C:\Temp\_MEI000008682",
                  "PATH": r"C:\Windows"}
        started = {}
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(updater.os.environ, frozen):
            updater.launch_helper(Path(folder) / "TokyoGhoulBot.exe", "9.9.9", "0" * 64, folder=Path(folder),
                                  pid=1, parent=0, popen=lambda *a, **kw: started.update(kw))
        self.assertFalse([k for k in started["env"] if k.upper().startswith(("_PYI_", "_MEIPASS"))])
        self.assertEqual(started["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertEqual(started["env"]["PATH"], r"C:\Windows")

    def test_new_exe_self_test_does_not_inherit_the_old_exes_bundle(self):
        seen = {}

        def run(cmd, **kw):
            seen.update(kw)
            Path(cmd[2]).write_text(json.dumps({"ok": True, "version": "9.9.9", "updates": True}))
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.dict(updater.os.environ, {"_PYI_APPLICATION_HOME_DIR": r"C:\Temp\_MEI1"}):
            updater.self_test(Path("TokyoGhoulBot.exe.new"), "9.9.9", run=run)
        self.assertNotIn("_PYI_APPLICATION_HOME_DIR", seen["env"])

    def test_new_exe_self_test_reports_in_the_updates_folder_not_temp(self):
        # Clearing the Temp folder during an update must not lose the report.
        seen = {}

        def run(cmd, **kw):
            seen["report"] = Path(cmd[2])
            Path(cmd[2]).write_text(json.dumps({"ok": True, "version": "9.9.9", "updates": True}))
            return subprocess.CompletedProcess(cmd, 0)

        with tempfile.TemporaryDirectory() as folder:
            updates = Path(folder) / "TokyoGhoulBot" / "updates"
            with mock.patch.object(updater, "updates_folder", return_value=updates):
                updater.self_test(Path("TokyoGhoulBot.exe.new"), "9.9.9", run=run)
            self.assertEqual(seen["report"].parent.parent, updates)
            self.assertEqual(list(updates.iterdir()), [])  # the report is cleaned up

    def test_failed_helper_start_keeps_the_app_usable(self):
        u = updater.Updater(exe=Path("TokyoGhoulBot.exe"))
        u.state, u.release = "ready", {"version": "9.9.9", "sha256": "0" * 64}
        with mock.patch.object(updater, "launch_helper", side_effect=OSError("disk full")):
            self.assertFalse(u.apply())
        self.assertEqual(u.state, "failed")
        self.assertFalse(u.applied)

    def test_not_offered_when_run_from_source(self):
        self.assertIsNone(updater.exe_location(frozen=False))
        self.assertFalse(updater.Updater(exe=None).check())


if __name__ == "__main__":
    unittest.main()
