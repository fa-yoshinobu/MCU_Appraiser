"""PCにつながっているUSB機器の一覧を作る（機器には何も送らない）。"""
import os
import re
import string
import sys

import serial.tools.list_ports

from .model import Dev, VENDORS

WIN = sys.platform == "win32"


def _win_usb():
    """SetupAPIで接続中のUSB機器を列挙し、機器自身が名乗る製品名も取る。"""
    import ctypes as C
    from ctypes import wintypes as W

    class GUID(C.Structure):
        _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]

    class DEVINFO(C.Structure):
        _fields_ = [("cb", W.DWORD), ("guid", GUID), ("inst", W.DWORD), ("res", C.c_size_t)]

    class PROPKEY(C.Structure):
        _fields_ = [("fmt", GUID), ("pid", W.DWORD)]

    s = C.WinDLL("setupapi", use_last_error=True)
    s.SetupDiGetClassDevsW.restype = C.c_void_p
    s.SetupDiGetClassDevsW.argtypes = [C.c_void_p, W.LPCWSTR, W.HWND, W.DWORD]
    s.SetupDiEnumDeviceInfo.argtypes = [C.c_void_p, W.DWORD, C.POINTER(DEVINFO)]
    s.SetupDiGetDeviceInstanceIdW.argtypes = [C.c_void_p, C.POINTER(DEVINFO), W.LPWSTR, W.DWORD, C.c_void_p]
    s.SetupDiDestroyDeviceInfoList.argtypes = [C.c_void_p]
    getprop = getattr(s, "SetupDiGetDevicePropertyW", None)
    bus_desc = PROPKEY(GUID(0x540B947E, 0x8B40, 0x45BC, (C.c_ubyte * 8)(0xA8, 0xA2, 0x6A, 0x0B, 0x89, 0x4C, 0xBD, 0xA2)), 4)
    h = s.SetupDiGetClassDevsW(None, "USB", None, 0x2 | 0x4)  # PRESENT | ALLCLASSES
    if not h or h == C.c_void_p(-1).value:
        return []
    out = []
    i = 0
    try:
        while True:
            info = DEVINFO()
            info.cb = C.sizeof(DEVINFO)
            if not s.SetupDiEnumDeviceInfo(h, i, C.byref(info)):
                break
            i += 1
            buf = C.create_unicode_buffer(512)
            if not s.SetupDiGetDeviceInstanceIdW(h, C.byref(info), buf, 512, None):
                continue
            inst = buf.value
            m = re.match(r"USB\\VID_([0-9A-F]{4})&PID_([0-9A-F]{4})\\(.*)$", inst, re.I)
            if not m:
                continue  # ハブや複合機器の子(MI_xx)は除く
            name = ""
            if getprop:
                typ = W.DWORD()
                nb = C.create_unicode_buffer(512)
                try:
                    if getprop(C.c_void_p(h), C.byref(info), C.byref(bus_desc), C.byref(typ), nb, 1024, None, 0):
                        name = nb.value
                except OSError:
                    pass
            tail = m[3]
            out.append(Dev(int(m[1], 16), int(m[2], 16), "" if "&" in tail else tail, name, inst=tail))
    finally:
        s.SetupDiDestroyDeviceInfoList(h)
    return out


def _libusb():
    from .usbio import usb_all
    out = []
    for d in usb_all():
        name = ser = ""
        try:
            import usb.util
            name = usb.util.get_string(d, d.iProduct) or "" if d.iProduct else ""
            ser = usb.util.get_string(d, d.iSerialNumber) or "" if d.iSerialNumber else ""
        except Exception:
            pass
        out.append(Dev(d.idVendor, d.idProduct, ser, name, inst=f"{d.bus}-{d.address}"))
    return out


def uf2_drives():
    """INFO_UF2.TXT を持つドライブを探す。"""
    roots = []
    if WIN:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetErrorMode(1)  # 「ディスクを挿入してください」を出さない
        mask = k.GetLogicalDrives()
        for n, c in enumerate(string.ascii_uppercase):
            if mask >> n & 1 and k.GetDriveTypeW(f"{c}:\\") == 2:  # REMOVABLE
                roots.append(f"{c}:\\")
    else:
        for base in ("/media", "/run/media", "/Volumes"):
            for p, dirs, _ in os.walk(base):
                roots += [os.path.join(p, d) for d in dirs]
                if p.count(os.sep) > 3:
                    dirs[:] = []
    extra = os.environ.get("MCUID_UF2_DIR")
    if extra:
        roots.append(extra)
    return [r for r in roots if os.path.isfile(os.path.join(r, "INFO_UF2.TXT"))]


# 一覧に出す価値のあるVID。これ以外はCOMポートやUF2ドライブがある時だけ出す
MCU_VIDS = set(VENDORS) - {0x0403, 0x067B, 0x10C4}
NOT_MCU = {(0x0483, 0x2016), (0x1A86, 0x7523)}


def scan(ports=None, usb=None, drives=None):
    ports = list(serial.tools.list_ports.comports()) if ports is None else ports
    if usb is None:
        try:
            usb = _win_usb() if WIN else _libusb()
        except Exception:
            usb = []
    drives = uf2_drives() if drives is None else drives
    out, used = [], set()
    for p in ports:
        if p.vid is None:
            continue
        ser = p.serial_number or ""
        if "&" in ser:
            ser = ""
        hit = [u for u in usb if (u.vid, u.pid) == (p.vid, p.pid) and (not ser or not u.serial or u.serial.upper() == ser.upper())]
        name = p.product or ""
        if hit:
            used.update(id(u) for u in hit)
            name = name or hit[0].product
            ser = ser or (hit[0].serial if len(hit) == 1 else "")
        if ser and any(d.port and d.vid == p.vid and d.pid == p.pid and d.serial == ser for d in out):
            continue  # 1台で複数COMを持つ機器は1件にまとめる
        out.append(Dev(p.vid, p.pid, ser, name, port=p.device))
    for u in usb:
        if id(u) not in used and u.vid in MCU_VIDS:
            out.append(u)
    # UF2ドライブ：持ち主を1台に絞れる時だけ結び付け、絞れなければ独立した1件として出す
    rest = [d for d in drives if not _is_rp_rom(d)]
    owners = [d for d in out if is_uf2_boot(d)]
    if len(rest) == 1 and len(owners) == 1:
        owners[0].drive = rest[0]
    else:
        out += [Dev(0, 0, product="UF2ドライブ", drive=r) for r in rest]
    return out


def is_uf2_boot(d):
    """UF2ブートローダー動作中と分かっているUSB ID（通常動作時は 0x80xx になる）"""
    return (d.vid == 0x2886 and d.pid < 0x8000 and d.pid not in (0x0046, 0x0056)) or (d.vid == 0x239A and d.pid < 0x8000)


def _is_rp_rom(drive):
    info = read_info(drive)
    return info.get("Board-ID", "") in ("RPI-RP2", "RP2350")


def read_info(drive):
    out = {}
    try:
        with open(os.path.join(drive, "INFO_UF2.TXT"), encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f.read(2048).splitlines()):
                if ":" in line:
                    k, v = line.split(":", 1)
                    out[k.strip()] = v.strip()
                elif i == 0:
                    out["_boot"] = line.strip()
    except OSError:
        pass
    return out
