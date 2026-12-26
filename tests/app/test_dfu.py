"""Check driverless DFU reading against a simulated Windows USB hub."""
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from mcuid import identify, lang, model, proto, winhub
from mcuid.usbio import NoDriver

F4 = ["@Internal Flash  /0x08000000/04*016Kg,01*064Kg,07*128Kg", "@Option Bytes  /0x1FFFC000/01*016 e",
      "@OTP Memory /0x1FFF7800/01*512 e,01*016 e", "@Device Feature/0xFFFF0000/01*004 e"]


def hub(devices, stall=0):
    """devices: {port: (vid, pid, serial, names)}. Layout follows usbioctl.h."""
    left = [stall]

    def ioctl(code, data):
        if code == winhub.NODE_INFO:
            b = bytearray(76)
            b[6] = 4
            return bytes(b)
        port = struct.unpack_from("<I", data)[0]
        if code == winhub.CONN_INFO:
            if port not in devices:
                return data[:4] + bytes(31)
            v, p, *_ = devices[port]
            dd = struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x100, 0, 0, 0, 64, v, p, 0x2200, 1, 2, 3, 1)
            return data[:4] + dd + bytes(9) + struct.pack("<I", 1)
        assert code == winhub.GET_DESC and data[4:6] == b"\x80\x06"
        if left[0]:
            left[0] -= 1
            return None
        idx, typ, _, n = struct.unpack_from("<BBHH", data, 6)
        assert len(data) == 12 + n
        _, _, serial, names = devices[port]
        if typ == 2:
            body = b"".join(struct.pack("<9B", 9, 4, 0, i, 0, 0xFE, 1, 2, i + 4) for i in range(len(names)))
            body += bytes([9, 0x21, 0xB, 0xFF, 0, 0, 8, 0x1A, 1])
            out = struct.pack("<BBHBBBBB", 9, 2, 9 + len(body), 1, 1, 0, 0xC0, 50) + body
        elif idx == 0:
            out = b"\x04\x03\x09\x04"
        else:
            t = (serial if idx == 3 else names[idx - 4]).encode("utf-16-le")
            out = bytes([len(t) + 2, 3]) + t
        return data[:12] + out[:n]
    return ioctl


