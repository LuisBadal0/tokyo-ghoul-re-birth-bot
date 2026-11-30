"""Notifications show the bot's name and icon, not Windows PowerShell's."""
import os
import tempfile
import unittest
from unittest import mock

from tgbot import notify, paths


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


if __name__ == "__main__":
    unittest.main()
