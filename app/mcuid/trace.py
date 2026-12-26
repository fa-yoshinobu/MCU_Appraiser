"""不具合報告用に、鑑定中のやり取りを生のまま覚えておく（どこにも送らない）。
Keeps the raw exchange of one identification for bug reports. Nothing is sent anywhere."""
import contextlib
import os
import time
import traceback

SHOW, LINES = 64, 400  # 1行に出すバイト数と、覚えておく行数
_log, _t0, _hide = [], 0.0, 0


def begin():
    global _t0
    _log.clear()
    _t0 = time.time()


def lines():
    out = [f"{t:7.2f} {tag} {body}".rstrip() for t, tag, body in ((t, tag, _hex(b) if isinstance(b, (bytes, bytearray)) else b) for t, tag, b in _log)]
    return out[:LINES] + ([f"... {len(out) - LINES} more lines"] if len(out) > LINES else [])


def _hex(b):
    return f"[{len(b)}] " + bytes(b[:SHOW]).hex(" ") + (" ..." if len(b) > SHOW else "")


def add(tag, body=""):
    if _hide and isinstance(body, (bytes, bytearray)):
        body = f"[{len(body)}] (content not recorded)"
    # 1バイトずつの送受信は1行にまとめる
    if isinstance(body, (bytes, bytearray)) and _log and _log[-1][1] == tag and tag.startswith("serial") and isinstance(_log[-1][2], bytearray):
        _log[-1][2].extend(body)
        return
    _log.append((time.time() - _t0, tag, bytearray(body) if isinstance(body, (bytes, bytearray)) else str(body)))


@contextlib.contextmanager
def hidden():
    """この間のデータは長さだけ残す。ボードに書き込まれたプログラムの中身を報告に混ぜないため"""
    global _hide
    _hide += 1
    try:
        yield
    finally:
        _hide -= 1


def error(e):
    """利用者のフォルダー名が入らないよう、ファイル名だけにして残す"""
    add("error", f"{type(e).__name__}: {e}")
    for f in traceback.extract_tb(e.__traceback__)[-6:]:
        add("  at", f"{os.path.basename(f.filename)}:{f.lineno} {f.name}")


def _wrap(obj, name, before, after):
    real = getattr(obj, name)

    def call(*a, **k):
        if before:
            before(*a, **k)
        try:
            v = real(*a, **k)
        except Exception as e:
            add(f"{name} failed", f"{type(e).__name__}: {e}")
            raise
        if after:
            after(v, *a, **k)
        return v
    try:
        setattr(obj, name, call)
    except AttributeError:
        pass


def usb(dev):
    """pyusbの機器に記録を付ける"""
    def ctrl(v, rt, rq, val=0, idx=0, data=None, *a, **k):
        got = isinstance(v, int) or v is None
        body = b"" if got and (data is None or isinstance(data, int)) else bytes(data) if got else bytes(v)
        add(f"usb ctrl {rt:02X} {rq:02X} {val:04X} {getattr(idx, 'bInterfaceNumber', idx):04X}", body)
    for name, after in (("ctrl_transfer", ctrl), ("write", lambda v, ep, data, *a, **k: add(f"usb out {int(ep):02X}", bytes(data))),
                        ("read", lambda v, ep, *a, **k: add(f"usb in {int(ep):02X}", bytes(v)))):
        if hasattr(dev, name):
            _wrap(dev, name, None, after)
    return dev


def port(s, replies=None):
    """pyserialのポートに記録を付ける。replies（返事の先頭になり得るバイト）を渡すと、それ以外で始まる受信は長さだけ残す。
    相手がブートローダーでない時は、動作中のプログラムの出力が届くため"""
    def got(v, *a):
        if not v:
            return
        joined = _log and _log[-1][1] == "serial <" and isinstance(_log[-1][2], bytearray)
        if replies is None or joined or v[0] in replies:
            add("serial <", bytes(v))
        else:
            add("serial <", f"[{len(v)}] (output of the running program, not recorded)")
    add("port", f"{getattr(s, 'port', '')} {getattr(s, 'baudrate', '')}")
    if hasattr(s, "write"):
        _wrap(s, "write", None, lambda v, b, *a: add("serial >", bytes(b)))
    if hasattr(s, "read"):
        _wrap(s, "read", None, got)
    return s
