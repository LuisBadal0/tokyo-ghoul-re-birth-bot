"""With two BlueStacks open, the bot uses the one the game is open in.

A BlueStacks opened while another holds port 5555 gets the next free port,
which bluestacks.conf records as the instance's `status.adb_port`. Offline:
adb is a fake that answers like two running instances, and nothing is tapped.
"""
import struct
import unittest
from unittest import mock

from tgbot import device

CONF = """\
bst.enable_adb_access="1"
bst.instance.Pie64.adb_port="5555"
bst.instance.Pie64.display_name="BlueStacks App Player 3"
bst.instance.Pie64.status.adb_port="5555"
bst.instance.Tiramisu64.adb_port="5555"
bst.instance.Tiramisu64.display_name="BlueStacks App Player 2"
bst.instance.Tiramisu64.status.adb_port="5556"
"""

FOCUS = "  mCurrentFocus=Window{1 u0 %s/com.example.MainActivity}\n"
OTHER_GAME = "com.example.othergame"
GAME = "com.tgrebirth.revival"


class FakeAdb:
    """Two instances: `apps` maps each adb address to the app on its screen
    (None: no app open) and its screenshot size."""

    def __init__(self, apps, listed=("127.0.0.1:5555", "emulator-5554")):
        self.apps = apps
        self.listed = list(listed)
        self.connected = []

    def __call__(self, cmd, timeout=20):
        args = cmd[1:]
        serial = None
        if args[0] == "-s":
            serial, args = args[1], args[2:]
        if args[0] == "connect":
            if args[1] in self.apps and args[1] not in self.listed:
                self.listed.append(args[1])
            self.connected.append(args[1])
            return b"connected"
        if args[0] == "devices":
            return ("List of devices attached\n"
                    + "".join(f"{s}\tdevice\n" for s in self.listed)).encode()
        app, size = self.apps[serial]
        if args[:2] == ["shell", "dumpsys window | grep mCurrentFocus"]:
            return (FOCUS % app).encode() if app else b""
        if args[:2] == ["shell", "pidof"]:
            return b"1234\n" if app == args[2] else b""
        if args[:2] == ["shell", "echo"]:
            return b"ok\n"
        if args[:2] == ["exec-out", "screencap"]:
            w, h = size  # a blank picture in screencap's raw format
            return struct.pack("<3I", w, h, 1) + bytes(w * h * 4)
        raise AssertionError(f"unexpected adb call {cmd}")


def open_device(apps, serial=None, conf=CONF):
    fake = FakeAdb(apps)
    with mock.patch.object(device, "find_adb", return_value="adb"), \
            mock.patch.object(device, "run_hidden", fake), \
            mock.patch.object(device, "bluestacks_instances",
                              return_value=device.read_instances(conf)), \
            mock.patch("builtins.print"):
        return device.Device(serial), fake


# 127.0.0.1:5555 and emulator-5554 are the same instance (App Player 3).
SECOND_HAS_GAME = {
    "127.0.0.1:5555": (OTHER_GAME, (1920, 1080)),
    "emulator-5554": (OTHER_GAME, (1920, 1080)),
    "127.0.0.1:5556": (GAME, (1080, 1920)),
}


class PickBlueStacksTests(unittest.TestCase):
    def test_reads_the_port_each_instance_runs_on_now(self):
        self.assertEqual(device.read_instances(CONF),
                         {5555: "BlueStacks App Player 3", 5556: "BlueStacks App Player 2"})

    def test_uses_the_instance_with_the_game_not_the_first_one(self):
        dev, fake = open_device(SECOND_HAS_GAME)
        self.assertEqual(dev.serial, "127.0.0.1:5556")
        self.assertEqual((dev.width, dev.height), (1080, 1920))
        self.assertIn("127.0.0.1:5556", fake.connected)

    def test_mouse_taps_go_to_that_instance_window(self):
        dev, _ = open_device(SECOND_HAS_GAME)
        self.assertEqual(dev.window_title, "BlueStacks App Player 2")
        self.assertTrue(dev.exact_title)

    def test_game_running_behind_another_app_still_wins_over_no_game(self):
        apps = dict(SECOND_HAS_GAME)
        apps["127.0.0.1:5556"] = ("com.android.launcher", (1080, 1920))
        with mock.patch.object(device.Device, "_game_state",
                               lambda self, s: 1 if s == "127.0.0.1:5556" else 0):
            dev, _ = open_device(apps)
        self.assertEqual(dev.serial, "127.0.0.1:5556")

    def test_one_instance_with_the_game_at_5555_works_as_before(self):
        dev, _ = open_device({"127.0.0.1:5555": (GAME, (1080, 1920)),
                              "emulator-5554": (GAME, (1080, 1920))},
                             conf='bst.instance.Pie64.status.adb_port="5555"\n')
        self.assertEqual(dev.serial, "127.0.0.1:5555")

    def test_no_game_anywhere_falls_back_to_5555(self):
        apps = {"127.0.0.1:5555": (None, (1080, 1920)),
                "emulator-5554": (None, (1080, 1920)),
                "127.0.0.1:5556": (None, (1080, 1920))}
        dev, _ = open_device(apps)
        self.assertEqual(dev.serial, "127.0.0.1:5555")

    def test_an_address_given_with_device_is_used_as_is(self):
        # 5555 is the other instance, in landscape: the size check stops it.
        with self.assertRaisesRegex(SystemExit, "It is 1920x1080"):
            open_device(SECOND_HAS_GAME, serial="127.0.0.1:5555")

    def test_reconnect_falls_back_to_the_instance_with_the_game(self):
        dev, fake = open_device(SECOND_HAS_GAME)
        fake.listed = ["127.0.0.1:5555", "emulator-5554", "127.0.0.1:5556"]
        dev.preferred = "127.0.0.1:9999"  # dropped and not coming back
        with mock.patch.object(device, "run_hidden", fake):
            self.assertTrue(dev.reconnect())
        self.assertEqual(dev.serial, "127.0.0.1:5556")


if __name__ == "__main__":
    unittest.main()
