"""機器ごとに、安全な手段だけを順に試して判別する。"""
import time

from . import data, guide, proto, trace, usbscan
from .model import Result, UNK, SELF, usb_vendor
from .usbio import NoDriver

BRIDGE = {(0x10C4, None), (0x0403, None), (0x067B, None), (0x1A86, 0x7523), (0x1A86, 0x5523), (0x1A86, 0x7522),
          (0x1A86, 0x55D2), (0x1A86, 0x55D3), (0x1A86, 0x55D4)}
ARDUINO = (0x2341, 0x2A03)
AVR_UART = {0x0001, 0x0010, 0x0042, 0x0043, 0x003B, 0x0044, 0x0242, 0x0243}
AVR_USB_RUN = {(0x2341, 0x8036), (0x2341, 0x8037), (0x2A03, 0x8036), (0x2A03, 0x8037), (0x1B4F, 0x9204), (0x1B4F, 0x9206), (0x1B4F, 0x9208)}
AVR_USB_BOOT = {(0x2341, 0x0036), (0x2341, 0x0037), (0x2A03, 0x0036), (0x2A03, 0x0037), (0x1B4F, 0x9203), (0x1B4F, 0x9205), (0x1B4F, 0x9207)}
NRF_RUN = {(0x2886, p) for p in (0x8044, 0x8045, 0x8064, 0x8065)}
NRF_BOOT = {(v, p & 0x7FFF) for v, p in NRF_RUN}
RA_NOTE = {(0x2341, 0x0069): "Arduino UNO R4 Minima", (0x2341, 0x0369): "Arduino UNO R4 Minima", (0x2341, 0x1002): "Arduino UNO R4 WiFi",
           (0x2341, 0x006D): "Arduino UNO R4 WiFi", (0x2341, 0x0074): "Arduino Nano R4", (0x2341, 0x0374): "Arduino Nano R4",
           (0x2886, 0x0049): "Seeed XIAO RA4M1"}
DUE = {(v, p) for v in ARDUINO for p in (0x003D, 0x003E)}
STLINK = {0x3744, 0x3748, 0x374A, 0x374B, 0x374D, 0x374E, 0x374F, 0x3752, 0x3753, 0x3754, 0x3755, 0x3757}
DFU = {(0x0483, 0xDF11), (0x28E9, 0x0189), (0x2E3C, 0xDF11)}


def _wait(pred, timeout):
    end = time.time() + timeout
    while time.time() < end:
        for d in usbscan.scan():
            if pred(d):
                time.sleep(0.6)  # Windowsが使えるようになるまで少し待つ
                return d
        time.sleep(0.3)
    return None


def _usb_only(d, why, g, chip="", maker=""):
    r = Result(maker=maker, guide=g)
    if chip:
        r.add("候補（USB名から）", chip, SELF)
    r.add("プロセッサ", "まだ読み出せていません", UNK)
    r.notes.append(why)
    return r


def identify(d, log=lambda s: None):
    """戻り値は必ず Result。分からなければ ok=False のまま返す"""
    trace.begin()
    trace.add("device", f"{d.usbid} port={d.port or '-'} drive={d.drive or '-'} serial={d.serial or '-'} product={d.product or '-'}")
    try:
        r = _route(d, log)
    except NoDriver as e:
        trace.error(e)
        g = guide.for_dev(d)
        r = _usb_only(d, "USB機器は見えていますが、Windowsのドライバの都合で開けませんでした。「つなぎ方」タブの『ドライバが必要と出たとき』を見てください。", g)
        _rom_id(d, r)
    except Exception as e:
        trace.error(e)
        msg = str(e) or type(e).__name__
        if "PermissionError" in msg or "Access is denied" in msg or "アクセスが拒否" in msg or "could not open port" in msg.lower():
            why = f"{d.port} を開けませんでした。Arduino IDEのシリアルモニタなど、同じポートを使っているソフトを閉じてください。"
        else:
            why = f"読み出しに失敗しました：{msg}"
        r = _usb_only(d, why, guide.for_dev(d))
        _rom_id(d, r)
    v = usb_vendor(d.vid)
    if d.vid:
        r.add("USB ID", d.usbid + (f"（{v}）" if v else ""))
    if d.product:
        r.add("USB製品名", d.product, SELF)
    if d.port:
        r.add("ポート", d.port)
    r.raw = trace.lines()
    return r


