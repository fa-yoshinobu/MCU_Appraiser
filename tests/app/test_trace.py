"""Check what a bug report records, and that program contents stay out of it."""
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from mcuid import identify, model, proto, trace

SECRET = b"wifi-password-1234"


class Usb:
    """フラッシュに秘密の文字列が入ったRP2350A"""
    def __init__(self):
        self.q = b""

    def get_active_configuration(self):
        def ep(a):
            return type("E", (), {"bEndpointAddress": a})()

        class I(list):
            bInterfaceClass, bNumEndpoints, bInterfaceNumber = 0xFF, 2, 1
        return [I([ep(0x84), ep(3)])]

    def ctrl_transfer(self, *a):
        return 0

    def write(self, ep, data, t=0):
        if len(data) == 32:
            cid, ln, args = data[8], struct.unpack_from("<I", data, 12)[0], data[16:]
            if cid == 0x84:
                a, n = struct.unpack_from("<II", args)
                page = SECRET + bytes(range(256)) * 2 + bytes(4096)
                self.q = b"\0\0\0\x02" if a < 0x100 else page[:n] if a % (2 << 20) == 0 else bytes(n)
            elif cid == 0x8B:
                self.q = struct.pack("<64I", 4, 1, 0, 0x89ABCDEF, 0x01234567, *[0] * 59)
            elif cid == 0x8C:
                self.q = struct.pack("<H", 30)
            else:
                self.q = b""
            assert len(self.q) in (0, ln)
        return len(data)

    def read(self, ep, n, t=0):
        b, self.q = self.q[:n], self.q[n:]
        return b


class TraceTests(unittest.TestCase):
    def test_program_contents_are_not_recorded(self):
        dev = Usb()
        with mock.patch.object(proto, "open_dev", lambda *a: trace.usb(dev)), mock.patch.object(proto, "claim", lambda *a: None), \
                mock.patch("usb.util.dispose_resources", lambda d: None):
            r = identify.identify(model.Dev(0x2E8A, 0xF, "0123456789ABCDEF"))
        self.assertEqual(r.chip, "RP2350A")
        text = "\n".join(r.raw)
        self.assertIn("67 45 23 01", text)  # チップIDの生の並びは残る
        self.assertIn("flash 10000000+512", text)
        self.assertIn("content not recorded", text)
        self.assertNotIn(SECRET[:8].hex(" "), text)
        self.assertNotIn("wifi", text)

    def test_output_of_a_running_program_is_not_recorded(self):
        class Port:
            port, baudrate = "COM25", 115200

            def __init__(self, *parts):
                self.parts = list(parts)

            def write(self, b):
                return len(b)

            def read(self, n=1):
                return self.parts.pop(0) if self.parts else b""
        trace.begin()
        s = trace.port(Port(b"I (84", b"51) wifi:pass", b"\x14", b"\x10"), b"\x14\x1b")
        for _ in range(2):
            s.read()
        s.write(b"0 ")
        for _ in range(3):
            s.read()
        text = "\n".join(trace.lines())
        self.assertNotIn(b"I (84".hex(" "), text)
        self.assertNotIn(b"wifi".hex(" "), text)
        self.assertEqual(text.count("not recorded"), 2)
        self.assertIn("serial < [2] 14 10", text)

    def test_failure_leaves_a_trail_without_folder_names(self):
        with mock.patch.object(proto, "dfu", side_effect=ValueError("boom")):
            r = identify.identify(model.Dev(0x0483, 0xDF11, "3489"))
        text = "\n".join(r.raw)
        self.assertIn("ValueError: boom", text)
        self.assertIn("identify.py:", text)
        self.assertNotIn(str(Path(__file__).resolve().parents[1]), text)

    def test_serial_bytes_are_joined_and_long_data_is_cut(self):
        trace.begin()
        for b in b"abc":
            trace.add("serial <", bytes([b]))
        trace.add("usb in 84", bytes(200))
        a, b = trace.lines()
        self.assertTrue(a.endswith("serial < [3] 61 62 63"))
        self.assertTrue(b.endswith("..."))
        self.assertIn("[200]", b)


if __name__ == "__main__":
    unittest.main()
