"""Check flash and PSRAM text using values read from real ESP32 boards."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from mcuid import lang
from mcuid.flashid import flash_place, jedec, psram_rows, recorded_vendor, spaced
from mcuid.model import READ, SPEC, UNK


class FlashIdTests(unittest.TestCase):
    def test_c3_record_narrows_shared_id_to_xmc(self):
        vendor = recorded_vendor("Embedded Flash 4MB (XMC)")
        self.assertEqual(jedec(0x20, "0x4016", vendor), "0x20 0x4016（XMC）")

    def test_shared_id_is_named_only_when_one_maker_uses_it(self):
        for rest in ("0x4016", "0x4018", "0x4118", "0x7018"):  # 0x4018は実機のRP2350Bの値
            self.assertEqual(jedec(0x20, rest), f"0x20 {rest}（XMC）")
        self.assertEqual(jedec(0x20, "0xBA18"), "0x20 0xBA18（Micron）")
        for rest in ("0x4014", "0x4015", "0x2018", "0x7115"):
            self.assertIn("XMC または Micron/ST", jedec(0x20, rest))
        self.assertEqual(jedec(0x20, "0x4015", "XMC"), "0x20 0x4015（XMC）")

    def test_record_never_overrides_other_ids(self):
        self.assertEqual(jedec(0x5E, "0x4018", "XMC"), "0x5E 0x4018（Zbit）")
        self.assertEqual(jedec(0x5E, "0x4018"), "0x5E 0x4018（Zbit）")

    def test_size_format(self):
        self.assertEqual(spaced("8MB (AP_3v3)"), "8 MB (AP_3v3)")
        self.assertEqual(spaced("8 MB"), "8 MB")
        self.assertEqual(spaced(""), "")

    def test_missing_report_is_not_called_none(self):
        # ESP32-P4の実機でesptoolが返した内容。PSRAMの情報は含まれない
        p4 = ["Dual Core + LP Core", "400MHz"]
        rows = psram_rows("ESP32-P4", "ESP32-P4 (revision v3.2)", p4, 2)
        self.assertEqual(rows[0][2], SPEC)
        self.assertIn("16 MB か 32 MB", rows[0][1])
        self.assertEqual(rows[1][1:], ("2", READ))
        self.assertEqual(flash_place("ESP32-P4", p4)[1], SPEC)
        for chip in ("ESP32-E22", "ESP32-H21", "ESP32-X9"):
            self.assertEqual(psram_rows(chip, chip, [])[0][2], UNK)
            self.assertEqual(flash_place(chip, [])[1], UNK)

    def test_known_boards_are_unchanged(self):
        self.assertEqual(psram_rows("ESP32", "ESP32-D0WD-V3 (revision v3.1)", ["Wi-Fi"])[0][1:], ("内蔵の記録なし", READ))
        self.assertEqual(psram_rows("ESP32", "ESP32-D0WDR2-V3 (revision v3.0)", ["Wi-Fi"]), [("PSRAM（チップ内蔵）", "2 MB", SPEC)])
        self.assertEqual(psram_rows("ESP32-S3", "", ["Embedded PSRAM 8MB (AP_3v3)"]), [("PSRAM（チップ内蔵）", "8 MB (AP_3v3)", READ)])
        self.assertEqual(psram_rows("ESP32-C3", "", [])[0][1], "非対応のチップ")
        self.assertEqual(flash_place("ESP32-C3", ["Embedded Flash 4MB (XMC)"]), ("チップ内蔵", READ))
        self.assertEqual(flash_place("ESP32-S3", ["Embedded PSRAM 8MB (AP_3v3)"])[1], READ)
        self.assertEqual(flash_place("ESP32-C6", ["Unknown Embedded Flash"])[1], UNK)

    def test_every_text_has_english(self):
        for chip, code in (("ESP32-P4", 2), ("ESP32", None), ("ESP32-E22", None)):
            for label, value, _ in psram_rows(chip, "", [], code) + [("フラッシュの位置", *flash_place(chip, []))]:
                for t in (label, value):
                    self.assertIsNone(lang._JA.search(lang.to_en(t)), t)


if __name__ == "__main__":
    unittest.main()
