"""Notifications show the bot's name and icon, not Windows PowerShell's."""
import base64
import os
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from tgbot import notify, paths
from tgbot.common import NO_WINDOW


class FakeRegistry:
    """Stands in for winreg: records the values written, touches nothing."""
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ = 1

    def __init__(self, fail=False):
        self.values, self.fail = {}, fail

    def CreateKey(self, root, key):
        if self.fail:
            raise PermissionError("access denied")
        self.key = (root, key)
        return mock.MagicMock()

    def SetValueEx(self, handle, name, reserved, kind, value):
        self.values[name] = value


class RegisterAppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.icon_copy = os.path.join(self.tmp.name, "TokyoGhoulBot", "icon.ico")

    def test_registers_name_and_a_lasting_copy_of_the_icon(self):
        reg = FakeRegistry()
        with mock.patch.object(notify, "winreg", reg):
            app_id = notify.register_app(icon_copy=self.icon_copy)
        self.assertEqual(app_id, "TokyoGhoulBot")
        self.assertEqual(reg.key, ("HKCU", r"Software\Classes\AppUserModelId\TokyoGhoulBot"))
        self.assertEqual(reg.values, {"DisplayName": "Tokyo Ghoul Bot", "IconUri": self.icon_copy})
        with open(paths.ICON, "rb") as a, open(self.icon_copy, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_keeps_the_icon_copy_when_the_packed_icon_is_gone(self):
        # The exe's unpacked files can be deleted while it runs (a temp-folder
        # clean-up): the copy made earlier still gives the toast its icon.
        os.makedirs(os.path.dirname(self.icon_copy))
        with open(self.icon_copy, "wb") as f:
            f.write(b"icon")
        reg = FakeRegistry()
        with mock.patch.object(notify, "winreg", reg), mock.patch.object(notify, "log") as log:
            app_id = notify.register_app(icon=os.path.join(self.tmp.name, "gone", "icon.ico"),
                                         icon_copy=self.icon_copy)
        self.assertEqual(app_id, "TokyoGhoulBot")
        self.assertEqual(reg.values["IconUri"], self.icon_copy)
        log.assert_not_called()

    def test_falls_back_to_powershell_when_registry_refuses(self):
        with mock.patch.object(notify, "winreg", FakeRegistry(fail=True)), mock.patch.object(notify, "log"):
            app_id = notify.register_app(icon_copy=self.icon_copy)
        self.assertEqual(app_id, notify.FALLBACK_APP_ID)

    def test_toast_is_sent_as_the_registered_app(self):
        with mock.patch.object(notify, "register_app", return_value="TokyoGhoulBot"), \
                mock.patch.object(notify, "run_hidden", return_value=b"shown") as run:
            self.assertTrue(notify.notify("Title", "Text"))
        script = run.call_args.args[0][-1]
        self.assertIn("CreateToastNotifier('TokyoGhoulBot')", script)
        self.assertNotIn("powershell.exe", script)


class QuotesInTheTextTest(unittest.TestCase):
    """Text from an error (a BlueStacks instance's name, a folder) can hold
    any quote. PowerShell ends a '...' string at ' and also at the curly
    quotes, so the toast must still show the text, and none of it may be read
    as PowerShell."""
    TITLE = "Tokyo Ghoul bot crashed"
    TEXT = "RuntimeError: No 'Ana’s ‘game’' window found ‚‛ {app} $env:PATH"

    def script(self):
        with mock.patch.object(notify, "register_app", return_value="TokyoGhoulBot"), \
                mock.patch.object(notify, "run_hidden", return_value=b"shown") as run:
            self.assertTrue(notify.notify(self.TITLE, self.TEXT))
        return run.call_args.args[0][-1]

    def test_the_text_reaches_the_toast_unchanged(self):
        script = self.script()
        for quote in "‘’‚‛":
            self.assertNotIn(quote, script)
        encoded = re.search(r"FromBase64String\('([A-Za-z0-9+/=]*)'\)", script)
        self.assertIsNotNone(encoded, "the toast's XML is not passed as base64")
        self.assertEqual(base64.b64decode(encoded.group(1)).decode("utf-8"), notify.toast_xml(self.TITLE, self.TEXT))
        self.assertIn("CreateToastNotifier('TokyoGhoulBot')", script)

    def test_powershell_reads_the_script_as_written(self):
        # Windows PowerShell only parses the script here: nothing runs, no toast shows.
        parse = ("$t = $null; $e = $null; "
                 "$ast = [System.Management.Automation.Language.Parser]::ParseInput($env:TG_TOAST_SCRIPT, [ref]$t, [ref]$e); "
                 "'errors=' + $e.Count; "
                 "$ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.CommandAst] }, $true) | "
                 "ForEach-Object { 'command=' + $_.GetCommandName() }")
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", parse],
                             env=dict(os.environ, TG_TOAST_SCRIPT=self.script()), capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, timeout=60, creationflags=NO_WINDOW).stdout.split()
        self.assertIn("errors=0", out)
        self.assertEqual([line for line in out if line.startswith("command=")], ["command=New-Object"] * 2)


if __name__ == "__main__":
    unittest.main()