class DfuTests(unittest.TestCase):
    def run_without_driver(self, hubs, serial="3489"):
        real = winhub.read
        with mock.patch.object(proto, "open_dev", side_effect=NoDriver("x")), \
                mock.patch.object(proto.winhub, "read", lambda v, p, s: real(v, p, s, hubs)):
            return identify.identify(model.Dev(0x0483, 0xDF11, serial, "DFU in FS Mode"))

    def test_shows_reported_layout_without_driver(self):
        r = self.run_without_driver([hub({}), hub({1: (0x46D, 0xC52B, "", []), 3: (0x0483, 0xDF11, "3489", F4)}, stall=2)])
        rows = {x.label: (x.value, x.kind) for x in r.rows}
        self.assertTrue(r.ok)
        self.assertEqual(r.chip, "STM32または互換品（シリーズは特定できず）")
        self.assertEqual(rows["内蔵フラッシュ（DFU申告）"][1], model.UNK)
        self.assertEqual(rows["フラッシュの申告（原文）"], (F4[0], model.SELF))
        self.assertEqual(rows["シリーズ・型番"][1], model.UNK)
        self.assertEqual(rows["ブートローダーの版"], ("0x2200", model.READ))
        self.assertEqual(sum(x.label == "メモリ領域（DFU申告）" for x in r.rows), 3)
        for x in r.rows:
            for t in (x.label, x.value, x.kind, r.chip, *r.notes):
                self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_h5_is_named_only_when_both_addresses_match(self):
        # 実機のSTM32H5が返した番地と大きさ
        otp, opt = "@OTP Memory /0x08FFF000/01*2048 e", "@Option Bytes /0x40022050/01*176 e/0x400221E0/01*032 e"
        flash = "@Internal Flash /0x08000000/256*08Kg"
        dev = model.Dev(0x0483, 0xDF11, "0123456789AB")
        r = proto.dfu_result(dev, [flash, opt, otp], 0x0300)
        self.assertEqual(r.chip, "STM32H5 系")
        self.assertEqual({x.label: x.kind for x in r.rows}["プロセッサ"], model.SELF)
        for x in r.rows:
            for t in (x.label, x.value, *r.notes, r.chip):
                self.assertIsNone(lang._JA.search(lang.to_en(t)), t)
        for names in ([flash, opt], [flash, otp], [flash, opt, otp.replace("FFF000", "FFE000")]):
            self.assertIn("特定できず", proto.dfu_result(dev, names, 0x0300).chip)
        self.assertNotIn("H5", proto.dfu_result(model.Dev(0x28E9, 0x0189), [flash, opt, otp], 0).chip)

    def test_flash_reports_that_disagree_give_no_size(self):
        opt, otp = "@Option Bytes /0x40022050/01*176 e", "@OTP Memory /0x08FFF000/01*2048 e"
        one, two = "@Internal Flash /0x08000000/128*08Kg", "@Internal Flash /0x08000000/256*08Kg"
        dev = model.Dev(0x0483, 0xDF11, "0123456789AB")

        def rows(*a):
            return {x.label: (x.value, x.kind) for x in proto.dfu_result(dev, *a).rows}
        label = "内蔵フラッシュ（DFU申告）"

        def no(a, n):
            return None
        self.assertEqual(rows([one, one, opt, otp], 0x300, no)[label], ("1 MB", model.SELF))  # 重複は二重に数えない
        self.assertEqual(rows([one, opt, otp], 0x300, no, [two, opt, otp])[label][1], model.UNK)
        self.assertEqual(rows([one, two, opt, otp], 0x300, no)[label][1], model.UNK)
        r = proto.dfu_result(dev, [one, opt, otp], 0x300, no, [two])
        self.assertEqual([x.value for x in r.rows if x.label == "フラッシュの申告（原文）"], [one, two])
        mem = {0x08FFF80C: b"\x00\x04\x00\x00", 0x08FFF800: bytes(range(1, 13))}
        r = rows([one, opt, otp], 0x300, lambda a, n: mem.get(a), [two])
        self.assertEqual(r["内蔵フラッシュ"], ("1 MB", model.READ))
        self.assertEqual(r["固有番号（UID）"], ("0102030405060708090A0B0C", model.READ))
        self.assertNotIn(label, r)
        mem[0x08FFF80C] = b"\xff" * 4
        self.assertNotIn("内蔵フラッシュ", rows([one, opt, otp], 0x300, lambda a, n: mem.get(a)))
        for t in ("フラッシュの申告（原文）", "申告が読むたびに食い違うため判断できません"):
            self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_falls_back_when_hub_gives_nothing(self):
        r = self.run_without_driver([hub({})])
        self.assertFalse(r.ok)
        self.assertIn("ドライバ", r.notes[0])

    def test_two_devices_are_never_mixed_up(self):
        two = {1: (0x0483, 0xDF11, "AAA", F4), 2: (0x0483, 0xDF11, "BBB", F4[:1])}
        self.assertEqual(winhub.read(0x0483, 0xDF11, "bbb", [hub(two)])["dfu"], F4[:1])
        self.assertIsNone(winhub.read(0x0483, 0xDF11, "", [hub(two)]))

    def test_map_with_two_banks(self):
        m = proto.parse_map("@Internal Flash /0x08000000/08*128Kg/0x08100000/08*128Kg")
        self.assertEqual([x[2] for x in m], [1 << 20, 1 << 20])
        self.assertEqual(proto.parse_map("DFU in FS Mode"), [])


if __name__ == "__main__":
    unittest.main()
