"""Check Teensy and Arduino Due identification with simulated devices."""
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import hid
from mcuid import data, guide, identify, lang, model, proto


def rows(r):
    return {x.label: (x.value, x.kind) for x in r.rows}


class SamRom:
    """w コマンドだけに答える内蔵ROM。存在しない番地を読んだら失敗させる"""
    port, baudrate = "COM9", 115200

    def __init__(self, mem):
        self.mem, self.q, self.sent = mem, b"", []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def reset_input_buffer(self):
        self.q = b""

    def write(self, b):
        self.sent.append(b)
        self.q = b"\n\r" if b == b"N#" else struct.pack("<I", self.mem[int(b[1:9], 16)])

    def read(self, n=1):
        b, self.q = self.q[:n], self.q[n:]
        return b


class Tests(unittest.TestCase):
    def english(self, r):
        for t in (r.chip, *r.notes, *(y for x in r.rows for y in (x.label, x.value))):
            self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def rom(self, mem):
        s = SamRom(mem)
        with mock.patch.object(proto.serial, "Serial", lambda *a, **k: s):
            r = identify.identify(model.Dev(0x03EB, 0x6124, port="COM9"))
        self.assertTrue(all(b == b"N#" or b[:1] == b"w" for b in s.sent), s.sent)  # 読むだけ
        self.english(r)
        return r

    def test_due_rom(self):
        r = self.rom({0: 0x20001000, 0xE000ED00: 0x412FC230, 0x400E0740: 0, 0x400E0940: 0x285E0A60, 0x400E0944: 0})
        self.assertEqual((r.ok, r.chip, r.guide), (True, "ATSAM3X8E", guide.DUE))
        self.assertEqual(rows(r)["内蔵フラッシュ"], ("512 KB", model.READ))
        self.assertEqual(rows(r)["内蔵RAM"], ("96 KB", model.READ))

    def test_sam4_e70_and_unknown(self):
        r = self.rom({0: 0, 4: 0x00800123, 0xE000ED00: 0x410FC241, 0x400E0740: 0x28AC0CE1, 0x400E0744: 0})
        self.assertEqual((r.chip, rows(r)["内蔵フラッシュ"][0], rows(r)["内蔵RAM"][0]), ("ATSAM4S16C", "1 MB", "128 KB"))
        r = self.rom({0: 0, 0xE000ED00: 0x411FC271, 0x400E0740: 0, 0x400E0940: 0xA1020E01, 0x400E0944: 2})
        self.assertEqual((r.chip, rows(r)["内蔵フラッシュ"][0]), ("ATSAME70x21", "2 MB"))
        self.assertNotIn("内蔵RAM", rows(r))
        self.assertFalse(self.rom({0: 0, 4: 0x100, 0xE000ED00: 0x410FC241}).ok)  # ROMがなければIDの番地に触れない
        self.assertFalse(self.rom({0: 0xEA000013}).ok)

    def test_running_due_is_never_opened(self):
        for vid in (0x2341, 0x2A03):
            for pid in (0x003D, 0x003E):
                with mock.patch.object(proto.serial, "Serial", side_effect=AssertionError("port opened")) as s:
                    r = identify.identify(model.Dev(vid, pid, port="COM9", product="Arduino Due"))
                s.assert_not_called()
                self.assertFalse(r.ok)
                self.assertEqual(r.guide, guide.DUE)
                self.assertEqual(rows(r)["候補（USB名から）"][1], model.SELF)
                self.english(r)

    def halfkay(self, usage, serial="000B2FE4", page=0xFF9C, d=None):
        h = [{"usage_page": page, "usage": usage, "serial_number": serial}]
        with mock.patch.object(hid, "enumerate", lambda v, p: h):
            return identify.identify(d or model.Dev(0x16C0, 0x0478, serial))

    def running(self, bcd, serial="7331880", pid=0x0483):
        with mock.patch.object(proto.winhub, "read", lambda v, p, s: {"bcd": bcd, "serial": serial, "dfu": []}):
            return identify.identify(model.Dev(0x16C0, pid, serial, port="COM8"))

    def test_teensy_bootloader(self):
        for usage, t in data.TEENSY_USAGE.items():
            r = self.halfkay(usage)
            self.assertEqual((r.ok, r.chip, rows(r)["ボード名"]), (True, t[1], (t[0], model.READ)))
            self.english(r)
        self.assertEqual(self.halfkay(0x1B, "12345").uid, "")
        for r in (self.halfkay(0x77), self.halfkay(0x25, page=1)):
            self.assertFalse(r.ok)
            self.english(r)

    def test_teensy_running(self):
        for bcd, t in data.TEENSY_BCD.items():
            r = self.running(bcd)
            self.assertEqual((r.ok, r.chip, rows(r)["ボード名"]), (True, t[1], (t[0], model.SELF)))
            self.english(r)
        self.assertFalse(self.running(0x0100).ok)
        with mock.patch.object(proto.winhub, "read", lambda *a: None):
            self.assertFalse(identify.identify(model.Dev(0x16C0, 0x0483)).ok)

    def test_same_teensy_has_one_number_in_both_modes(self):
        self.assertEqual(self.halfkay(0x25, f"{733188:08X}").uid, self.running(0x280, "7331880").uid)
        self.assertEqual(self.halfkay(0x25, f"{12345678:08X}").uid, "12345678")

    def test_other_users_of_the_shared_id_are_not_teensy(self):
        r = identify.identify(model.Dev(0x16C0, 0x05DC, product="USBasp"))
        self.assertFalse(r.ok)
        self.assertEqual(r.guide, guide.OTHER)

    def test_guides_are_translated(self):
        for g in guide.GUIDES:
            for t in (g[0], g[1], g[2], *g[3], g[4]):
                self.assertIsNone(lang._JA.search(lang.to_en(t)), t)


if __name__ == "__main__":
    unittest.main()
