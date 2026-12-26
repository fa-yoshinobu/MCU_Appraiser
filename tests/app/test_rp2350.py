"""Check how RP2350 flash is measured, using simulated PICOBOOT and boot drive."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from mcuid import lang, model, proto, usbscan

UID = "0123456789ABCDEF"
HELPER = Path(proto.__file__).resolve().parents[1] / "helper"


class Pico:
    """RP2350A A2。mirror は先頭と同じ内容が現れる間隔（0なら空）"""
    mirror, rebooted = 0, 0

    def __init__(self, d):
        pass

    def read(self, a, n):
        if a < 0x100:
            return b"\0\0\0\x02"
        if not self.mirror:
            return b"\xff" * n
        return bytes(range(256)) + bytes(n - 256) if (a - 0x10000000) % self.mirror == 0 else bytes(n)

    def cmd(self, cid, args=b"", n=0, out=b""):
        if cid == 0x8B:
            return struct.pack("<64I", 4, 1, 0, int(UID[8:], 16), int(UID[:8], 16), *[0] * 59)
        if cid == 0x8C:
            return struct.pack("<H", 30)
        assert cid == 0x0A, "書き換える命令は使わない"
        Pico.rebooted += 1

    def close(self):
        pass


class Rp2350Tests(unittest.TestCase):
    def run_empty(self, serial, board="RP2350", mirror=0):
        Pico.mirror, Pico.rebooted = mirror, 0
        with tempfile.TemporaryDirectory() as d:
            Path(d, "INFO_UF2.TXT").write_text(f"UF2 Bootloader v1.0\nModel: x\nBoard-ID: {board}\n")
            sent = Path(d, "reader.uf2")

            def scan():
                return [model.Dev(0x2E8A, 9, serial)] if serial and sent.exists() else []
            real = proto.ram_reader
            with mock.patch.object(proto, "Picoboot", Pico), mock.patch.object(usbscan, "uf2_drives", lambda: [d]), \
                    mock.patch.object(usbscan, "scan", scan), mock.patch.object(proto.time, "sleep", lambda s: None), \
                    mock.patch.object(proto, "ram_reader", lambda b, log: real(b, log, 0.2)):
                r = proto.rp(model.Dev(0x2E8A, 0xF), lambda s: None)
            data = sent.read_bytes() if sent.exists() else b""
        return r, {x.label: (x.value, x.kind) for x in r.rows}, data

    def test_empty_flash_is_measured_by_its_id(self):
        r, rows, sent = self.run_empty("MCUB12EF4016" + UID)
        self.assertEqual(r.chip, "RP2350A")
        self.assertEqual(rows["フラッシュID"], ("0xEF 0x4016（Winbond）", model.READ))
        self.assertEqual(rows["フラッシュ容量（QSPI）"], ("4 MB", model.READ))
        self.assertEqual(sent, (HELPER / "rp2350_reader.uf2").read_bytes())
        for x in r.rows:
            for t in (x.label, x.value, *r.notes):
                self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_unknown_stays_unknown(self):
        for serial in ("", "MCUB12EF4016" + "0" * 16):  # 応答なし・別のチップ
            self.assertEqual(self.run_empty(serial)[1]["フラッシュ容量（QSPI）"][1], model.UNK)
        _, rows, _ = self.run_empty("MCUB12FFFFFF" + UID)
        self.assertEqual(rows["フラッシュ（QSPI）"][1], model.UNK)
        self.assertNotIn("フラッシュ容量（QSPI）", rows)

    def test_id_wins_over_repeated_contents(self):
        # 同じプログラムが2 MB目にもある16 MBのボード。折り返しだけで測ると2 MBになってしまう
        r, rows, _ = self.run_empty("MCUB12EF4018" + UID, mirror=2 << 20)
        self.assertEqual(rows["フラッシュ容量（QSPI）"], ("16 MB", model.READ))
        self.assertEqual(Pico.rebooted, 0)  # 再起動は確認用プログラムが自分で行う
        for t in r.notes:
            self.assertIsNone(lang._JA.search(lang.to_en(t)), t)

    def test_falls_back_and_restarts_when_the_helper_does_not_answer(self):
        r, rows, _ = self.run_empty("", mirror=4 << 20)
        self.assertEqual(rows["フラッシュ容量（QSPI）"][0], "4 MB")
        self.assertEqual(Pico.rebooted, 1)
        self.assertIn("小さく出る場合", r.notes[0])
        self.assertIsNone(lang._JA.search(lang.to_en(r.notes[0])))

    def test_helpers_load_to_ram_only(self):
        for name, family in (("rp2040", 0xE48BFF56), ("rp2350", 0xE48BFF59)):
            b = (HELPER / f"{name}_reader.uf2").read_bytes()
            for i in range(0, len(b), 512):
                h = struct.unpack_from("<8I", b, i)
                self.assertEqual(h[7], family)
                self.assertTrue(0x20000000 <= h[3] < 0x20042000, hex(h[3]))


if __name__ == "__main__":
    unittest.main()
