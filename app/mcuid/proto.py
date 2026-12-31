"""各社ブートローダーとの通信。どれも読み出しだけで、フラッシュの消去・書き込みは行わない。"""
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time

import serial
import usb.core
import usb.util

from . import data, trace, winhub
from .flashid import jedec
from .model import Result, Row, READ, SPEC, SELF, UNK, size
from .usbio import NoDriver, claim, open_dev


# ───────── Espressif ─────────
def esp(port, log, attempts=4, limit=90):
    """esptool（GPL）は組み込まず、別プロセスで動かして結果だけ受け取る"""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        exe = os.path.join(os.path.dirname(exe), "python.exe")
    w = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "esp_worker.py")
    p = subprocess.Popen([exe, "-I", "-u", w, port, str(attempts)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    late = []
    t = threading.Timer(limit, lambda: (late.append(1), p.kill()))
    t.start()
    try:
        for line in p.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if "log" in m:
                log(m["log"])
            elif "raw" in m:
                trace.add("esp", m["raw"])
            elif "error" in m:
                raise RuntimeError(m["error"])
            elif "result" in m:
                d = m["result"]
                r = Result(d["chip"], "Espressif", uid=d["uid"], notes=d["notes"], guide="Espressif", ok=True)
                for x in d["rows"]:
                    r.add(*x)
                p.wait(10)
                return r
        raise RuntimeError("時間内に応答がありませんでした" if late else "読み出しプログラムが途中で終了しました")
    finally:
        t.cancel()
        if p.poll() is None:
            p.kill()
        p.stdout.close()


# ───────── AVR ─────────
def avr_result(sig, boot, port_note=""):
    hits = data.AVR.get(tuple(sig), [])
    r = Result(maker="Microchip (AVR)", guide="Arduino・AVR")
    s = " ".join(f"{b:02X}" for b in sig)
    r.add("シグネチャ", s)
    if boot:
        r.add("ブートローダー", boot)
    if not hits:
        r.notes.append("登録のないシグネチャです。")
        return r
    names = [h[0] for h in hits if not h[0].startswith("ATA")]
    names = names or [hits[0][0]]
    r.ok = True
    r.chip = names[0] if len(names) == 1 else f"{names[0]} または互換品"
    r.rows.insert(0, Row("プロセッサ", names[0] if len(names) == 1 else " / ".join(names) + "（同じ番号のため区別不可）"))
    fl, ee, ram = hits[0][1:]
    r.add("内蔵フラッシュ", size(fl), SPEC)
    r.add("内蔵RAM", size(ram), SPEC)
    if ee:
        r.add("EEPROM", size(ee), SPEC)
    r.add("個体の固有番号", "この方法では読めません", UNK)
    r.notes.append("シグネチャはブートローダーが答えた値です。互換チップは純正と同じ値を返すことがあり、純正かどうかは判定できません。")
    return r


def _reset_pulse(s):
    s.dtr = s.rts = False
    time.sleep(0.05)
    s.dtr = s.rts = True
    time.sleep(0.05)


def avr_serial(port, log):
    """Uno/Nano系(STK500v1)とMega系(STK500v2)。AVRでなければ None"""
    for baud in (115200, 57600):
        log(f"Arduino(AVR)として接続を試しています…（{baud}bps）")
        with trace.port(serial.Serial(port, baud, timeout=0.25, write_timeout=1), b"\x14\x1b") as s:  # STK500v1 / v2 の返事の先頭
            _reset_pulse(s)
            time.sleep(0.25)
            s.reset_input_buffer()
            for _ in range(5):
                s.write(b"\x30\x20")
                if s.read(2) == b"\x14\x10":
                    time.sleep(0.05)
                    s.reset_input_buffer()
                    s.write(b"\x75\x20")
                    a = s.read(5)
                    if len(a) == 5 and a[0] == 0x14 and a[4] == 0x10 and a[1] == 0x1E:
                        s.write(b"\x51\x20")  # ブートローダーを抜けて元のプログラムへ
                        s.read(2)
                        return avr_result(a[1:4], f"STK500v1（{baud}bps）")
            if baud != 115200:
                continue
            _reset_pulse(s)
            time.sleep(0.25)
            s.reset_input_buffer()
            seq = 1
            for _ in range(3):
                b = _stk2(s, seq, b"\x01")
                seq += 1
                if b and b[:2] == b"\x01\x00":
                    sig = []
                    for i in range(3):
                        c = _stk2(s, seq, bytes([0x1D, 4, 4, 0, 0x30, 0, i, 0]))
                        seq += 1
                        if not c or len(c) < 6 or c[:2] != b"\x1d\x00":
                            break
                        sig.append(c[5])
                    if len(sig) == 3 and sig[0] == 0x1E:
                        _stk2(s, seq, b"\x11\x01\x01")  # LEAVE_PROGMODE
                        return avr_result(sig, "STK500v2")
    return None


def _stk2(s, seq, body):
    m = struct.pack(">BBHB", 0x1B, seq & 0xFF, len(body), 0x0E) + body
    x = 0
    for c in m:
        x ^= c
    s.write(m + bytes([x]))
    h = s.read(5)
    if len(h) < 5 or h[0] != 0x1B or h[4] != 0x0E:
        s.reset_input_buffer()
        return None
    n = h[2] << 8 | h[3]
    if n > 300:
        return None
    b = s.read(n + 1)
    x = 0
    for c in h + b:
        x ^= c
    return b[:-1] if len(b) == n + 1 and x == 0 else None


def touch1200(port):
    """1200bpsで開閉すると書き込みモードへ移る、という各社共通の取り決めを使う"""
    try:
        s = serial.Serial()
        s.port, s.baudrate, s.dtr = port, 1200, True
        s.open()
        time.sleep(0.1)
        s.dtr = False
        s.close()
    except (serial.SerialException, OSError):
        pass  # 切り替わった瞬間に切断されるとここに来る


def avr109(port):
    with trace.port(serial.Serial(port, 57600, timeout=1, write_timeout=1)) as s:
        s.write(b"S")
        idn = s.read(7)
        s.write(b"s")
        a = s.read(3)
        s.write(b"E")
        s.read(1)
    if len(a) != 3 or a[2] != 0x1E:
        return None
    return avr_result(a[::-1], idn.decode("ascii", "replace"))


def micronucleus(d):
    dev = open_dev(d.vid, d.pid)
    try:
        b = bytes(dev.ctrl_transfer(0xC0, 0, 0, 0, 8, 1000))
    except (usb.core.USBError, NotImplementedError) as e:
        raise NoDriver(str(e)) from e
    ver = f"micronucleus {dev.bcdDevice >> 8}.{dev.bcdDevice & 0xFF}"
    if len(b) >= 6 and dev.bcdDevice >> 8 >= 2:
        r = avr_result((0x1E, b[4], b[5]), ver)
    else:
        r = Result(maker="Microchip (AVR)", guide="ATtiny85（Digispark）")
        r.add("ブートローダー", ver)
        r.notes.append("この版のブートローダーはチップの番号を返しません。")
    if len(b) >= 4:
        r.add("書き込みに使える容量", f"{b[0] << 8 | b[1]} バイト")
    return r


# ───────── SAMD (SAM-BA) ─────────
def samd(port):
    with trace.port(serial.Serial(port, 115200, timeout=1, write_timeout=1)) as s:
        s.reset_input_buffer()
        s.write(b"N#")
        s.read(2)
        s.write(b"V#")
        time.sleep(0.1)
        ver = s.read(s.in_waiting or 1).decode("ascii", "replace").strip("\r\n\0 ")

        def rd(a):
            s.reset_input_buffer()
            s.write(b"w%08X,4#" % a)
            b = s.read(4)
            if len(b) != 4:
                raise RuntimeError("SAM-BAの応答がありません")
            return struct.unpack("<I", b)[0]

        did = rd(0x41002018)
        name = data.SAMD.get(did & 0xFFFF00FF)
        r = Result(maker="Microchip (SAM)", guide="Microchip SAMD21 / SAMD51")
        if name:
            r.ok, r.chip = True, name
            r.add("プロセッサ", name)
        rev = did >> 8 & 0xF
        r.add("デバイスID", f"0x{did:08X}")
        r.add("リビジョン", chr(65 + rev))
        fam = did >> 16
        if name:
            nv = rd(0x41004008)
            r.add("内蔵フラッシュ", size((nv & 0xFFFF) * (8 << (nv >> 16 & 7))))
            if fam == 0x1001:
                ram = {"15": 4, "16": 8, "17": 16, "18": 32}.get(re.search(r"D21[A-Z](\d\d)", name)[1])
                if ram:
                    r.add("内蔵RAM", f"{ram} KB", SPEC)
                ua = (0x0080A00C, 0x0080A040, 0x0080A044, 0x0080A048)
            else:
                ram = {"18": 128, "19": 192, "20": 256}.get(name[-3:-1])
                if ram and fam in (0x6006, 0x6181, 0x6183, 0x6184):
                    r.add("内蔵RAM", f"{ram} KB", SPEC)
                ua = (0x008061FC, 0x00806010, 0x00806014, 0x00806018) if fam >= 0x6000 else ()
            if ua:
                r.uid = "".join(f"{rd(a):08X}" for a in ua)
                r.add("固有番号", r.uid)
        else:
            r.notes.append("登録のないデバイスIDです。")
        if ver:
            r.add("ブートローダー", ver, SELF)
        r.add("外付けフラッシュ", "USB経由では有無を確認できません", UNK)
        try:
            s.write(b"W%08X,%08X#" % (0xE000ED0C, 0x05FA0004))  # 再起動して元のプログラムへ
            s.flush()
        except (serial.SerialException, OSError):
            pass
    return r


# ───────── Arduino Dueなど（SAM3 / SAM4 / SAMx7xの内蔵ROM） ─────────
def sam_rom(port):
    """IDの番地を読むだけ。存在しない番地を読むとチップが止まるため、CPUの種類を確かめてから進む（順序はBOSSAと同じ）"""
    with trace.port(serial.Serial(port, 115200, timeout=1, write_timeout=1)) as s:
        s.reset_input_buffer()
        s.write(b"N#")
        s.read(2)

        def rd(a):
            s.reset_input_buffer()
            s.write(b"w%08X,4#" % a)
            b = s.read(4)
            if len(b) != 4:
                raise RuntimeError("SAM-BAの応答がありません")
            return struct.unpack("<I", b)[0]

        r = Result(maker="Microchip (SAM)", guide="Arduino Due")
        cid = ext = 0
        if rd(0) >> 24 != 0xEA:  # 0xEA… は古いARM7 / ARM9
            core = rd(0xE000ED00) >> 4 & 0xFFF
            r.add("CPUコア", CORES.get(core, f"未登録（0x{core:03X}）"))
            if core in (0xC23, 0xC27) or core == 0xC24 and rd(4) >> 20 == 8:
                for base in (0x400E0740, 0x400E0940):
                    cid = rd(base)
                    if cid:
                        ext = rd(base + 4)
                        break
    name = data.SAM_CIDR.get(cid & 0x7FFFFFE0)
    if not name:
        r.add("プロセッサ", "登録のないチップです", UNK)
    else:
        r.ok, r.chip = True, name
        r.rows.insert(0, Row("プロセッサ", name))
        fl, ram = data.SAM_NVP.get(cid >> 8 & 15), data.SAM_RAM[cid >> 16 & 15]
        if fl:
            r.add("内蔵フラッシュ", size(fl * 1024))
        if cid >> 5 & 7 in (3, 7):
            r.add("内蔵RAM", size(ram * 1024))
    if cid:
        r.add("チップID", f"0x{cid:08X} / 0x{ext:08X}")
    r.add("個体の固有番号", "読むにはフラッシュ制御への命令が必要なため、読んでいません", UNK)
    return r


# ───────── Teensy ─────────
def _teensy_result(t, kind):
    board, chip, maker, fl, ext, ram = t
    r = Result(chip, maker, guide="Teensy", ok=True)
    r.add("プロセッサ", chip, kind).add("ボード名", board, kind)
    r.add("外付けフラッシュ容量" if ext else "内蔵フラッシュ", size(fl), SPEC)
    return r.add("内蔵RAM", size(ram), SPEC)


def _teensy_uid(r, n):
    if n not in (0, 100):  # 100は番号が書かれていない試作品
        r.uid = str(n)
        r.add("USBシリアル番号", r.uid)


def teensy_boot(d):
    """書き込みモード（HalfKay）。HIDの記述子だけを見て、機器には何も送らない"""
    import hid
    found = [h for h in hid.enumerate(d.vid, d.pid) if h["usage_page"] == 0xFF9C]
    trace.add("hid", " ".join(f"{h['usage_page']:04X}:{h['usage']:04X}" for h in found) or "none")
    if len(found) > 1 and d.serial:
        found = [h for h in found if (h["serial_number"] or "").upper() == d.serial.upper()]
    if len(found) > 1:
        raise RuntimeError("同じ種類の機器が複数つながっていて区別できません。1台だけにしてください")
    t = data.TEENSY_USAGE.get(found[0]["usage"]) if found else None
    if not t:
        return None
    r = _teensy_result(t, READ)
    s = found[0]["serial_number"] or ""
    if t[2] == "NXP" and re.fullmatch("[0-9A-Fa-f]{1,8}", s):  # AVRの版は個体の番号を持たない
        n = int(s, 16)
        _teensy_uid(r, n * 10 if n != 100 and n < 10000000 else n)  # 動作中に名乗る番号とそろえる
    r.notes.append("調べ終わったら挿し直すと、元のプログラムに戻ります。")
    return r


def teensy_run(d):
    """動作中のTeensyduino製プログラムが名乗る版数から機種を決める。機器には記述子を尋ねるだけ"""
    h = winhub.read(d.vid, d.pid, d.serial)
    t = data.TEENSY_BCD.get(h["bcd"]) if h else None
    if not t:
        return None
    r = _teensy_result(t, SELF)
    if h["serial"].isdecimal():
        _teensy_uid(r, int(h["serial"]))
    r.notes.append("動作中のプログラムが名乗った機種です。ボードのボタンを押してから調べると、ブートローダーから確かめられます。")
    return r


# ───────── Raspberry Pi (PICOBOOT) ─────────
RUID = bytes.fromhex(
    "02a006a1004a11e00d0000004b00000000000000000000000000000000000000000000000000000000000000"
    "8023f0b5174e9b0034686340c024a4002340154c2360c0241300640517001f4306d1c02332689b0093430f4a"
    "1360f0bd0825a76a3d40ac4602252f4208d0002a06d09f1a0d2f03d80778013a276601306546002de2d0002b"
    "e0d0276e013b0f700131dbe70c8001400c900140")  # picotool の flash_id.bin（BSD-3-Clause, Raspberry Pi）


class Picoboot:
    def __init__(self, d):
        self.dev = open_dev(d.vid, d.pid, d.serial)
        self.tok = 0
        cfg = self.dev.get_active_configuration()
        for i in cfg:
            if i.bInterfaceClass == 0xFF and i.bNumEndpoints == 2:
                self.i = i.bInterfaceNumber
                for e in i:
                    if e.bEndpointAddress & 0x80:
                        self.ein = e.bEndpointAddress
                    else:
                        self.eout = e.bEndpointAddress
                break
        else:
            raise RuntimeError("PICOBOOTが見つかりません")
        claim(self.dev, self.i)
        self.dev.ctrl_transfer(0x41, 0x41, 0, self.i, None, 1000)

    def cmd(self, cid, args=b"", n=0, out=b""):
        self.tok += 1
        ln = n or len(out)
        self.dev.write(self.eout, struct.pack("<IIBBHI16s", 0x431FD10B, self.tok, cid, len(args), 0, ln, args), 3000)
        r = b""
        if cid & 0x80:
            while len(r) < n:
                b = bytes(self.dev.read(self.ein, n - len(r), 5000))
                r += b
                if len(b) % 64:
                    break
            self.dev.write(self.eout, b"", 3000)
        else:
            if out:
                self.dev.write(self.eout, out, 5000)
            self.dev.read(self.ein, 64, 5000)
        return r

    def read(self, a, n):
        if 0x10000000 <= a < 0x20000000:  # フラッシュ＝利用者のプログラム
            trace.add("flash", f"{a:08X}+{n}")
            with trace.hidden():
                return self.cmd(0x84, struct.pack("<II", a, n), n)
        return self.cmd(0x84, struct.pack("<II", a, n), n)

    def close(self):
        usb.util.dispose_resources(self.dev)


def flash_guess(p):
    """先頭の内容が折り返して見える位置から容量を測る。空なら None"""
    first = p.read(0x10000000, 512)
    if first[:256] == first[256:]:
        return None
    n = 8 << 20
    while n >= 4096:
        if p.read(0x10000000 + n, 512) != first:
            break
        n >>= 1
    return n * 2


def rp(d, log):
    r, empty = _rp_read(d, log)
    if not r.chip.startswith("RP2350"):
        return r
    # 中身の折り返しから測る方法は、空だと測れず、同じ内容が2か所にあると小さく間違える。
    # RAMだけで動く確認用プログラムにフラッシュのIDを聞くほうが確かなので、そちらを優先する
    x = None
    try:
        x = ram_reader("RP2350", log)
    except (NoDriver, RuntimeError, OSError) as e:
        trace.error(e)
        _rp2350_restart(d)
    if x and x.uid.upper() == r.uid.upper():  # 同じチップと言い切れる時だけ使う
        i = next(i for i, v in enumerate(r.rows) if "フラッシュ容量" in v.label)
        r.rows[i:i + 1] = [v for v in x.rows if "フラッシュ" in v.label]
        r.notes.append("フラッシュが空なので、再起動するとBOOTSELモードに戻ります。" if empty else
                       "フラッシュのIDは、RAMだけで動く確認用プログラムで読みました。数秒後に自動で再起動します。")
    elif not empty:
        r.notes.append("フラッシュのIDを読めなかったため、容量は中身の折り返し位置から判定しました。実際より小さく出る場合があります。")
    return r


def _rp2350_restart(d):
    """確認用プログラムを使えなかった時に、元のプログラムへ戻す"""
    try:
        p = Picoboot(d)
    except (NoDriver, RuntimeError, usb.core.USBError):
        return
    try:
        p.cmd(0x0A, struct.pack("<IIII", 0x100, 300, 0, 0))
    except usb.core.USBError:
        pass
    finally:
        p.close()


def _rp_read(d, log):
    """→ (結果, フラッシュが空で容量を測れなかったか)"""
    empty = False
    r = Result(maker="Raspberry Pi", guide="Raspberry Pi RP2040 / RP2350")
    is2040 = d.pid == 0x0003 and d.vid == 0x2E8A
    log("BOOTSELモードのチップを読んでいます…")
    p = Picoboot(d)
    try:
        rom = p.read(0x13 & ~3, 4)[3]
        if is2040:
            r.chip, r.ok = "RP2040", True
            r.add("プロセッサ", "RP2040（Cortex-M0+ ×2）")
            rev = {1: "B0", 2: "B1", 3: "B2"}.get(rom)
        else:
            buf = p.cmd(0x8B, struct.pack("<BBHIII", 1, 0, 0, 0x1 | 0x8, 0, 0), 256)
            w = struct.unpack("<64I", buf)
            inc = w[1]
            if not inc & 1:
                raise RuntimeError("RP2350として応答しません")
            pkg = w[2]
            rev = {2: "A2", 3: "A3", 4: "A4"}.get(rom)
            if rom == 2:  # A2はパッケージ欄が誤っているため、OTPのGPIO数で判定
                g = struct.unpack("<H", p.cmd(0x8C, struct.pack("<HHB", NUM_GPIOS_ROW, 1, 1), 2))[0]
                kind = {30: "A", 48: "B"}.get(g)
            else:
                kind = "A" if pkg else "B"
            r.chip, r.ok = "RP2350" + (kind or ""), True
            r.add("プロセッサ", r.chip + "（Cortex-M33 ×2 / RISC-V ×2）")
            r.add("パッケージ", {"A": "QFN60（GPIO 30本）", "B": "QFN80（GPIO 48本）"}.get(kind, "不明"), READ if kind else UNK)
            r.uid = f"{w[4]:08X}{w[3]:08X}"
            r.add("固有番号（チップID）", r.uid)
        r.add("リビジョン", rev or f"未登録（ROM版 {rom}）", READ if rev else UNK)
        r.add("内蔵RAM", "264 KB" if is2040 else "520 KB", SPEC)
        if is2040:
            try:
                p.cmd(0x01, b"\x01")
                for op, n in ((0x9F, 4), (0x4B, 13)):
                    code = bytearray(RUID)
                    code[8] = n
                    code[12] = op
                    p.cmd(0x06)
                    p.cmd(0x05, struct.pack("<II", 0x15000000, len(code)), out=bytes(code))
                    p.cmd(0x08, struct.pack("<I", 0x15000000))
                    rx = p.read(0x15000000 + 28, 16)
                    if op == 0x9F:
                        jid = rx[1:4]
                    else:
                        r.uid = rx[5:13].hex().upper()
                if jid not in (b"\0\0\0", b"\xff\xff\xff"):
                    r.add("外付けフラッシュID", jedec(jid[0], f"0x{jid[1]:02X}{jid[2]:02X}"))
                    if 0x10 <= jid[2] <= 0x1A:
                        r.add("外付けフラッシュ容量", size(1 << jid[2]))
                r.add("固有番号（フラッシュのID）", r.uid)
            except (usb.core.USBError, struct.error):
                r.uid = ""
        if not any("フラッシュ容量" in x.label for x in r.rows):
            g = flash_guess(p)
            if g:
                r.add("外付けフラッシュ容量" if is2040 else "フラッシュ容量（QSPI）", size(g) + ("以上" if g >= 16 << 20 else ""))
            else:
                empty = True
                r.add("外付けフラッシュ容量" if is2040 else "フラッシュ容量（QSPI）", "中身が空のため測れません", UNK)
        if is2040:
            r.add("PSRAM", "標準では非対応", SPEC)
        else:
            r.add("PSRAM（外付け）", "BOOTSELモードでは有無を確認できません", UNK)
        if is2040:
            try:
                p.cmd(0x02, struct.pack("<III", 0, 0, 300))
            except usb.core.USBError:
                pass
        return r, empty
    finally:
        p.close()


# ドライバなしのRP2040と、RP2350：RAMだけで動く確認用プログラムを送り、USBシリアル番号の文字列で結果を受け取る
READER_TAG = "MCUA1"


def reader_result(serial):
    """"MCUA1"(RP2040) / "MCUB1"(RP2350) + ROM版1桁 + JEDEC ID 6桁 + 固有番号16桁"""
    m = re.fullmatch("MCUB1([0-9A-F])([0-9A-F]{6})([0-9A-F]{16})", (serial or "").upper())
    if m:
        return _reader_2350(int(m[1], 16), bytes.fromhex(m[2]), m[3])
    m = re.fullmatch(READER_TAG + r"([0-9A-F])([0-9A-F]{6})([0-9A-F]{16})", (serial or "").upper())
    if not m:
        return None
    r = Result("RP2040", "Raspberry Pi", guide="Raspberry Pi RP2040 / RP2350", ok=True)
    r.add("プロセッサ", "RP2040（Cortex-M0+ ×2）")
    rom, j = int(m[1], 16), bytes.fromhex(m[2])
    rev = {1: "B0", 2: "B1", 3: "B2"}.get(rom)
    r.add("リビジョン", rev or f"未登録（ROM版 {rom}）", READ if rev else UNK)
    r.add("内蔵RAM", "264 KB", SPEC)
    if j in (b"\0\0\0", b"\xff\xff\xff"):
        r.add("外付けフラッシュ", "応答なし（未搭載か、配線が標準と異なる）", UNK)
    else:
        r.add("外付けフラッシュID", jedec(j[0], f"0x{j[1]:02X}{j[2]:02X}"))
        if 0x10 <= j[2] <= 0x1A:
            r.add("外付けフラッシュ容量", size(1 << j[2]))
        else:
            r.add("外付けフラッシュ容量", "容量コード未登録", UNK)
        if m[3] not in ("0" * 16, "F" * 16):
            r.uid = m[3]
            r.add("固有番号（フラッシュのID）", r.uid)
    r.add("PSRAM", "標準では非対応", SPEC)
    r.notes.append("ドライバを使わず、RAMだけで動く確認用プログラムで読みました。数秒後に自動で再起動します。")
    return r


def _reader_2350(rom, j, uid):
    r = Result("RP2350", "Raspberry Pi", guide="Raspberry Pi RP2040 / RP2350", ok=True, uid=uid)
    r.add("プロセッサ", "RP2350（Cortex-M33 ×2 / RISC-V ×2）")
    r.add("固有番号（チップID）", uid)
    rev = {2: "A2", 3: "A3", 4: "A4"}.get(rom)
    r.add("リビジョン", rev or f"未登録（ROM版 {rom}）", READ if rev else UNK)
    r.add("内蔵RAM", "520 KB", SPEC)
    if j in (b"\0\0\0", b"\xff\xff\xff"):
        r.add("フラッシュ（QSPI）", "応答なし（未搭載か、配線が標準と異なる）", UNK)
    else:
        r.add("フラッシュID", jedec(j[0], f"0x{j[1]:02X}{j[2]:02X}"))
        known = 0x10 <= j[2] <= 0x1A
        r.add("フラッシュ容量（QSPI）", size(1 << j[2]) if known else "容量コード未登録", READ if known else UNK)
    r.notes.append("フラッシュのIDは、RAMだけで動く確認用プログラムで読みました。数秒後に自動で再起動します。")
    return r


def rp2040_reader(log, limit=15):
    return ram_reader("RPI-RP2", log, limit)


def ram_reader(board, log, limit=15):
    """board は書き込み用ドライブが名乗る Board-ID"""
    from . import usbscan
    end = time.time() + 6
    while True:  # 挿した直後はドライブが見えるまで少しかかる
        ds = [x for x in usbscan.uf2_drives() if usbscan.read_info(x).get("Board-ID") == board]
        if ds or time.time() > end:
            break
        time.sleep(0.4)
    if not ds:
        raise NoDriver(f"{board}ドライブが見つかりません")
    if len(ds) > 1:
        raise RuntimeError("同じ種類の機器が複数つながっていて区別できません。1台だけにしてください")
    trace.add("ram program", board)
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helper", {"RPI-RP2": "rp2040", "RP2350": "rp2350"}[board] + "_reader.uf2"), "rb") as f:
        prog = f.read()
    log("確認用プログラムをRAMに送っています…")
    try:
        with open(os.path.join(ds[0], "reader.uf2"), "wb") as f:
            f.write(prog)
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass  # 受け取った直後に再起動するので、書き終わりがエラーに見えることがある
    end = time.time() + limit
    while time.time() < end:
        for d in usbscan.scan():
            r = reader_result(d.serial)
            if r:
                trace.add("ram program reply", d.serial)
                return r
        time.sleep(0.3)
    raise RuntimeError("確認用プログラムから応答がありませんでした。挿し直してからもう一度試してください")


NUM_GPIOS_ROW = 0x18  # gen時に pico-sdk の otp_data.h と照合


# ───────── Nordic（nRF52840 Dongleなどの標準ブートローダー） ─────────
def nrf_dfu(port, serial_no=""):
    """「ハードウェアの版」(0x0A)だけを尋ねる。応答：60 0A 01 + part, variant, ROM, RAM, ページ"""
    with trace.port(serial.Serial(port, 115200, timeout=1, write_timeout=1)) as s:
        s.reset_input_buffer()
        s.write(b"\x0A\xC0")
        b = b""
        while len(b) < 64:
            c = s.read(1)
            if not c:
                break
            if c == b"\xC0":
                if b:
                    break
                continue
            b += c
    b = b.replace(b"\xDB\xDC", b"\xC0").replace(b"\xDB\xDD", b"\xDB")  # SLIPの置き換えを戻す
    if len(b) != 23 or b[:3] != b"\x60\x0A\x01":
        raise RuntimeError("Nordicのブートローダーが応答しません")
    part, var, rom, ram, _ = struct.unpack("<5I", b[3:])
    r = Result(f"nRF{part:X}", "Nordic Semiconductor", guide="Nordic nRF52840", ok=0x52800 <= part <= 0x528FF)
    if not r.ok:
        r.chip = ""
        r.add("プロセッサ", f"未登録（0x{part:08X}）")
        return r
    r.add("プロセッサ", r.chip)
    v = struct.pack(">I", var)
    r.add("版（variant）", v.decode("ascii") if all(32 < c < 127 for c in v) else "不明")
    r.add("内蔵フラッシュ", size(rom)).add("内蔵RAM", size(ram))
    if serial_no:
        r.uid = serial_no
        r.add("USBシリアル番号", serial_no)
    r.notes.append("調べ終わったら挿し直すと、元のプログラムに戻ります。")
    return r


# ───────── NXP（内蔵ROMのUSB HID） ─────────
def _nxp_props(d, tags):
    """プロパティ取得(0x07)だけを使う。{番号: [値…]}。答えなかったものは入らない"""
    import hid
    found = [h for h in hid.enumerate(d.vid, d.pid)]
    if len({h["serial_number"] for h in found}) > 1 and d.serial:
        found = [h for h in found if (h["serial_number"] or "").upper() == d.serial.upper()]
    if not found:
        raise RuntimeError("HIDの窓口が見つかりません")
    if len(found) > 1:
        raise RuntimeError("同じ種類の機器が複数つながっていて区別できません。1台だけにしてください")
    h, out = hid.device(), {}
    h.open_path(found[0]["path"])
    try:
        for t in tags:
            q = struct.pack("<BBH4BII", 1, 0, 12, 7, 0, 0, 2, t, 0)
            trace.add("hid out", q)
            if h.write(q) < 0:
                raise OSError("HID write failed")
            a = bytes(h.read(1024, 1000))
            trace.add("hid in", a)
            if len(a) < 12:
                raise RuntimeError("NXPのブートローダーが応答しません")
            n = a[7]
            if a[0] == 3 and a[4] == 0xA7 and n >= 2 and len(a) >= 8 + 4 * n:
                st, *v = struct.unpack_from(f"<{n}I", a, 8)
                if st == 0:
                    out[t] = v
    finally:
        h.close()
    return out


def nxp(d):
    name, asks = data.NXP_ROM[d.vid, d.pid]
    r = Result(name or "NXP（シリーズは特定できず）", "NXP", guide="NXP LPC55 / MCX / i.MX RT", ok=True)
    r.add("プロセッサ", f"{name}（内蔵ROMのUSB IDで判定）" if name else r.chip)
    got = {}
    if asks:
        try:
            got = _nxp_props(d, (0x01, 0x10, 0x04, 0x0F, 0x12))
        except (OSError, RuntimeError, ValueError) as e:
            trace.error(e)
            r.notes.append("ブートローダーに問い合わせできなかったため、USB IDで分かる範囲だけを表示しています。")
    if 0x10 in got:
        r.add("デバイスID", " ".join(f"0x{v:08X}" for v in got[0x10]))
    if got.get(0x04, [0])[0]:
        r.add("書き込みに使える容量", size(got[0x04][0]))
    else:
        r.add("内蔵フラッシュ", "このモードでは返されません", UNK)
    if got.get(0x0F, [0])[0]:
        r.add("内蔵RAM（ブートローダーの申告）", size(got[0x0F][0]), SELF)
    u = b"".join(struct.pack("<I", v) for v in got.get(0x12, []))
    if u.strip(b"\0") and u.strip(b"\xff"):
        r.uid = u.hex().upper()
        r.add("固有番号", r.uid)
    else:
        r.add("個体の固有番号", "このモードでは返されません", UNK)
    if 0x01 in got:
        v = got[0x01][0]
        r.add("ブートローダーの版", f"{v >> 16 & 255}.{v >> 8 & 255}.{v & 255}")
    r.notes.append("1つのUSB IDを複数の系統が共用しているため、型番までは分かりません。")
    r.notes.append("調べ終わったら挿し直すと、元のプログラムに戻ります。")
    return r


# ───────── STM32ほか (DfuSe) ─────────
DBGMCU = (0xE0042000, 0x40015800, 0x44024000, 0xE0044000, 0x5C001000)


class Dfu:
    def __init__(self, d):
        self.dev = open_dev(d.vid, d.pid, d.serial)
        self.alts = []
        for i in self.dev.get_active_configuration():
            if i.bInterfaceClass == 0xFE and i.bInterfaceSubClass == 1:
                self.alts.append(i)
        if not self.alts:
            raise RuntimeError("DFUの窓口が見つかりません")
        self.i, self.alt = self.alts[0].bInterfaceNumber, 0
        claim(self.dev, self.i)
        self.names = []
        for a in self.alts:
            try:
                self.names.append(usb.util.get_string(self.dev, a.iInterface) or "")
            except Exception:
                self.names.append("")

    def status(self):
        b = bytes(self.dev.ctrl_transfer(0xA1, 3, 0, self.i, 6, 2000))
        return b[0], b[4], b[1] | b[2] << 8 | b[3] << 16

    def idle(self):
        for _ in range(5):
            st, state, _ = self.status()
            if state == 2:
                return
            self.dev.ctrl_transfer(0x21, 4 if state == 10 else 6, 0, self.i, None, 2000)  # CLRSTATUS / ABORT
        raise RuntimeError("DFUが待機状態に戻りません")

    def read(self, addr, n):
        """読めない番地なら None。0x21(番地指定)とアップロードだけを使う"""
        try:
            self.idle()
            self.dev.ctrl_transfer(0x21, 1, 0, self.i, b"\x21" + struct.pack("<I", addr), 2000)
            st, state, wait = self.status()
            time.sleep(min(wait, 500) / 1000)
            st, state, _ = self.status()
            if st or state == 10:
                self.idle()
                return None
            self.idle()
            b = bytes(self.dev.ctrl_transfer(0xA1, 2, 2, self.i, n, 2000))
            self.idle()
            return b if len(b) == n else None
        except usb.core.USBError:
            try:
                self.idle()
            except (usb.core.USBError, RuntimeError):
                pass
            return None

    def read_any(self, addr, n):
        """標準の窓口で読めなければ、OTP用の窓口に切り替えてもう一度だけ読む"""
        b = self.read(addr, n)
        otp = [a.bAlternateSetting for a, s in zip(self.alts, self.names) if "OTP" in s]
        if b or not otp:
            return b
        try:
            self.dev.set_interface_altsetting(self.i, otp[0])
            b = self.read(addr, n)
            self.dev.set_interface_altsetting(self.i, self.alts[0].bAlternateSetting)
        except usb.core.USBError:
            pass
        return b

    def close(self):
        usb.util.dispose_resources(self.dev)


def parse_map(s):
    """'@Internal Flash  /0x08000000/04*016Kg,01*064Kg' → [(名前, 番地, バイト数)…]。番地は複数並ぶことがある"""
    m = re.match(r"@([^/]+?)\s*(/0x.+)$", s)
    out = []
    for a, body in re.findall(r"/0x([0-9A-Fa-f]+)\s*/([^/]+)", m[2]) if m else []:
        n = 0
        for c, z, u in re.findall(r"(\d+)\*(\d+)([ KMB])", body):
            n += int(c) * int(z) * {"K": 1024, "M": 1 << 20}.get(u, 1)
        if n:
            out.append((m[1], int(a, 16), n))
    return out


def stm32_from(rd, r):
    """rd(番地, バイト数)でIDを読み、シリーズ・容量・固有番号を埋める"""
    for a in DBGMCU:
        b = rd(a, 4)
        if not b:
            continue
        v = struct.unpack("<I", b)[0]
        did = v & 0xFFF
        if did in data.STM32_FIXED:
            name, ua, fl, ram = data.STM32_FIXED[did]
            ub = rd(ua, 12)
            if not ub or ub in (b"\xff" * 12, b"\0" * 12):
                continue  # 容量欄で確かめられないので、固有番号まで読めた時だけ採用する
            r.ok, r.chip, r.uid = True, name + " 系", ub.hex().upper()
            r.add("プロセッサ", r.chip)
            r.add("デバイスID", f"0x{did:03X}")
            r.add("リビジョンID", f"0x{v >> 16:04X}")
            r.add("内蔵フラッシュ", size(fl), SPEC)
            r.add("内蔵RAM", f"シリーズの代表値 {size(ram)}（型番で異なる場合あり）", SPEC)
            r.add("固有番号（UID）", r.uid)
            return True
        if did not in data.STM32:
            continue
        name, freg, ram = data.STM32[did]
        name = name.replace("_", "/")
        name = name if name.startswith("STM32") else "STM32" + name
        fb = rd(freg & ~3, 4)
        fk = struct.unpack("<I", fb)[0] >> (8 * (freg & 3)) & 0xFFFF if fb else 0
        if not fb or not 4 <= fk <= 8192:
            continue  # 容量欄がありえない値なら、番地違いとみなして採用しない
        r.ok, r.chip = True, name + " 系"
        r.add("プロセッサ", name + " 系")
        r.add("デバイスID", f"0x{did:03X}")
        r.add("リビジョンID", f"0x{v >> 16:04X}")
        r.add("内蔵フラッシュ", size(fk * 1024))
        r.add("内蔵RAM", f"シリーズの代表値 {size(ram)}（型番で異なる場合あり）", SPEC)
        ub = rd(data.STM32_UID.get(freg, 0), 12) if freg in data.STM32_UID else None
        if ub and ub not in (b"\xff" * 12, b"\0" * 12):
            r.uid = ub.hex().upper()
            r.add("固有番号（UID）", r.uid)
        return True
    return False


DFU_FAMILY = {0x0483: ("STMicroelectronics", "STM32または互換品"), 0x28E9: ("GigaDevice", "GD32"), 0x2E3C: ("Artery", "AT32")}


def _is_main_flash(m):
    return "flash" in m[0].lower() and 0x08000000 <= m[1] < 0x09000000


def _flash_total(names):
    """申告された内蔵フラッシュの合計。同じ番地が重ねて申告されたときは二重に数えない。大きさが食い違えば None"""
    got = {}
    for m in (m for n in names for m in parse_map(n)):
        if _is_main_flash(m) and got.setdefault(m[1], m[2]) != m[2]:
            return None
    return sum(got.values())


def h5_direct(rd, r):
    """STM32H5の容量欄と固有番号（番地はCMSISのFLASHSIZE_BASE / UID_BASE）。読めて、値がありえる時だけ採用する"""
    b = rd(0x08FFF80C, 4)
    k = struct.unpack("<H", b[:2])[0] if b else 0
    if k not in (128, 256, 512, 1024, 2048, 4096):
        return False
    r.add("内蔵フラッシュ", size(k * 1024))
    u = rd(0x08FFF800, 12)
    if u and u not in (b"\xff" * 12, b"\0" * 12):
        r.uid = u.hex().upper()
        r.add("固有番号（UID）", r.uid)
    return True


def dfu_result(d, names, bcd, rd=None, others=None, rd_h5=None):
    """rd がなければ、ブートローダーが名乗っている内容だけで結果を作る。others は別の方法で読んだ同じ申告"""
    maker, fam = DFU_FAMILY.get(d.vid, ("", ""))
    r = Result(maker=maker, guide="STM32（ST）と互換品")
    found = stm32_from(rd, r) if rd and d.vid == 0x0483 else False
    maps = [m for n in names for m in parse_map(n)]
    direct = False
    if not found:
        at = {m[1] for m in maps}
        if d.vid == 0x0483 and {0x08FFF000, 0x40022050} <= at:
            # OTPとオプションバイトがこの組み合わせになるのは、ST公式のCMSIS定義ではSTM32H5だけ（C5はOTP、H7A3/H7RSはFLASHの番地が違う）
            r.ok, r.chip = True, "STM32H5 系"
            r.add("プロセッサ", r.chip, SELF)
            r.add("型番", "このチップのDFUからは読み出せません" if rd else "ドライバなしでは読み出せません", UNK)
            r.notes.append("シリーズ名は、ブートローダーが申告したメモリの番地をST公式の定義と照らし合わせて判定しました。")
            direct = bool(rd) and h5_direct(rd_h5 or rd, r)
        elif fam:
            r.ok, r.chip = True, fam + "（シリーズは特定できず）"
            r.add("プロセッサ", r.chip)
            r.add("シリーズ・型番", "このチップのDFUからは読み出せません" if rd else "ドライバなしでは読み出せません", UNK)
        flash = _flash_total(names)
        other = _flash_total(others) if others else flash
        raw = list(dict.fromkeys(n for n in [*names, *(others or [])] if any(map(_is_main_flash, parse_map(n)))))
        if not rd:
            # 実機（STM32H562RG、1 MB）で、この経路だけ2 MBになった例がある。確かめられない値は容量として出さない
            if raw:
                r.add("内蔵フラッシュ（DFU申告）", "ドライバなしでは確かめられません", UNK)
        elif flash is None or other != flash:
            if not direct:
                r.add("内蔵フラッシュ（DFU申告）", "申告が読むたびに食い違うため判断できません", UNK)
        elif flash and not direct:
            r.add("内蔵フラッシュ（DFU申告）", size(flash), SELF)
        for n in raw:
            r.add("フラッシュの申告（原文）", n, SELF)
        if rd and flash and other == flash and not direct:
            r.notes.append("内蔵フラッシュの値はブートローダーの申告です。シリーズ共通の値を返すチップがあり、実際の容量と違う場合があります。")
    if d.serial:
        r.uid = r.uid or d.serial
        r.add("USBシリアル番号", d.serial)
    r.add("ブートローダーの版", f"0x{bcd:04X}")
    for m in maps:
        if not _is_main_flash(m):
            r.add("メモリ領域（DFU申告）", f"{m[0]}：0x{m[1]:08X}, {size(m[2])}", SELF)
    r.add("外付けメモリ", "USB経由では有無を確認できません", UNK)
    r.notes.append("調べ終わったら、BOOTを戻してRESETを押すと元のプログラムに戻ります。")
    return r


def dfu(d, log):
    log("DFUモードのチップを読んでいます…")
    try:
        p = Dfu(d)
    except NoDriver:
        try:
            h = winhub.read(d.vid, d.pid, d.serial)
        except Exception:
            h = None
        if not h or not h["dfu"]:
            raise
        r = dfu_result(d, h["dfu"], h["bcd"])
        r.notes.insert(0, "専用ドライバがないため、Windowsの標準機能で読める範囲だけを表示しています。ドライバを入れると、型番や固有番号も読める場合があります（「つなぎ方」タブの『ドライバが必要と出たとき』）。")
        return r
    try:
        try:
            h = winhub.read(d.vid, d.pid, d.serial)
        except Exception:
            h = None
        return dfu_result(d, p.names, p.dev.bcdDevice, p.read, h and h["dfu"], p.read_any)
    finally:
        p.close()


# ───────── Renesas RA（内蔵USBブート） ─────────
def ra_boot(port):
    def pkt(cmd, dat=b""):
        n = len(dat) + 1
        body = bytes([n >> 8, n & 0xFF, cmd]) + dat
        return b"\x01" + body + bytes([-sum(body) & 0xFF, 3])

    with trace.port(serial.Serial(port, 9600, timeout=0.5, write_timeout=1)) as s:
        def ask(cmd, dat=b""):
            s.reset_input_buffer()
            s.write(pkt(cmd, dat))
            h = s.read(4)
            if len(h) < 4 or h[0] != 0x81:
                return None
            n = (h[1] << 8 | h[2]) - 1
            b = s.read(n + 2)
            if len(b) != n + 2 or b[-1] != 3 or (sum(h[1:]) + sum(b[:-1])) & 0xFF or h[3] & 0x80:
                return None
            return b[:-2]

        if ask(0x00) is None:
            for _ in range(20):
                s.write(b"\x55")
                if s.read(1) == b"\xC3":
                    break
            else:
                raise RuntimeError("ルネサスのブートプログラムが応答しません")
        sig = ask(0x3A)
        if not sig or len(sig) < 12:
            raise RuntimeError("チップ情報を取得できません")
        _sci, _rmb, _noa, typ, bfv = struct.unpack(">IIBBH", sig[:12])
        r = Result(maker="Renesas", guide="ルネサス RA4M1 など", ok=True)
        series = {2: "RA2 / RA4 シリーズ", 3: "RA6 シリーズ"}.get(typ)
        r.chip = "Renesas RA" + (f"（{series}）" if series else "")
        r.add("プロセッサ", r.chip)
        r.add("ブートプログラムの版", f"{bfv >> 8}.{bfv & 0xFF}")
        for k in range(4):
            a = ask(0x3B, bytes([k]))
            if not a or len(a) < 9:
                continue
            koa, sad, ead = struct.unpack(">BII", a[:9])
            if ead <= sad:
                continue
            nm = "内蔵フラッシュ（プログラム）" if sad < 0x01000000 else "データフラッシュ" if 0x08000000 <= sad < 0x50000000 else f"領域（0x{sad:08X}）"
            r.add(nm, size(ead - sad + 1))
        r.add("詳しい型番・固有番号", "このモードでは返されません", UNK)
        r.add("内蔵RAM", "このモードでは返されません", UNK)
        r.notes.append("プログラム用256 KB＋データ用8 KBならRA4M1の構成と一致しますが、同じ構成の別品種もあるため断定はしません。")
        r.notes.append("調べ終わったらRESETを押すか挿し直すと、元のプログラムに戻ります。")
        return r


# ───────── WCH（USB ISP） ─────────
class _WchUsb:
    def __init__(self, d):
        self.dll = None
        try:
            self.dev = open_dev(d.vid, d.pid)
            claim(self.dev, 0)
        except NoDriver:
            import ctypes
            try:
                self.dll = ctypes.WinDLL("CH375DLL64.dll")  # WCH公式ツールを入れたPCならある
            except (OSError, AttributeError):
                raise NoDriver("WCHのUSBドライバがありません")
            self.dll.CH375OpenDevice.restype = ctypes.c_void_p
            if self.dll.CH375OpenDevice(0) in (None, ctypes.c_void_p(-1).value, 0xFFFFFFFF):
                raise NoDriver("WCHドライバで開けません")

    def ask(self, b):
        if self.dll:
            import ctypes
            buf = ctypes.create_string_buffer(b, 64)
            n = ctypes.c_ulong(len(b))
            self.dll.CH375WriteData(0, buf, ctypes.byref(n))
            buf = ctypes.create_string_buffer(64)
            n = ctypes.c_ulong(64)
            self.dll.CH375ReadData(0, buf, ctypes.byref(n))
            a = buf.raw[:n.value]
        else:
            self.dev.write(2, b, 3000)
            a = bytes(self.dev.read(0x82, 64, 3000))
        if len(a) < 4 or a[0] != b[0] or a[1] not in (0, 0x82):
            raise RuntimeError("WCHのブートローダーが応答しません")
        return a[4:4 + (a[2] | a[3] << 8)]

    def close(self):
        if self.dll:
            self.dll.CH375CloseDevice(0)
        else:
            usb.util.dispose_resources(self.dev)


def wch(d):
    p = _WchUsb(d)
    try:
        cid, typ = p.ask(b"\xA1\x12\x00\x00\x00MCU ISP & WCH.CN")[:2]
        hits = data.WCH.get((typ, cid), [])
        series = data.WCH_SERIES.get(typ)
        r = Result(maker="WCH", guide="WCH CH32 / CH5xx")
        if hits:
            r.ok = True
            r.chip = " / ".join(h[0] for h in hits)
            r.add("プロセッサ", r.chip)
        elif series:
            r.ok, r.chip = True, series + "（型番は未登録）"
            r.add("プロセッサ", r.chip)
        r.add("チップID / 種別", f"0x{cid:02X} / 0x{typ:02X}")
        c = p.ask(b"\xA7\x02\x00\x1F\x00")
        if len(c) >= 18:
            r.add("ブートローダーの版", f"{c[14]:x}{c[15]:x}.{c[16]:x}{c[17]:x}")
            u = c[18:18 + (4 if typ == 0x11 else 8)]
            if u:
                r.uid = u.hex().upper()
                r.add("固有番号（UID）", r.uid)
        fl = {h[1] for h in hits}
        if len(fl) == 1 and None not in fl:
            r.add("内蔵フラッシュ", size(fl.pop()), SPEC)
        else:
            r.add("内蔵フラッシュ", "このモードでは返されません", UNK)
        r.add("内蔵RAM", "このモードでは返されません", UNK)
        r.notes.append("調べ終わったら挿し直すと、元のプログラムに戻ります。")
        return r
    finally:
        p.close()


# ───────── UF2ドライブ ─────────
def uf2(drive, d=None):
    from .usbscan import read_info
    info = read_info(drive)
    trace.add("INFO_UF2.TXT", info)
    r = Result(guide="Nordic nRF52840")
    bid, model = info.get("Board-ID", ""), info.get("Model", "")
    fam = None
    try:
        with open(os.path.join(drive, "CURRENT.UF2"), "rb") as f:
            b = f.read(512)
        if len(b) == 512 and b[:8] == b"UF2\n\x57\x51\x5D\x9E" and struct.unpack_from("<I", b, 8)[0] & 0x2000:
            fam = struct.unpack_from("<I", b, 28)[0]
    except OSError:
        pass
    m = re.search(r"(nRF5\w{4,5}|SAM[DE]\d\d\w*|STM32\w+|CH32\w+|ESP32\w*|RP2\d{3}|RA\dM\d)", bid + " " + model, re.I)
    if fam in data.UF2:
        r.ok, r.chip = True, data.UF2[fam]
        r.add("プロセッサ", f"{r.chip}（UF2ファミリーID 0x{fam:08X}）", SELF)
    elif m:
        r.ok, r.chip = True, m[1]
        r.add("プロセッサ", m[1], SELF)
    up = r.chip.upper()
    if "NRF52840" in up:
        r.maker = "Nordic Semiconductor"
        r.add("内蔵フラッシュ", "1 MB", SPEC).add("内蔵RAM", "256 KB", SPEC)
    elif "NRF52833" in up:
        r.maker = "Nordic Semiconductor"
        r.add("内蔵フラッシュ", "512 KB", SPEC).add("内蔵RAM", "128 KB", SPEC)
    elif "SAM" in up:
        r.maker, r.guide = "Microchip (SAM)", "Microchip SAMD21 / SAMD51"
    elif "STM32" in up:
        r.maker, r.guide = "STMicroelectronics", "STM32（ST）と互換品"
    elif "CH32" in up:
        r.maker, r.guide = "WCH", "WCH CH32 / CH5xx"
    elif "ESP" in up:
        r.maker, r.guide = "Espressif", "Espressif"
    if model:
        r.add("ボード名", model, SELF)
    if bid:
        r.add("ボードID", bid, SELF)
    if info.get("Flash Size"):
        r.add("フラッシュ容量", info["Flash Size"], SELF)
    if info.get("SoftDevice"):
        r.add("SoftDevice", info["SoftDevice"], SELF)
    if info.get("_boot"):
        r.add("ブートローダー", info["_boot"], SELF)
    if d is not None and d.serial:
        r.uid = d.serial
        r.add("USBシリアル番号", d.serial, SELF)
    r.add("外付けフラッシュ", "USB経由では有無を確認できません", UNK)
    r.notes.append("チップ本体ではなく、ブートローダーが名乗った内容です。書き換えられたボードでは実物と異なる場合があります。")
    r.notes.append("RESETを1回押すか挿し直すと、元のプログラムに戻ります。")
    return r


# ───────── 基板上のデバッガ経由（SWD） ─────────
def swd_probes():
    from pyocd.probe.aggregator import DebugProbeAggregator
    return DebugProbeAggregator.get_all_connected_probes()


def swd(probe, log):
    """コアは止めず、書き込み・消去・保護解除もしない。IDの番地を読むだけ"""
    from pyocd.core import exceptions
    from pyocd.core.session import Session
    from pyocd.coresight.ap import APv1Address, AccessPort, MEM_AP
    log("基板上のデバッガ経由で読んでいます…")
    ses = Session(probe, no_config=True, options={"target_override": "cortex_m", "auto_unlock": False,
                                                  "connect_mode": "attach", "warning.cortex_m_default": False})
    dp = ses.target.dp
    probe.session = ses
    probe.open()
    try:
        probe.set_clock(1000000)
        dp.connect()
        idr = dp.dpidr.idr
        tid = None
        if dp.dpidr.version >= 2:
            try:
                tid = dp.read_dp(0x24)
            except exceptions.Error:
                pass
        mem = None
        for n in range(4):
            try:
                a = AccessPort.create(dp, APv1Address(n))
                a.init()
                if isinstance(a, MEM_AP):
                    a.read32(0xE000ED00)
                    mem = a
                    break
            except exceptions.Error:
                try:
                    dp.clear_sticky_err()
                except exceptions.Error:
                    pass

        def rd(addr, n):
            try:
                b = b"".join(struct.pack("<I", mem.read32(addr + i)) for i in range(0, n, 4))
                trace.add(f"swd {addr:08X}", b)
                return b
            except exceptions.Error as x:
                trace.add(f"swd {addr:08X}", type(x).__name__)
                try:
                    dp.clear_sticky_err()
                except exceptions.Error:
                    pass
                return None

        return swd_decode(rd if mem else None, idr, tid)
    finally:
        try:
            dp.disconnect()
        except Exception:
            pass
        probe.close()


CORES = {0xC20: "Cortex-M0", 0xC60: "Cortex-M0+", 0xC23: "Cortex-M3", 0xC24: "Cortex-M4", 0xC27: "Cortex-M7", 0xD20: "Cortex-M23",
         0xD21: "Cortex-M33", 0xD22: "Cortex-M55", 0xD23: "Cortex-M85"}


def _jep(cont, idc):
    n = data.JEP106.get((cont, idc))
    return n or f"未登録（{cont}-0x{idc:02X}）"


def swd_decode(rd, idr, tid):
    r = Result(guide="nRF54 / MG24 / Nucleo")
    r.add("デバッグポートID", f"0x{idr:08X}")
    if tid:
        r.add("ターゲットID", f"0x{tid:08X}（{_jep(tid >> 8 & 0xF, tid >> 1 & 0x7F)}）")
    if rd is None:
        r.notes.append("読み出し保護がかかっているか、接続できないため、チップ内部を読めませんでした。保護の解除は中身が消えるため行いません。")
        return r

    def w(a):
        b = rd(a, 4)
        return struct.unpack("<I", b)[0] if b else None

    cpu = w(0xE000ED00)
    if cpu:
        r.add("CPUコア", CORES.get(cpu >> 4 & 0xFFF, f"未登録（0x{cpu:08X}）") + f" r{cpu >> 20 & 15}p{cpu & 15}")
    des = None
    pid = [w(0xE00FF000 + o) for o in (0xFE0, 0xFE4, 0xFE8, 0xFD0)]
    if None not in pid and pid[2] & 8:
        des = (pid[3] & 0xF, (pid[1] >> 4 & 0xF) | (pid[2] & 7) << 4)
        if des != (4, 0x3B):  # Arm標準のままなら製造元の手がかりにならない
            r.add("製造元コード（ROMテーブル）", f"{_jep(*des)}・品番 0x{pid[0] & 0xFF | (pid[1] & 0xF) << 8:03X}")

    def put(chip, maker):
        r.ok, r.chip, r.maker = True, chip, maker
        r.rows.insert(0, Row("プロセッサ", chip))

    def asc(v):
        s = struct.pack(">I", v)
        return s.decode("ascii") if v and all(32 < c < 127 for c in s) else ""

    # Nordic nRF52
    v = w(0x10000100)
    if v in (0x52805, 0x52810, 0x52811, 0x52820, 0x52832, 0x52833, 0x52840):
        put(f"nRF{v:X}", "Nordic Semiconductor")
        r.add("版（variant）", asc(w(0x10000104) or 0) or "不明")
        ram, fl = w(0x1000010C), w(0x10000110)
        if ram and ram < 0x10000:
            r.add("内蔵RAM", f"{ram} KB")
        if fl and fl < 0x10000:
            r.add("内蔵フラッシュ", f"{fl} KB")
        a, b = w(0x10000060), w(0x10000064)
        if a is not None and b is not None:
            r.uid = f"{b:08X}{a:08X}"
            r.add("固有番号", r.uid)
        return _ext(r)
    # Nordic nRF54L
    v = w(0x00FFC31C)
    n54 = {0x54B15: "nRF54L15", 0x54B10: "nRF54L10", 0x54B05: "nRF54L05", 0x054BC20A: "nRF54LM20A", 0x054BC20B: "nRF54LM20B"}
    if v in n54:
        put(n54[v], "Nordic Semiconductor")
        r.add("版（variant）", asc(w(0x00FFC320) or 0) or "不明")
        ram, fl = w(0x00FFC328), w(0x00FFC32C)
        if ram and ram < 0x10000:
            r.add("内蔵RAM", f"{ram} KB")
        if fl and fl < 0x10000:
            r.add("内蔵不揮発メモリ（RRAM）", f"{fl} KB")
        a, b = w(0x00FFC304), w(0x00FFC308)
        if a is not None and b is not None:
            r.uid = f"{b:08X}{a:08X}"
            r.add("固有番号", r.uid)
        return _ext(r)
    # Silicon Labs Series 2
    v, ms, pk = w(0x0FE08004), w(0x0FE0800C), w(0x0FE08010)
    if v and ms and pk and v != 0xFFFFFFFF and (v >> 24) < 6 and (v >> 16 & 0xFF) in range(21, 30) and (pk >> 8 & 0xFF) in (0x4A, 0x4C, 0x4D, 0x51):
        t = "FMBZxP"[v >> 24]
        n = v & 0xFFFF
        put(f"{'EFM32' if t == 'P' else 'EFR32'}{t}G{v >> 16 & 0xFF} {chr(65 + n // 1000)}{n % 1000:03d}", "Silicon Labs")
        r.add("内蔵フラッシュ", size((ms & 0xFFFF) * 1024))
        r.add("内蔵RAM", size((ms >> 16 & 0x7FF) * 1024))
        r.add("パッケージ", {0x4A: "WLCSP", 0x4C: "BGA", 0x4D: "QFN", 0x51: "QFP"}[pk >> 8 & 0xFF] + f" {pk >> 16 & 0xFF}ピン")
        lo, hi = w(0x0FE08048), w(0x0FE0804C)
        if lo is not None and hi is not None:
            r.uid = f"{hi:08X}{lo:08X}"
            r.add("固有番号（EUI-64）", r.uid)
        return _ext(r)
    # RP2040
    v = w(0x40000000)
    if v and v & 0x0FFFFFFF == 0x00002927:
        put("RP2040", "Raspberry Pi")
        r.add("チップID", f"0x{v:08X}")
        return _ext(r)
    # STM32と互換品
    if stm32_from(rd, r):
        row = [x for x in r.rows if x.label == "プロセッサ"][0]
        r.rows.remove(row)
        r.rows.insert(0, row)
        if des and des != (0, 0x20) and des != (4, 0x3B):
            r.maker = _jep(*des)
            r.chip = f"STM32互換品（製造元コード：{r.maker}）"
            row.value = f"{row.value}と同じIDを返すが、製造元コードがSTではない"
        elif des == (0, 0x20):
            r.maker = "STMicroelectronics"
        else:
            r.maker = "STMicroelectronics または互換品"
        return _ext(r)
    if des and des != (4, 0x3B):
        r.maker = _jep(*des)
    r.notes.append("コアとは通信できましたが、登録済みのどのチップとも一致しませんでした。")
    return r


def _ext(r):
    r.add("外付けフラッシュ・PSRAM", "この方法では有無を確認できません", UNK)
    return r
