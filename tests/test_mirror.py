import subprocess
import unittest

from realink.engine.bus import EngineError
from realink.engine.mirror import App, Mirror, parse_apps


class Runner:
    def __init__(self, outputs):
        self.outputs, self.calls = outputs, []

    def __call__(self, args, **kwargs):
        self.calls.append((args[1:], kwargs.get("input")))
        key = next(k for k in self.outputs if k in args)
        return subprocess.CompletedProcess(args, 0, self.outputs[key], "")


def mirror(**outputs):
    run = Runner(outputs)
    return Mirror("/opt/s", run=run), run


class MirrorTest(unittest.TestCase):
    def test_serial_only_returns_an_authorised_device_at_the_phone_address(self):
        listing = ("List of devices attached\nemulator-1\tdevice\n"
                   "192.168.1.9:40001\tdevice\n192.168.1.5:37000\toffline\n")
        self.assertIsNone(mirror(devices=listing)[0].serial(["192.168.1.5"]))
        self.assertEqual(mirror(devices=listing)[0].serial(["192.168.1.9"]), "192.168.1.9:40001")

    def test_connect_uses_only_the_service_on_the_phone_address(self):
        services = ("List of discovered mdns services\n"
                    "adb-x\t_adb-tls-connect._tcp\t192.168.1.77:1111\n"
                    "adb-y\t_adb-tls-connect._tcp\t192.168.1.5:2222\n")
        m, run = mirror(mdns=services, connect="connected to 192.168.1.5:2222")
        m.connect(["192.168.1.5"])
        self.assertEqual(run.calls[-1][0], ["connect", "192.168.1.5:2222"])

    def test_connect_without_service_explains(self):
        with self.assertRaisesRegex(EngineError, "Wireless debugging"):
            mirror(mdns="List of discovered mdns services\n")[0].connect(["192.168.1.5"])

    def test_pair_sends_the_code_on_stdin(self):
        m, run = mirror(pair="Successfully paired to 192.168.1.5:3000")
        m.pair(" 192.168.1.5:3000 ", "123456")
        self.assertEqual(run.calls, [(["pair", "192.168.1.5:3000"], "123456\n")])

    def test_pair_rejects_bad_input_and_failure(self):
        for address, code in (("phone", "123456"), ("1.2.3.4:5", "12"), ("1.2.3.4:5; rm", "123456")):
            m, run = mirror(pair="x")
            with self.assertRaises(EngineError):
                m.pair(address, code)
            self.assertEqual(run.calls, [])
        with self.assertRaises(EngineError):
            mirror(pair="Failed: Wrong password")[0].pair("1.2.3.4:5", "123456")

    def test_parse_apps(self):
        text = ("[server] INFO: List of apps:\n"
                " * Settings                  com.android.settings\n"
                " - My Chat App               org.example.chat\n"
                "INFO: other line\n")
        self.assertEqual(parse_apps(text), [App("My Chat App", "org.example.chat"),
                                            App("Settings", "com.android.settings")])

    def test_command_for_one_app_and_bad_package(self):
        m = Mirror("/opt/s")
        self.assertEqual(m.command("S", App("Chat", "org.example.chat")),
                         ["/opt/s/scrcpy", "--serial=S", "--new-display", "--start-app=org.example.chat",
                          "--window-title=Chat"])
        self.assertEqual(m.command("S"), ["/opt/s/scrcpy", "--serial=S", "--window-title=Phone screen"])
        with self.assertRaises(EngineError):
            m.command("S", App("x", "bad name"))