def _rom_id(d, r):
    """通信できなくても、書き換え不能な内蔵ROMのUSB IDだけで種類が決まるもの"""
    if (d.vid, d.pid) == (0x2E8A, 0x0003):
        r.rows = [x for x in r.rows if x.label != "プロセッサ"]
        r.ok, r.chip, r.maker = True, "RP2040", "Raspberry Pi"
        r.add("プロセッサ", "RP2040（内蔵ROMのUSB IDで判定）")
        r.add("外付けフラッシュ容量", "読めませんでした", UNK)


def _rp_boot(d, log):
    try:
        return proto.rp(d, log)
    except NoDriver:
        if d.pid != 0x0003:
            raise
    return proto.rp2040_reader(log)


def _samd(d):
    """SAM-BAで読む。UF2ドライブもあれば、ボード名を添える"""
    name = usbscan.read_info(d.drive).get("Model") if d.drive else ""  # 読み終わると再起動してドライブが消えるので先に見る
    try:
        r = proto.samd(d.port)
    except Exception as e:
        if not d.drive:
            raise
        trace.error(e)
        return proto.uf2(d.drive, d)
    return r.add("ボード名", name, SELF) if name else r


def _route(d, log):
    k = (d.vid, d.pid)
    G = guide
    r = proto.reader_result(d.serial)  # 確認用プログラムが動いている間の姿
    if r:
        return r
    if d.vid == 0 and d.drive:
        return proto.uf2(d.drive)
    # Espressif 内蔵USB
    if d.vid == 0x303A or k in ((0x2886, 0x0046), (0x2886, 0x0056), (0x2886, 0x8056)):
        if not d.port:
            return _usb_only(d, "COMポートが見えません。BOOTを押しながら挿し直してください。", G.ESP)
        return proto.esp(d.port, log)
    # Raspberry Pi
    if k in ((0x2E8A, 0x0003), (0x2E8A, 0x000F)):
        return _rp_boot(d, log)
    if (d.vid == 0x2E8A and d.pid not in (0x000C, 0x0004)) or k == (0x2886, 0x0058):
        if d.port:
            log("BOOTSELモードへ切り替えています…")
            before = {x.key for x in usbscan.scan() if (x.vid, x.pid) in ((0x2E8A, 3), (0x2E8A, 0xF))}
            proto.touch1200(d.port)
            n = _wait(lambda x: (x.vid, x.pid) in ((0x2E8A, 3), (0x2E8A, 0xF)) and x.key not in before, 6)
            if n:
                try:
                    r = _rp_boot(n, log)
                except NoDriver:
                    r = _usb_only(n, "BOOTSELモードに切り替わりましたが、ドライバの都合で中を読めませんでした。挿し直すと元のプログラムに戻ります。", G.RP)
                    _rom_id(n, r)
                return r
        return _usb_only(d, "自動でBOOTSELモードに切り替えられませんでした。BOOTを押しながら挿し直してください。", G.RP, "RP2040 または RP2350", "Raspberry Pi")
    # SAMD
    if k in data.SAMD_BOOT and d.port:
        return _samd(d)
    if k in data.SAMD21_RUN:  # 1200bpsで開くと、動作中のArduinoプログラムが自分の先頭を消してから再起動する（各社のReset.cpp）
        return _usb_only(d, "動作中は本体を読めません。自動で切り替えるとプログラムが消えるため、何も送っていません。RESETを素早く2回押してから調べてください。", G.SAMD, "SAMD21系", "Microchip (SAM)")
    if k in data.SAMD51_RUN and d.port:  # SAMD51はRAMに印を残して再起動するだけ
        log("ブートローダーへ切り替えています…")
        proto.touch1200(d.port)
        n = _wait(lambda x: x.vid == d.vid and (x.vid, x.pid) in data.SAMD_BOOT and x.port, 6)
        if n:
            return _samd(n)
        return _usb_only(d, "自動で切り替えられませんでした。RESETを素早く2回押してから調べてください。", G.SAMD, "SAMD51系")
    # Arduino Due。1200bpsで開くとプログラムが消えるため、自動では切り替えない
    if k == (0x03EB, 0x6124) and d.port:
        log("SAMの内蔵ブートローダーを読んでいます…")
        return proto.sam_rom(d.port)
    if k in DUE:
        return _usb_only(d, "動作中は本体を読めません。書き込みモードへ切り替えるとプログラムが消えるため、何も送っていません。", G.DUE, "SAM3X8E（Arduino DueのUSB ID）", "Microchip (SAM)")
    # Nordic標準ブートローダー
    if k == (0x1915, 0x521F) and d.port:
        log("Nordicのブートローダーを読んでいます…")
        return proto.nrf_dfu(d.port, d.serial)
    # NXP
    if k in data.NXP_ROM:
        log("NXPのブートローダーを読んでいます…")
        return proto.nxp(d)
    # Teensy
    if G.is_teensy(d):
        r = proto.teensy_boot(d) if d.pid == 0x0478 else proto.teensy_run(d)
        return r or _usb_only(d, "Teensyの機種を特定できませんでした。ボードのボタンを押してから、もう一度調べてください。", G.TEENSY)
    # AVR
    if k in AVR_USB_BOOT and d.port:
        r = proto.avr109(d.port)
        if r:
            return r
    if k in AVR_USB_RUN and d.port:
        log("ブートローダーへ切り替えています…")
        proto.touch1200(d.port)
        n = _wait(lambda x: (x.vid, x.pid) in AVR_USB_BOOT and x.port, 6)
        r = proto.avr109(n.port) if n else None
        return r or _usb_only(d, "自動で切り替えられませんでした。RESETを素早く2回押してから調べてください。", G.AVR, "ATmega32U4系")
    if d.vid in ARDUINO and d.pid in AVR_UART and d.port:
        r = proto.avr_serial(d.port, log)
        return r or _usb_only(d, "ブートローダーが応答しませんでした。", G.AVR)
    if k == (0x16D0, 0x0753):
        return proto.micronucleus(d)
    # Renesas
    if k == (0x045B, 0x0261) and d.port:
        log("ルネサスのブートモードを読んでいます…")
        return proto.ra_boot(d.port)
    if k in RA_NOTE:
        why = ("このボードのUSBは基板上のESP32-S3につながっているため、USB経由ではRA4M1本体を読めません。" if "WiFi" in RA_NOTE[k]
               else "通常動作中は本体の情報を読めません。BOOTモードにしてから調べてください。")
        return _usb_only(d, why, G.RA, f"RA4M1（{RA_NOTE[k]}のUSB ID）", "Renesas")
    # STM32ほかのDFU
    if k in DFU:
        return proto.dfu(d, log)
    if k == (0x0483, 0x5740):
        return _usb_only(d, "STM32用の標準USBシリアルとして動いています。通常動作中は本体を読めません。BOOT0を押しながら挿し直してください。", G.STM, "STM32系")
    # WCH
    if d.vid in (0x4348, 0x1A86) and d.pid == 0x55E0:
        log("WCHのブートローダーを読んでいます…")
        return proto.wch(d)
    if k == (0x2886, 0x8035):
        return _usb_only(d, "通常動作中は本体を読めません。Rボタンを押しながら挿し直してください。", G.WCH, "CH32X035（XIAOのUSB ID）", "WCH")
    # UF2ブートローダー
    if d.drive:
        return proto.uf2(d.drive, d)
    if k in NRF_RUN or k in NRF_BOOT:
        return _usb_only(d, "通常動作中は本体を読めません。RESETを素早く2回押すとドライブが現れ、読めるようになります。", G.NRF52, "nRF52840（XIAOのUSB ID）", "Nordic Semiconductor")
    if k == (0x2886, 0x00C5):
        return _usb_only(d, "通常動作中は本体を読めません。RESETを素早く2回押してから調べてください。", G.STM, "STM32C5（XIAOのUSB ID）", "STMicroelectronics")
    # 基板上のデバッガ
    if d.vid == 0x0483 and d.pid in STLINK or d.vid in (0x0D28, 0x2886) or "DAP" in d.product.upper():
        ps = proto.swd_probes()
        same = [p for p in ps if d.serial and (p.unique_id or "").upper() == d.serial.upper()] or (
            ps if len(ps) == 1 and (d.vid == 0x0483 or not d.serial and "DAP" in d.product.upper()) else [])  # 番号が合わないデバッガの結果は使わない
        if same:
            return proto.swd(same[0], log)
        if ps:
            return _usb_only(d, "デバッガが複数つながっていて区別できません。1台だけにしてください。", G.SWD)
    # USB-シリアル変換チップの先
    if ((d.vid, None) in BRIDGE or k in BRIDGE) and d.port:
        r = proto.avr_serial(d.port, log)
        if r:
            return r
        try:
            return proto.esp(d.port, log, attempts=3)
        except Exception:
            pass
        return _usb_only(d, "見えているのはUSB-シリアル変換チップで、その先のマイコンは応答しませんでした。ESP系ならBOOTを押しながらもう一度調べてください。", G.ESP)
    if d.vid == 0x16C0:
        return _usb_only(d, "多くの機器が使う共用のUSB IDです。型番を読み出す方法には対応していません。", G.OTHER)
    return _usb_only(d, "このUSB IDから安全に読み出す方法がないため、何も送っていません。BOOTモードにすると鑑定できる場合があります。", G.for_dev(d))
