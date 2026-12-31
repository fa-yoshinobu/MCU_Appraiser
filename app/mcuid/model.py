"""結果の入れ物。値には必ず根拠(kind)を付ける。"""
from dataclasses import dataclass, field

READ = "読出"      # チップ・ブートローダーから実際に読めた値
SPEC = "仕様値"    # 型番が確定したうえでデータシートから引いた値（実測ではない）
SELF = "自己申告"  # USB名やUF2情報など、ボード側のソフトが名乗っている値
UNK = "不明"       # この方法では読めない


@dataclass
class Row:
    label: str
    value: str
    kind: str = READ


@dataclass
class Dev:
    """PCに見えているUSB機器ひとつ"""
    vid: int
    pid: int
    serial: str = ""
    product: str = ""
    port: str = ""
    drive: str = ""
    inst: str = ""

    @property
    def key(self):
        return f"{self.vid:04X}:{self.pid:04X}:{self.serial or self.inst}:{self.port}:{self.drive}"

    @property
    def usbid(self):
        return f"{self.vid:04X}:{self.pid:04X}"

    @property
    def title(self):
        where = self.port or self.drive or "USB"
        name = self.product or usb_vendor(self.vid) or "USB機器"
        return f"{where}  {name}"


@dataclass
class Result:
    chip: str = ""              # 空なら「特定できず」
    maker: str = ""
    rows: list = field(default_factory=list)
    uid: str = ""               # 個体を見分けるための番号
    notes: list = field(default_factory=list)
    guide: str = ""             # つなぎ方の見出し
    ok: bool = False            # チップの種類を特定できたか
    raw: list = field(default_factory=list)  # 不具合報告用の生の記録

    def add(self, label, value, kind=READ):
        self.rows.append(Row(label, str(value), kind))
        return self


VENDORS = {
    0x303A: "Espressif", 0x2E8A: "Raspberry Pi", 0x0483: "STMicroelectronics", 0x2886: "Seeed Studio",
    0x2341: "Arduino", 0x2A03: "Arduino", 0x239A: "Adafruit", 0x1A86: "WCH", 0x4348: "WCH",
    0x10C4: "Silicon Labs", 0x0403: "FTDI", 0x067B: "Prolific", 0x045B: "Renesas", 0x1915: "Nordic Semiconductor",
    0x0D28: "Arm (DAPLink)", 0x16C0: "共用VID（Teensyなど）", 0x16D0: "共用VID（Digisparkなど）", 0x1209: "共用VID（pid.codes）",
    0x28E9: "GigaDevice", 0x2E3C: "Artery", 0x1366: "SEGGER", 0x1B4F: "SparkFun", 0x03EB: "Microchip (Atmel)", 0x04D8: "Microchip",
    0x1FC9: "NXP", 0x15A2: "NXP (Freescale)",
}


def usb_vendor(vid):
    return VENDORS.get(vid, "")


def size(n):
    if n is None:
        return "不明"
    if n >= 1 << 20 and n % (1 << 19) == 0:
        v = n / (1 << 20)
        return f"{v:g} MB"
    if n >= 1024 and n % 1024 == 0:
        return f"{n // 1024} KB"
    return f"{n} バイト"
