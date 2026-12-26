"""メーカー別のつなぎ方。(見出し, 操作の要否, 手順)"""
ESP = "Espressif"
RP = "Raspberry Pi RP2040 / RP2350"
SAMD = "Microchip SAMD21 / SAMD51"
NRF52 = "Nordic nRF52840"
SWD = "nRF54 / MG24 / Nucleo"
RA = "ルネサス RA4M1 など"
STM = "STM32（ST）と互換品"
AVR = "Arduino・AVR"
TINY = "ATtiny85（Digispark）"
WCH = "WCH CH32 / CH55x"
DRIVER = "ドライバが必要と出たとき"
OTHER = "対応していないもの"

EASY, BOOT, MIX = "挿すだけ", "BOOT操作が必要", "ほぼ挿すだけ"

GUIDES = [
    (ESP, EASY, "ESP32 / S2 / S3 / C3 / C5 / C6 / H2 / ESP8266、XIAO ESP32シリーズ",
     ["USBで挿す。",
      "「鑑定する」を押す（自動なら待つだけ）。",
      "読めないとき：BOOT（基板により B や IO0）を押したままUSBを挿し、挿してから離す。もう一度「鑑定する」。",
      "終わったらRESETを1回押すか、挿し直す。"],
     "調べるとき、ボードは一度再起動します。"),
    (RP, MIX, "Raspberry Pi Pico / Pico 2、XIAO RP2040 / RP2350、互換ボード",
     ["まずUSBで挿して「鑑定する」。ArduinoやMicroPythonが動いていれば自動で切り替わる。",
      "切り替わらないとき：BOOT（BOOTSEL）を押したままUSBを挿し、挿してから離す。",
      "RPI-RP2 または RP2350 というドライブが出たら「鑑定する」。"],
     "読み終わると自動で元のプログラムに戻ります。RP2040では、RAMだけで動く小さな確認用プログラムを送って調べることがあります。フラッシュは書き換えません。"),
    (SAMD, MIX, "XIAO SAMD21、Arduino Zero系、Wio Terminal",
     ["USBで挿して「鑑定する」。自動で切り替わる。",
      "切り替わらないとき：RESETを素早く2回押す。XIAO SAMD21はボタンがないので、RSTパッドとGNDを素早く2回ショートする。"],
     "読み終わると自動で元のプログラムに戻ります。"),
    (NRF52, BOOT, "XIAO nRF52840 / Sense / Plus、nice!nano系",
     ["USBで挿す。",
      "RESETを素早く2回押す。",
      "USBドライブが現れたら「鑑定する」。"],
     "ブートローダーが名乗る内容を表示します。終わったらRESETを1回押すと戻ります。"),
    (SWD, EASY, "XIAO nRF54L15 / nRF54LM20A / MG24、ST-LINK付きのNucleo",
     ["USBで挿す。",
      "「鑑定する」を押す。基板上のデバッガ経由でチップを直接読む。"],
     "基板にデバッガが載っている版だけが対象です。XIAO nRF54LM20には載っていない版があり、その場合は読めません。"),
    (RA, BOOT, "XIAO RA4M1、Arduino UNO R4 Minima / Nano R4",
     ["XIAO RA4M1：BOOTを押したままUSBを挿し、挿してから離す。",
      "UNO R4 Minima / Nano R4：BOOTピンとGNDをジャンパ線でつないでからUSBを挿す。出ないときはRESETを素早く2回押す。",
      "「鑑定する」を押す。"],
     "UNO R4 WiFiはUSBが別のチップ（ESP32-S3）につながっているため、挿すだけではRA4M1本体を読めません。RX系（GR-CITRUSなど）はUSB名の表示だけです。"),
    (STM, BOOT, "Black Pill（F401/F411）、USB DFU対応のSTM32、XIAO STM32C5",
     ["BOOT0を押したままUSBを挿し、挿してから離す。ジャンパ式の基板はBOOT0を1側にして挿す。",
      "XIAO STM32C5：RESETを素早く2回押し、ドライブが現れるのを待つ。",
      "「鑑定する」を押す。"],
     "Blue Pill（STM32F103）は内蔵ブートローダーがUSBに対応していないため、USBケーブルだけでは読めません。ST-LINKをつなげば読めます。"),
    (AVR, EASY, "Uno / Nano（ATmega328P）、Mega（2560）、Leonardo / Pro Micro（32U4）",
     ["USBで挿す。",
      "「鑑定する」を押す。",
      "Pro Microで読めないとき：RESETを素早く2回押し、すぐに「鑑定する」。"],
     "調べるとき、ボードは一度再起動します。LGT8F328Pなどの互換チップは、純正と同じ番号を返すため区別できません。"),
    (TINY, EASY, "Digispark と互換ボード",
     ["「挿したら自動で鑑定」をオンにする。",
      "USBに挿す。起動直後の数秒だけ読めるので、先に挿してしまったら挿し直す。"],
     "専用ドライバが必要です。"),
    (WCH, BOOT, "XIAO CH32X035、CH32V203 / CH32V307、CH552などUSB付きのもの",
     ["一般のボード：BOOTを押したままUSBを挿し、挿してから離す。",
      "XIAO CH32X035：Rボタンを押したままUSBを挿し、ドライブが現れるのを待つ。",
      "「鑑定する」を押す。"],
     "CH32V003はUSB機能を持たないため、USBケーブルだけでは読めません。"),
    (DRIVER, "", "WCH、Digispark、STM32のDFUで出ることがあります",
     ["STM32のDFU：無料ツールZadig（約5 MB、インストール不要）で「WinUSB」を割り当てる。STM32CubeProgrammerを入れても一緒に入る。",
      "WCH：WCH公式の書き込みツール（WCHISPTool）を入れると一緒に入る。",
      "それ以外：無料ツールZadigで、その機器に「WinUSB」を割り当てる。"],
     "Zadigで別の機器（マウスやキーボードなど）を選ぶと使えなくなるので、USB IDがこのアプリの表示と同じことを確かめてください。"),
    (OTHER, "", "Teensy、LPC1768、Spresense、K210、BL616など",
     ["USB名とUSB IDだけを表示します。チップの種類は断定しません。"], ""),
]


def for_dev(d):
    if d.vid == 0x303A:
        return ESP
    if d.vid == 0x2E8A:
        return RP
    if d.vid == 0x045B:
        return RA
    if d.vid in (0x0483, 0x28E9, 0x2E3C):
        return STM
    if d.vid in (0x4348, 0x1A86) and d.pid == 0x55E0:
        return WCH
    if d.vid == 0x16D0:
        return TINY
    if d.vid in (0x2341, 0x2A03, 0x1B4F):
        return AVR
    if d.vid in (0x1A86, 0x10C4, 0x0403, 0x067B):
        return ESP
    if (d.vid, d.pid) in ((0x2886, 0x8044), (0x2886, 0x8045), (0x2886, 0x8064), (0x2886, 0x8065)):
        return NRF52
    return OTHER
