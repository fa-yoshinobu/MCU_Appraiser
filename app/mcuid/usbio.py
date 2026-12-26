"""pyusb の共通処理"""
import errno

import usb.core
import usb.util

from . import trace


class NoDriver(Exception):
    """USB機器は見えているが、Windowsのドライバの都合で開けない"""


def backend():
    try:
        import libusb_package
        b = libusb_package.get_libusb1_backend()
        if b:
            return b
    except Exception:
        pass
    import usb.backend.libusb1
    return usb.backend.libusb1.get_backend()


def usb_all():
    return list(usb.core.find(find_all=True, backend=backend()) or [])


def open_dev(vid, pid, serial=""):
    c = [d for d in usb_all() if (d.idVendor, d.idProduct) == (vid, pid)]
    if not c:
        raise NoDriver("libusbから機器が見えません")
    if len(c) > 1 and serial:
        for d in c:
            try:
                if (usb.util.get_string(d, d.iSerialNumber) or "").upper() == serial.upper():
                    return trace.usb(d)
            except Exception:
                pass
    if len(c) > 1:
        raise RuntimeError("同じ種類の機器が複数つながっていて区別できません。1台だけにしてください")
    try:
        c[0].get_active_configuration()  # 使えるドライバがないと、Windowsではここで「Entity not found」になる
    except NotImplementedError as e:
        raise NoDriver(str(e)) from e
    except usb.core.USBError as e:
        if e.errno in (errno.ENOENT, errno.EACCES):
            raise NoDriver(str(e)) from e
        raise
    return trace.usb(c[0])


def claim(dev, intf):
    try:
        try:
            if dev.is_kernel_driver_active(intf):
                dev.detach_kernel_driver(intf)
        except (NotImplementedError, usb.core.USBError):
            pass
        usb.util.claim_interface(dev, intf)
    except (NotImplementedError, usb.core.USBError) as e:
        raise NoDriver(str(e)) from e
