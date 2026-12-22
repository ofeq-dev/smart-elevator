"""The ESP32 boot script (firmware/main.py), tested on the PC with a fake `network` module.

`connect` and `start` take everything board-specific as arguments; `main` only imports the
real modules and calls `start`.
"""
import contextlib
import importlib.util
import io
import os
import unittest

from tests.test_micropython import problems_in

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MAIN = os.path.join(ROOT, "firmware", "main.py")
EXAMPLE = os.path.join(ROOT, "firmware", "wifi_secrets.example.py")


def load_main():
    spec = importlib.util.spec_from_file_location("firmware_main", MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeWLAN:
    PM_NONE = 0
    PM_PERFORMANCE = 1

    def __init__(self, polls_until_connected=0, already=False):
        self.calls = []
        self.connected = already
        self.polls_left = polls_until_connected
        self.connect_called = False

    def active(self, on):
        self.calls.append(("active", on))

    def config(self, **kwargs):
        self.calls.append(("config", kwargs))

    def connect(self, ssid, password):
        self.calls.append(("connect", ssid, password))
        self.connect_called = True

    def isconnected(self):
        if self.connected:
            return True
        if self.connect_called and self.polls_left <= 0:
            self.connected = True
            return True
        if self.connect_called:
            self.polls_left -= 1
        return False

    def ifconfig(self):
        return ("192.168.1.42", "255.255.255.0", "192.168.1.1", "8.8.8.8")


class OldFakeWLAN(FakeWLAN):
    """Firmware older than MicroPython 1.20 has no PM_NONE constant."""
    PM_NONE = None


class FakeNetwork:
    STA_IF = 0
    AP_IF = 1

    def __init__(self, wlan):
        self.wlan = wlan
        self.interfaces = []

    def WLAN(self, interface):
        self.interfaces.append(interface)
        return self.wlan


class Sleeps:
    def __init__(self):
        self.seconds = []

    def __call__(self, s):
        self.seconds.append(s)


class PortabilityTest(unittest.TestCase):
    def test_main_uses_only_what_micropython_has(self):
        with open(MAIN, encoding="utf-8") as f:
            found = problems_in(f.read(), "firmware/main.py",
                                extra_allowed={"time", "network", "server", "wifi_secrets"})
        self.assertEqual(found, [], "\n".join(found))

    def test_importing_main_on_the_pc_does_not_start_anything(self):
        module = load_main()  # no `network` module on the PC: must not be imported at load
        for name in ("connect", "start", "main"):
            self.assertTrue(callable(getattr(module, name)), name)
        self.assertEqual(module.PORT, 3333)


class ConnectTest(unittest.TestCase):
    def test_joins_as_a_station_with_power_saving_off_before_connecting(self):
        wlan = FakeWLAN()
        net = FakeNetwork(wlan)
        ip = load_main().connect(net, "lab", "pw", sleep=Sleeps())
        self.assertEqual(ip, "192.168.1.42")
        self.assertEqual(net.interfaces, [FakeNetwork.STA_IF])
        self.assertEqual(wlan.calls, [("active", True), ("config", {"pm": FakeWLAN.PM_NONE}),
                                      ("connect", "lab", "pw")])

    def test_uses_zero_when_the_firmware_has_no_pm_none_constant(self):
        wlan = OldFakeWLAN()
        load_main().connect(FakeNetwork(wlan), "lab", "pw", sleep=Sleeps())
        self.assertIn(("config", {"pm": 0}), wlan.calls)

    def test_already_connected_skips_connect_but_still_turns_power_saving_off(self):
        wlan = FakeWLAN(already=True)
        sleeps = Sleeps()
        ip = load_main().connect(FakeNetwork(wlan), "lab", "pw", sleep=sleeps)
        self.assertEqual(ip, "192.168.1.42")
        self.assertEqual(wlan.calls, [("active", True), ("config", {"pm": FakeWLAN.PM_NONE})])
        self.assertEqual(sleeps.seconds, [])

    def test_polls_every_quarter_second_until_connected(self):
        wlan = FakeWLAN(polls_until_connected=3)
        sleeps = Sleeps()
        ip = load_main().connect(FakeNetwork(wlan), "lab", "pw", sleep=sleeps)
        self.assertEqual(ip, "192.168.1.42")
        self.assertEqual(sleeps.seconds, [0.25, 0.25, 0.25])

    def test_gives_up_after_the_timeout_naming_the_network(self):
        wlan = FakeWLAN(polls_until_connected=10 ** 6)
        sleeps = Sleeps()
        with self.assertRaises(OSError) as caught:
            load_main().connect(FakeNetwork(wlan), "lab-wifi", "pw", timeout_s=2, sleep=sleeps)
        self.assertIn("lab-wifi", str(caught.exception))
        self.assertEqual(sleeps.seconds, [0.25] * 8)

    def test_default_timeout_is_twenty_seconds(self):
        wlan = FakeWLAN(polls_until_connected=10 ** 6)
        sleeps = Sleeps()
        with self.assertRaises(OSError):
            load_main().connect(FakeNetwork(wlan), "lab", "pw", sleep=sleeps)
        self.assertEqual(len(sleeps.seconds), 80)


class FakeSecrets:
    WIFI_SSID = "lab"
    WIFI_PASSWORD = "hunter2"


class FakeServer:
    def __init__(self):
        self.calls = []

    def listen(self, host, port):
        self.calls.append(("listen", host, port))
        return "SOCK"

    def serve_forever(self, sock, make_allocator):
        self.calls.append(("serve_forever", sock, make_allocator))


class StartTest(unittest.TestCase):
    def run_start(self, wlan):
        server = FakeServer()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            load_main().start(FakeNetwork(wlan), FakeSecrets, server, dict, sleep=Sleeps())
        return server, out.getvalue()

    def test_connects_prints_the_address_then_serves_on_port_3333(self):
        wlan = FakeWLAN(polls_until_connected=1)
        server, printed = self.run_start(wlan)
        self.assertIn(("connect", "lab", "hunter2"), wlan.calls)
        self.assertEqual(server.calls, [("listen", "0.0.0.0", 3333),
                                        ("serve_forever", "SOCK", dict)])
        self.assertIn("192.168.1.42:3333", printed)

    def test_never_prints_the_password(self):
        _, printed = self.run_start(FakeWLAN())
        self.assertNotIn("hunter2", printed)

    def test_does_not_serve_when_wifi_fails(self):
        server = FakeServer()
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(OSError):
                load_main().start(FakeNetwork(FakeWLAN(polls_until_connected=10 ** 6)),
                                  FakeSecrets, server, dict, sleep=Sleeps())
        self.assertEqual(server.calls, [])


class SecretsTest(unittest.TestCase):
    def test_example_defines_both_names(self):
        names = {}
        with open(EXAMPLE, encoding="utf-8") as f:
            exec(f.read(), names)
        self.assertIsInstance(names["WIFI_SSID"], str)
        self.assertIsInstance(names["WIFI_PASSWORD"], str)

    def test_real_secrets_are_git_ignored(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            ignored = f.read().split()
        self.assertIn("firmware/wifi_secrets.py", ignored)


if __name__ == "__main__":
    unittest.main()
