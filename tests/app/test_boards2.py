"""Check SAMD boards, the Nordic bootloader and NXP ROMs with simulated devices."""
import ast
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))
import hid
from mcuid import data, guide, identify, lang, model, proto


def rows(r):
    return {x.label: (x.value, x.kind) for x in r.rows}


class Port:
    port, baudrate = "COM9", 115200

    def __init__(self, reply=b""):
        self.q, self.sent = reply, b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def reset_input_buffer(self):
        pass

    def write(self, b):
        self.sent += b

    def read(self, n=1):
        b, self.q = self.q[:n], self.q[n:]
        return b


class Hid:
    """プロパティ取得だけに答える。それ以外の命令が来たら失敗させる"""
    def __init__(self, props):
        self.props, self.closed = props, False

    def open_path(self, p):
        pass

    def write(self, b):
        assert b[:8] == bytes([1, 0, 12, 0, 7, 0, 0, 2]), b
        self.tag = struct.unpack_from("<I", b, 8)[0]
        return len(b)

    def read(self, n, timeout):
        if self.props is None:
            return []
        v = [0, *self.props[self.tag]] if self.tag in self.props else [10300, 0]
        return list(struct.pack(f"<BBH4B{len(v)}I", 3, 0, 4 + 4 * len(v), 0xA7, 0, 0, len(v), *v) + bytes(20))

    def close(self):
        self.closed = True


class Tests(unittest.TestCase):
    def english(self, r):
        for t in (r.chip, *r.notes, *(y for x in r.rows for y in (x.label, x.value))):
            self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_running_samd21_is_never_touched(self):
        for v, p in data.SAMD21_RUN:
            with mock.patch.object(proto.serial, "Serial", side_effect=AssertionError("port opened")) as s, \
                    mock.patch.object(proto, "touch1200", side_effect=AssertionError("touched")) as t:
                r = identify.identify(model.Dev(v, p, port="COM9"))
            s.assert_not_called()
            t.assert_not_called()
            self.assertEqual((r.ok, r.guide), (False, guide.SAMD))
            self.english(r)

    def test_samd51_switches_and_reads(self):
        done = model.Result("ATSAMD51J19A", "Microchip (SAM)", guide=guide.SAMD, ok=True)
        with mock.patch.object(proto, "touch1200") as t, mock.patch.object(proto, "samd", return_value=done) as s, \
                mock.patch.object(identify, "_wait", lambda pred, sec: next(d for d in (
                    model.Dev(0x239A, 0x8022, port="COM9"), model.Dev(0x239A, 0x0022, port="COM10")) if pred(d))):
            r = identify.identify(model.Dev(0x239A, 0x8026, port="COM9"))
        t.assert_called_once_with("COM9")
        s.assert_called_once_with("COM10")
        self.assertTrue(r.ok)

    def test_id_lists_do_not_overlap(self):
        self.assertFalse(data.SAMD21_RUN & data.SAMD51_RUN)
        self.assertFalse(data.SAMD_BOOT & (data.SAMD21_RUN | data.SAMD51_RUN))
        others = identify.AVR_USB_RUN | identify.AVR_USB_BOOT | identify.NRF_RUN | identify.NRF_BOOT | identify.DUE | set(identify.RA_NOTE)
        self.assertFalse(others & (data.SAMD_BOOT | data.SAMD21_RUN | data.SAMD51_RUN))

    def test_boot_drive_adds_board_name_and_is_the_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "INFO_UF2.TXT").write_text("UF2 Bootloader v3\nModel: Feather M0\nBoard-ID: SAMD21G18A-Feather-v0\n", encoding="utf-8")
            d = model.Dev(0x239A, 0x000B, port="COM9", drive=t)
            with mock.patch.object(proto, "samd", return_value=model.Result("ATSAMD21G18A", ok=True)):
                r = identify.identify(d)
            self.assertEqual((r.chip, rows(r)["ボード名"]), ("ATSAMD21G18A", ("Feather M0", model.SELF)))
            with mock.patch.object(proto, "samd", side_effect=RuntimeError("x")):
                r = identify.identify(d)
            self.assertEqual((r.ok, rows(r)["プロセッサ"][1]), (True, model.SELF))

    def nordic(self, reply):
        s = Port(reply)
        with mock.patch.object(proto.serial, "Serial", lambda *a, **k: s):
            r = identify.identify(model.Dev(0x1915, 0x521F, "D0C0DB112233", port="COM9"))
        self.assertEqual(s.sent, b"\x0A\xC0")
        self.english(r)
        return r

    def test_nordic_dongle(self):
        body = b"\x60\x0A\x01" + struct.pack("<5I", 0x52840, 0x41414430, 1 << 20, 256 << 10, 4096)
        r = self.nordic(body + b"\xC0")
        self.assertEqual((r.chip, r.uid, r.guide), ("nRF52840", "D0C0DB112233", guide.NRF52))
        self.assertEqual(rows(r)["版（variant）"][0], "AAD0")
        self.assertEqual((rows(r)["内蔵フラッシュ"], rows(r)["内蔵RAM"]), (("1 MB", model.READ), ("256 KB", model.READ)))
        self.assertFalse(self.nordic(b"").ok)
        self.assertFalse(self.nordic(b"\x60\x0A\x02\xC0").ok)

    def nxp(self, pid, props, vid=0x1FC9):
        h = Hid(props)
        with mock.patch.object(hid, "enumerate", lambda v, p: [{"path": b"x", "serial_number": ""}]), mock.patch.object(hid, "device", lambda: h):
            r = identify.identify(model.Dev(vid, pid))
        self.english(r)
        self.assertEqual(r.guide, guide.NXP)
        return r, h

    def test_nxp_properties(self):
        r, h = self.nxp(0x0021, {1: [0x4B030000], 4: [0x9D800], 0x0F: [0x40000], 0x10: [0xA0000094], 0x12: [0x04030201, 0x08070605, 3, 4]})
        self.assertTrue(r.ok and h.closed)
        self.assertEqual(rows(r)["書き込みに使える容量"][0], "630 KB")
        self.assertEqual(r.uid, "01020304050607080300000004000000")
        self.assertEqual(rows(r)["ブートローダーの版"][0], "3.0.0")

    def test_nxp_without_answers_keeps_only_the_family(self):
        r, h = self.nxp(0x0021, None)
        self.assertTrue(r.ok and h.closed)
        self.assertEqual((r.uid, rows(r)["内蔵フラッシュ"][1]), ("", model.UNK))
        r, _ = self.nxp(0x0073, {}, 0x15A2)
        self.assertIn("特定できず", r.chip)

    def test_nxp_serial_downloader_is_not_queried(self):
        with mock.patch.object(hid, "enumerate", side_effect=AssertionError("queried")):
            r = identify.identify(model.Dev(0x1FC9, 0x0135))
        self.assertTrue(r.ok)
        self.assertIn("RT1060", r.chip)
        self.english(r)

    def test_esp_ram_table(self):
        src = (APP / "esp_worker.py").read_text(encoding="utf-8")
        t = next(ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "ESP_SRAM")
        self.assertEqual((t["ESP32-C61"], t["ESP32-C5"][:6]), ("320 KB", "384 KB"))
        for v in t.values():
            self.assertIsNone(lang._JA.search(lang.to_en(v)), v)


if __name__ == "__main__":
    unittest.main()
