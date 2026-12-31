"""Check the WCH and STM32 chip tables with simulated replies."""
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from mcuid import data, guide, lang, model, proto

UID = bytes(range(1, 13))


class FakeWch:
    def __init__(self, cid, typ):
        self.id = bytes([cid, typ])

    def ask(self, b):
        return self.id if b[0] == 0xA1 else bytes(14) + b"\x00\x02\x03\x01" + UID[:8]

    def close(self):
        pass


def wch(typ, cid):
    with mock.patch.object(proto, "_WchUsb", lambda d: FakeWch(cid, typ)):
        return proto.wch(model.Dev(0x4348, 0x55E0))


def stm(did, dbg, mem):
    mem = {dbg: struct.pack("<I", 0x10000000 | did), **mem}
    r = model.Result()
    return proto.stm32_from(lambda a, n: mem.get(a), r), r


def rows(r):
    return {x.label: (x.value, x.kind) for x in r.rows}


class ChipTests(unittest.TestCase):
    def english(self, r):
        for x in r.rows:
            for t in (x.label, x.value, r.chip, *r.notes):
                self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_every_wch_entry_is_named_and_translated(self):
        names = {g[0] for g in guide.GUIDES}
        for (typ, cid), hits in data.WCH.items():
            r = wch(typ, cid)
            self.assertTrue(r.ok)
            self.assertEqual(r.chip, " / ".join(h[0] for h in hits))
            self.assertIn(typ, data.WCH_SERIES)
            self.assertIn(r.guide, names)
            self.english(r)

    def test_wch_flash_only_when_certain(self):
        self.assertEqual(rows(wch(0x16, 0x82))["内蔵フラッシュ"], ("448 KB", model.SPEC))
        self.assertEqual(rows(wch(0x13, 0x73))["内蔵フラッシュ"][1], model.UNK)
        self.assertEqual(rows(wch(0x15, 0x3F))["内蔵フラッシュ"], ("64 KB", model.SPEC))
        self.assertEqual(wch(0x16, 0x82).uid, UID[:8].hex().upper())

    def test_unlisted_wch_falls_back_to_series_or_nothing(self):
        r = wch(0x12, 0x49)
        self.assertEqual(r.chip, "CH54x シリーズ（型番は未登録）")
        self.english(r)
        self.assertFalse(wch(0x7F, 0x01).ok)

    def test_stm32wba(self):
        for did, name, size_at, uid_at in ((0x4B2, "STM32WBA2x", 0x0BF8D7A0, 0x0BF8D700), (0x492, "STM32WBA5x", 0x0BF907A0, 0x0BF90700),
                                           (0x4B0, "STM32WBA6x", 0x0BFA07A0, 0x0BFA0700)):
            ok, r = stm(did, 0xE0044000, {size_at: struct.pack("<I", 1024), uid_at: UID})
            self.assertTrue(ok)
            self.assertEqual(r.chip, name + " 系")
            self.assertEqual(rows(r)["内蔵フラッシュ"], ("1 MB", model.READ))
            self.assertEqual(r.uid, UID.hex().upper())
            self.english(r)

    def test_stm32h7rs_needs_a_readable_uid(self):
        ok, r = stm(0x485, 0x5C001000, {0x08FFF800: UID})
        self.assertTrue(ok)
        self.assertEqual(r.chip, "STM32H7Rx/H7Sx 系")
        self.assertEqual(rows(r)["内蔵フラッシュ"], ("64 KB", model.SPEC))
        self.english(r)
        for mem in ({}, {0x08FFF800: b"\xff" * 12}):
            ok, r = stm(0x485, 0x5C001000, mem)
            self.assertFalse(ok)
            self.assertEqual(r.rows, [])


if __name__ == "__main__":
    unittest.main()
