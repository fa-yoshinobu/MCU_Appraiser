"""専用ドライバのないUSB機器から、Windows標準のUSBハブ経由で記述子だけを読む（機器の状態は変えない）。"""
import struct
import sys
import time

from . import trace

NODE_INFO, CONN_INFO, GET_DESC = 0x220408, 0x220448, 0x220410  # usbioctl.h
HUB_GUID = "{f18a0e88-c30c-11d0-8815-00a0c906bed8}"


def _hubs():
    """接続中のUSBハブを順に開き、ioctl(番号, 送る内容) → 返った内容 / None を渡す"""
    if sys.platform != "win32":
        return
    import ctypes as C
    from ctypes import wintypes as W
    cm, k, ole = C.WinDLL("cfgmgr32"), C.WinDLL("kernel32", use_last_error=True), C.WinDLL("ole32")
    guid = (C.c_ubyte * 16)()
    ole.CLSIDFromString(C.c_wchar_p(HUB_GUID), guid)
    n = W.ULONG()
    if cm.CM_Get_Device_Interface_List_SizeW(C.byref(n), guid, None, 0) or n.value < 2:
        return
    buf = C.create_unicode_buffer(n.value)
    if cm.CM_Get_Device_Interface_ListW(guid, None, buf, n, 0):
        return
    k.CreateFileW.restype = C.c_void_p
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
    k.DeviceIoControl.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, W.DWORD, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
    k.CloseHandle.argtypes = [C.c_void_p]
    for path in filter(None, buf[:].split("\0")):
        h = k.CreateFileW(path, 0x40000000, 2, None, 3, 0, None)  # GENERIC_WRITE, SHARE_WRITE, OPEN_EXISTING
        if not h or h == C.c_void_p(-1).value:
            continue

        def ioctl(code, data, h=h):
            b, got = C.create_string_buffer(data, len(data)), W.DWORD()
            ok = k.DeviceIoControl(h, code, b, len(data), b, len(data), C.byref(got), None)
            return b.raw[:got.value] if ok else None
        try:
            yield ioctl
        finally:
            k.CloseHandle(h)


def _desc(ioctl, port, typ, idx, lang, n):
    for retry in range(3):
        b = ioctl(GET_DESC, struct.pack("<IBBHHH", port, 0x80, 6, typ << 8 | idx, lang, n) + bytes(n))
        trace.add(f"hub desc {typ:02X} {idx:02X}", b[12:] if b else "none")
        if b and len(b) >= 14 and b[13] == typ:
            return b[12:]
        time.sleep(0.05)
    return b""


def _string(ioctl, port, idx, lang):
    b = _desc(ioctl, port, 3, idx, lang, 255) if idx else b""
    return b[2:b[0]].decode("utf-16-le", "ignore").rstrip("\0") if b else ""


def _device(ioctl, port, dd):
    b = _desc(ioctl, port, 3, 0, 0, 255)
    lang = struct.unpack_from("<H", b, 2)[0] if len(b) >= 4 else 0x0409
    out = {"bcd": struct.unpack_from("<H", dd, 12)[0], "serial": _string(ioctl, port, dd[16], lang), "dfu": []}
    head = _desc(ioctl, port, 2, 0, 0, 9)
    if len(head) >= 4:
        c = _desc(ioctl, port, 2, 0, 0, struct.unpack_from("<H", head, 2)[0])
        i = 0
        while i + 1 < len(c) and c[i] >= 2:
            if c[i + 1] == 4 and c[i] >= 9 and i + 9 <= len(c) and c[i + 5:i + 7] == b"\xfe\x01":  # DFUの窓口
                out["dfu"].append(_string(ioctl, port, c[i + 8], lang))
            i += c[i]
    return out


def read(vid, pid, serial="", hubs=None):
    """{"bcd", "serial", "dfu": [窓口の名前…]}。見つからないか1台に絞れなければ None"""
    found = []
    for ioctl in hubs if hubs is not None else _hubs():
        b = ioctl(NODE_INFO, bytes(76))
        for port in range(1, b[6] + 1 if b and len(b) > 6 else 1):
            c = ioctl(CONN_INFO, struct.pack("<I", port) + bytes(31))
            if not c or len(c) < 35 or struct.unpack_from("<I", c, 31)[0] != 1:  # 1 = DeviceConnected
                continue
            dd = c[4:22]
            if struct.unpack_from("<HH", dd, 8) == (vid, pid):
                found.append(_device(ioctl, port, dd))
    if len(found) > 1 and serial:
        found = [f for f in found if f["serial"].upper() == serial.upper()]
    return found[0] if len(found) == 1 else None
