"""ESP系の読み出し役。本体とは別のプログラムとして動き、結果をJSONで1行ずつ書き出す。
SPDX-License-Identifier: MIT（呼び出している esptool は GPL-2.0-or-later）"""
import json
import os
import sys

OUT = sys.stdout
sys.stdout = open(os.devnull, "w", encoding="utf-8")  # esptoolの表示を混ぜない
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcuid.flashid import jedec
from mcuid.model import Result, READ, SPEC, UNK

ESP_SRAM = {"ESP32": "520 KB", "ESP32-S2": "320 KB", "ESP32-S3": "512 KB", "ESP32-C2": "272 KB", "ESP32-C3": "400 KB",
            "ESP32-C6": "512 KB（別に低電力用16 KB）", "ESP32-H2": "320 KB"}
ESP_NO_PSRAM = {"ESP8266", "ESP32-C2", "ESP32-C3", "ESP32-C6", "ESP32-H2"}


def read(port, log, attempts):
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
        inpkg = [f for f in feats if "Embedded Flash" in f and not f.startswith("No ")]
        try:
            log("フラッシュメモリを調べています…")
            bad = ((0, 0), (0xFF, 0xFFFF))
            try:  # まずチップ内蔵ROMだけで読む
                ec.attach_flash(e)
                man, dev, fs = ec._get_flash_info(e, cache=False)
            except Exception:
                man, dev, fs = 0, 0, None
            if (man, dev) in bad:  # だめなら補助プログラムをRAMに送って読む（電源を切れば消える）
                e = ec.run_stub(e)
                ec.attach_flash(e)
                man, dev, fs = ec._get_flash_info(e, cache=False)
            raw = (man, dev)
            if raw in bad:
                r.add("フラッシュ", "応答なし（未搭載か、配線が標準と異なる）", UNK)
            else:
                r.add("フラッシュ容量", (fs or "容量コード未登録").replace("MB", " MB").replace("KB", " KB"), READ if fs else UNK)
                if inpkg and inpkg[0].startswith("Unknown"):
                    r.add("フラッシュの位置", "内蔵か外付けか判定できません", UNK)
                else:
                    r.add("フラッシュの位置", "チップ内蔵" if inpkg else "外付け（内蔵フラッシュの記録なし）")
                r.add("フラッシュID", jedec(man, f"0x{dev:04X}"))
        except Exception as x:
            r.add("フラッシュ容量", f"読み出し失敗（{x}）", UNK)
        ps = [f for f in feats if "PSRAM" in f and not f.startswith("No ")]
        if ps:
            r.add("PSRAM（チップ内蔵）", "あり（容量コード未登録）" if "Unknown" in ps[0] else ps[0].replace("Embedded PSRAM", "").strip() or "あり（容量の記録なし）")
        elif name in ESP_NO_PSRAM:
            r.add("PSRAM", "非対応のチップ", SPEC)
        else:
            r.add("PSRAM（チップ内蔵）", "内蔵の記録なし")
            r.add("PSRAM（外付け）", "USB経由では有無を確認できません", UNK)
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


if __name__ == "__main__":
    try:
        r = read(sys.argv[1], lambda s: say(log=s), int(sys.argv[2]))
        say(result={"chip": r.chip, "uid": r.uid, "notes": r.notes, "rows": [[x.label, x.value, x.kind] for x in r.rows]})
    except Exception as x:
        say(error=str(x) or type(x).__name__)
