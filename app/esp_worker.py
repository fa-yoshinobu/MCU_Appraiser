"""ESP系の読み出し役。本体とは別のプログラムとして動き、結果をJSONで1行ずつ書き出す。
SPDX-License-Identifier: MIT（呼び出している esptool は GPL-2.0-or-later）"""
import json
import os
import sys

OUT = sys.stdout
sys.stdout = open(os.devnull, "w", encoding="utf-8")  # esptoolの表示を混ぜない
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcuid.flashid import flash_place, jedec, psram_rows, recorded_vendor
from mcuid.model import Result, READ, SPEC, UNK

ESP_SRAM = {"ESP32": "520 KB", "ESP32-S2": "320 KB", "ESP32-S3": "512 KB", "ESP32-C2": "272 KB", "ESP32-C3": "400 KB",
            "ESP32-C5": "384 KB（別に低電力用16 KB）", "ESP32-C61": "320 KB",
            "ESP32-C6": "512 KB（別に低電力用16 KB）", "ESP32-H2": "320 KB", "ESP32-P4": "768 KB（別に低電力用32 KB）"}


def read(port, log, attempts):
    import esptool
    import esptool.cmds as ec
    from esptool.logger import log as elog
    try:
        elog.set_verbosity("silent")
    except Exception:
        pass
    log("ESP系として接続を試しています…")
    # socket:// はエミュレーターでの試験用。リセット線がないので no-reset にする
    kw = {"connect_mode": "no-reset"} if port.startswith("socket:") else {}
    e = ec.detect_chip(port, connect_attempts=attempts, **kw)
    r = Result(maker="Espressif", guide="Espressif", ok=True)
    try:
        name = e.CHIP_NAME
        r.chip = name
        RAW(f"esptool {esptool.__version__}, {name}")
        secure = bool(getattr(e, "secure_download_mode", False))
        r.add("プロセッサ", name)
        if secure:
            r.notes.append("セキュアダウンロードモードのため、詳細は読み出せません。")
            return r
        desc = e.get_chip_description()
        r.add("詳細な型・リビジョン", desc)
        mac = ":".join(f"{b:02X}" for b in e.read_mac())
        r.uid = "" if mac == "00:00:00:00:00:00" else mac
        r.add("固有番号（MACアドレス）", mac)
        feats = e.get_chip_features()
        feats = feats if isinstance(feats, (list, tuple)) else [feats]
        r.add("機能", ", ".join(feats))
        try:
            r.add("水晶発振子", f"{e.get_crystal_freq()} MHz")
        except Exception:
            pass
        if name in ESP_SRAM:
            r.add("内蔵RAM", ESP_SRAM[name], SPEC)
        words, psram_code = [], None
        block1 = getattr(e, "EFUSE_BLOCK1_ADDR", None)  # MAC・版・内蔵メモリなどが入っている区画
        if block1:
            try:
                words = [e.read_reg(block1 + 4 * i) for i in range(6)]
                if name == "ESP32-P4":
                    psram_code = words[2] >> 13 & 7  # PSRAM_CAP（esp_efuse_table.csv：BLOCK1の77ビット目から3ビット）
            except Exception as x:
                RAW(f"efuse block1 failed: {type(x).__name__} {x}")
        elif name == "ESP32":
            try:
                words = [e.read_efuse(i) for i in range(7)]  # BLOCK0。鍵の入る区画は読まない
            except Exception as x:
                RAW(f"efuse block0 failed: {type(x).__name__} {x}")
        RAW("efuse " + (" ".join(f"{w:08X}" for w in words) or "none"))
        RAW(f"features {feats}")
        inpkg = [f for f in feats if "Embedded Flash" in f and not f.startswith("No ")]
        try:
            log("フラッシュメモリを調べています…")
            bad = ((0, 0), (0xFF, 0xFFFF))
            try:  # まずチップ内蔵ROMだけで読む
                ec.attach_flash(e)
                man, dev, fs = ec._get_flash_info(e, cache=False)
                RAW(f"flash id (ROM) {man:02X} {dev:04X} {fs}")
            except Exception as x:
                RAW(f"flash id (ROM) failed: {type(x).__name__} {x}")
                man, dev, fs = 0, 0, None
            if (man, dev) in bad:  # だめなら補助プログラムをRAMに送って読む（電源を切れば消える）
                e = ec.run_stub(e)
                ec.attach_flash(e)
                man, dev, fs = ec._get_flash_info(e, cache=False)
                RAW(f"flash id (stub) {man:02X} {dev:04X} {fs}")
            raw = (man, dev)
            if raw in bad:
                r.add("フラッシュ", "応答なし（未搭載か、配線が標準と異なる）", UNK)
            else:
                r.add("フラッシュ容量", (fs or "容量コード未登録").replace("MB", " MB").replace("KB", " KB"), READ if fs else UNK)
                r.add("フラッシュの位置", *flash_place(name, feats))
                r.add("フラッシュID", jedec(man, f"0x{dev:04X}", recorded_vendor(inpkg[0]) if inpkg else ""))
        except Exception as x:
            r.add("フラッシュ容量", f"読み出し失敗（{x}）", UNK)
        for row in psram_rows(name, desc, feats, psram_code):
            r.add(*row)
        return r
    finally:
        try:
            ec.reset_chip(e, "hard-reset")
        except Exception:
            pass
        try:
            e._port.close()
        except Exception:
            pass


def say(**m):
    OUT.write(json.dumps(m) + "\n")
    OUT.flush()


def RAW(s):
    say(raw=s)


if __name__ == "__main__":
    try:
        r = read(sys.argv[1], lambda s: say(log=s), int(sys.argv[2]))
        say(result={"chip": r.chip, "uid": r.uid, "notes": r.notes, "rows": [[x.label, x.value, x.kind] for x in r.rows]})
    except Exception as x:
        import traceback
        for f in traceback.extract_tb(x.__traceback__)[-6:]:
            RAW(f"at {os.path.basename(f.filename)}:{f.lineno} {f.name}")
        say(error=str(x) or type(x).__name__)
