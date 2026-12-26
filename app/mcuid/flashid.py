"""フラッシュメモリのJEDEC IDと、esptoolが返す内蔵メモリの表記"""
import re

from .model import READ, SPEC, UNK

FLASH_MAKER = {0xEF: "Winbond", 0xC8: "GigaDevice", 0xC2: "Macronix", 0x9D: "ISSI", 0x85: "Puya", 0x68: "Boya",
               0x5E: "Zbit", 0x0B: "XTX", 0xA1: "Fudan (FMSH)", 0x1C: "EON", 0x20: "XMC または Micron/ST（IDが共通）"}


def _maker_0x20(dev, recorded):
    """0x20はXMC・ST・Micronが共用する。残り2バイトで1社に決まるものだけ名前を返す（flashromとLinux spi-norの一覧で確認）"""
    kind, cap = dev >> 8, dev & 0xFF
    if recorded == "XMC" or kind in (0x40, 0x41) and cap >= 0x16 or dev in (0x7017, 0x7018):
        return "XMC"  # 0x4011～0x4015 はSTのM45PEと重なるので決めない
    return "Micron" if kind in (0xBA, 0xBB) else FLASH_MAKER[0x20]


def jedec(maker, rest, recorded=""):
    """recorded: チップ内部に記録されたフラッシュのメーカー名"""
    name = _maker_0x20(int(rest, 16), recorded) if maker == 0x20 else FLASH_MAKER.get(maker)
    return f"0x{maker:02X} {rest}" + (f"（{name}）" if name else "（メーカー名は未登録）")


def recorded_vendor(feature):
    """"Embedded Flash 4MB (XMC)" → "XMC"。記録がなければ空"""
    m = re.search(r"\(([^()]+)\)$", feature)
    return m[1] if m else ""


def spaced(text):
    """"8MB (AP_3v3)" → "8 MB (AP_3v3)"。ほかの容量と表記を揃える"""
    return re.sub(r"(\d)(KB|MB)\b", r"\1 \2", text)


NO_PSRAM = {"ESP8266", "ESP32-C2", "ESP32-C3", "ESP32-C6", "ESP32-H2"}
# esptoolが内蔵メモリの記録を読んで返す機種。ここにない機種で何も返らなくても「記録なし」とは言えない
TELLS_FLASH = {"ESP8266", "ESP32", "ESP32-S2", "ESP32-S3", "ESP32-C2", "ESP32-C3", "ESP32-C5", "ESP32-C6", "ESP32-C61", "ESP32-H2", "ESP32-H4"}
TELLS_PSRAM = {"ESP32", "ESP32-S2", "ESP32-S3", "ESP32-C5", "ESP32-C61", "ESP32-H4", "ESP32-S31"}


def flash_place(chip, feats):
    """フラッシュが内蔵か外付けか → (値, 根拠)"""
    got = [f for f in feats if "Embedded Flash" in f and not f.startswith("No ")]
    if got and not got[0].startswith("Unknown"):
        return "チップ内蔵", READ
    if not got and chip in TELLS_FLASH:
        return "外付け（内蔵フラッシュの記録なし）", READ
    if chip == "ESP32-P4":  # データシートの全型番がフラッシュ非内蔵
        return "外付け（フラッシュを内蔵する型はない）", SPEC
    return "内蔵か外付けか判定できません", UNK


def psram_rows(chip, desc, feats, p4_code=None):
    """PSRAMの行 → [(項目, 値, 根拠)…]"""
    outside = ("PSRAM（外付け）", "USB経由では有無を確認できません", UNK)
    got = [f for f in feats if "PSRAM" in f and not f.startswith("No ")]
    if got:
        v = "あり（容量コード未登録）" if "Unknown" in got[0] else spaced(got[0].replace("Embedded PSRAM", "").strip()) or "あり（容量の記録なし）"
        return [("PSRAM（チップ内蔵）", v, READ)]
    if chip in NO_PSRAM:
        return [("PSRAM", "非対応のチップ", SPEC)]
    if chip == "ESP32-P4":  # 全型番がPSRAM内蔵。容量コードの対応表はEspressifが公開していないので変換しない
        rows = [("PSRAM（チップ内蔵）", "あり（16 MB か 32 MB。型番で異なる）", SPEC)]
        return rows + ([("PSRAM容量コード（eFuse）", str(p4_code), READ)] if p4_code is not None else [])
    if chip == "ESP32" and "D0WDR2" in desc:
        return [("PSRAM（チップ内蔵）", "2 MB", SPEC)]
    if chip in TELLS_PSRAM and not (chip == "ESP32" and "Unknown" in desc):
        return [("PSRAM（チップ内蔵）", "内蔵の記録なし", READ), outside]
    return [("PSRAM", "この機種の記録の読み方に対応していません", UNK)]
