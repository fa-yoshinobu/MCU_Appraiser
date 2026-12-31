"""表示言語。内部の文言は日本語で持ち、表示の直前に tr() で英語へ置き換える。"""
import re

current = "ja"

# 完全一致
EN = {
    # 根拠
    "読出": "Read", "仕様値": "Datasheet", "自己申告": "Self-reported", "不明": "Unknown",
    # 項目名
    "プロセッサ": "Processor", "詳細な型・リビジョン": "Type and revision", "固有番号（MACアドレス）": "Unique ID (MAC address)", "機能": "Features",
    "水晶発振子": "Crystal", "内蔵RAM": "Internal RAM", "内蔵フラッシュ": "Internal flash", "フラッシュ": "Flash", "フラッシュ容量": "Flash size",
    "フラッシュの位置": "Flash location", "フラッシュID": "Flash ID", "PSRAM（チップ内蔵）": "PSRAM (in package)", "PSRAM（外付け）": "PSRAM (external)",
    "シグネチャ": "Signature", "個体の固有番号": "Unique ID", "ブートローダー": "Bootloader", "書き込みに使える容量": "Space for programs",
    "デバイスID": "Device ID", "リビジョン": "Revision", "リビジョンID": "Revision ID", "固有番号": "Unique ID", "外付けフラッシュ": "External flash",
    "パッケージ": "Package", "固有番号（チップID）": "Unique ID (chip ID)", "固有番号（フラッシュのID）": "Unique ID (from flash)",
    "外付けフラッシュID": "External flash ID", "外付けフラッシュ容量": "External flash size", "フラッシュ容量（QSPI）": "Flash size (QSPI)",
    "固有番号（UID）": "Unique ID (UID)", "シリーズ・型番": "Series and part number", "USBシリアル番号": "USB serial number", "ブートローダーの版": "Bootloader version",
    "メモリ領域（DFU申告）": "Memory region (DFU)", "外付けメモリ": "External memory", "ブートプログラムの版": "Boot program version",
    "内蔵フラッシュ（プログラム）": "Internal flash (code)", "データフラッシュ": "Data flash", "詳しい型番・固有番号": "Exact part number and unique ID",
    "チップID / 種別": "Chip ID / type", "ボード名": "Board name", "ボードID": "Board ID", "デバッグポートID": "Debug port ID", "ターゲットID": "Target ID",
    "CPUコア": "CPU core", "製造元コード（ROMテーブル）": "Manufacturer code (ROM table)", "版（variant）": "Variant", "内蔵不揮発メモリ（RRAM）": "Internal non-volatile memory (RRAM)",
    "固有番号（EUI-64）": "Unique ID (EUI-64)", "チップID": "Chip ID", "外付けフラッシュ・PSRAM": "External flash and PSRAM", "USB製品名": "USB product name", "ポート": "Port",
    "候補（USB名から）": "Likely chip (from USB ID)",
    # 値
    "512 KB（別に低電力用16 KB）": "512 KB (plus 16 KB low-power RAM)", "この方法では読めません": "Cannot be read this way", "USB経由では有無を確認できません": "Cannot be checked over USB",
    "この方法では有無を確認できません": "Cannot be checked this way", "このモードでは返されません": "Not reported in this mode", "標準では非対応": "Not supported as standard",
    "BOOTSELモードでは有無を確認できません": "Cannot be checked in BOOTSEL mode", "応答なし（未搭載か、配線が標準と異なる）": "No response (not fitted, or wired differently)",
    "あり（容量コード未登録）": "Present (size code not in the list)", "あり（容量の記録なし）": "Present (size not recorded)", "容量コード未登録": "Size code not in the list",
    "非対応のチップ": "Not supported by this chip", "内蔵の記録なし": "None recorded", "中身が空のため測れません": "Cannot be measured because the flash is empty",
    "シリーズ名は、ブートローダーが申告したメモリの番地をST公式の定義と照らし合わせて判定しました。":
        "The series was determined by matching the memory addresses reported by the bootloader with ST's official definitions.",
    "フラッシュが空なので、再起動するとBOOTSELモードに戻ります。": "The flash is empty, so the board returns to BOOTSEL mode after restarting.",
    "フラッシュのIDは、RAMだけで動く確認用プログラムで読みました。数秒後に自動で再起動します。":
        "The flash ID was read with a small RAM-only program. The board restarts by itself in a few seconds.",
    "フラッシュのIDを読めなかったため、容量は中身の折り返し位置から判定しました。実際より小さく出る場合があります。":
        "The flash ID could not be read, so the size was judged from where its contents repeat. It may be shown smaller than it really is.",
    "フラッシュ（QSPI）": "Flash (QSPI)", "型番": "Part number",
    "報告用データ": "Report data", "コピー": "Copy", "コピーしました": "Copied", "ファイルに保存": "Save to file", "保存しました": "Saved", "GitHubで報告": "Report on GitHub",
    "鑑定結果と、ボードとの生のやり取りです。自動では送信しません。": "The result and the raw exchange with the board. Nothing is sent automatically.",
    "ボードの固有番号（MACアドレスなど）が含まれます。プログラムの中身や、動作中の出力は含みません。":
        "It includes the board's unique ID, such as its MAC address. It does not include the program on the board or its output.",
    "ドライバなしでは確かめられません": "Cannot be confirmed without a driver", "フラッシュの申告（原文）": "Flash report (raw)",
    "申告が読むたびに食い違うため判断できません": "Reports differ between reads, so the size is unknown",
    "内蔵フラッシュ（DFU申告）": "Internal flash (DFU)", "ドライバなしでは読み出せません": "Cannot be read without a driver",
    "内蔵フラッシュの値はブートローダーの申告です。シリーズ共通の値を返すチップがあり、実際の容量と違う場合があります。":
        "The internal flash size is what the bootloader reports. Some chips return one value for the whole series, so the real size may differ.",
    "専用ドライバがないため、Windowsの標準機能で読める範囲だけを表示しています。ドライバを入れると、型番や固有番号も読める場合があります（「つなぎ方」タブの『ドライバが必要と出たとき』）。":
        "No dedicated driver is installed, so only what Windows itself can read is shown. With a driver, the part and unique ID may also be readable: see \"If a driver is needed\" on the How to connect tab.",
    "このチップのDFUからは読み出せません": "Cannot be read through this chip's DFU", "内蔵か外付けか判定できません": "Cannot tell whether it is in the package or external",
    "外付け（フラッシュを内蔵する型はない）": "External (no variant has in-package flash)", "あり（16 MB か 32 MB。型番で異なる）": "Yes (16 MB or 32 MB, depending on the part number)",
    "PSRAM容量コード（eFuse）": "PSRAM size code (eFuse)", "この機種の記録の読み方に対応していません": "Reading this chip's record is not supported",
    "768 KB（別に低電力用32 KB）": "768 KB (plus 32 KB low-power RAM)",
    "チップ内蔵": "In the chip package", "外付け（内蔵フラッシュの記録なし）": "External (no in-package flash recorded)",
    "QFN60（GPIO 30本）": "QFN60 (30 GPIOs)", "QFN80（GPIO 48本）": "QFN80 (48 GPIOs)", "まだ読み出せていません": "Not read yet",
    "RP2040（内蔵ROMのUSB IDで判定）": "RP2040 (identified by its boot ROM's USB ID)", 
    "RP2040（Cortex-M0+ ×2）": "RP2040 (2× Cortex-M0+)", "RP2040 または RP2350": "RP2040 or RP2350", "SAMD21系": "SAMD21 family", "STM32系": "STM32 family", "ATmega32U4系": "ATmega32U4 family",
    "CH32X035（XIAOのUSB ID）": "CH32X035 (XIAO USB ID)", "nRF52840（XIAOのUSB ID）": "nRF52840 (XIAO USB ID)", "STM32C5（XIAOのUSB ID）": "STM32C5 (XIAO USB ID)",
    "STMicroelectronics または互換品": "STMicroelectronics or compatible", "USB機器": "USB device", "UF2ドライブ": "UF2 drive",
    # 注意書き
    "シグネチャはブートローダーが答えた値です。互換チップは純正と同じ値を返すことがあり、純正かどうかは判定できません。":
        "The signature is what the bootloader answered. Compatible chips can return the same value as genuine ones, so this cannot tell you whether the chip is genuine.",
    "登録のないシグネチャです。": "This signature is not in the list.", "登録のないデバイスIDです。": "This device ID is not in the list.",
    "この版のブートローダーはチップの番号を返しません。": "This bootloader version does not report the chip's ID.",
    "チップ本体ではなく、ブートローダーが名乗った内容です。書き換えられたボードでは実物と異なる場合があります。":
        "This is what the bootloader says about itself, not something read from the chip. It can be wrong on a board whose bootloader was replaced.",
    "RESETを1回押すか挿し直すと、元のプログラムに戻ります。": "Press RESET once or replug the board to return to its program.",
    "調べ終わったら、BOOTを戻してRESETを押すと元のプログラムに戻ります。": "When you are done, set BOOT back and press RESET to return to its program.",
    "調べ終わったらRESETを押すか挿し直すと、元のプログラムに戻ります。": "When you are done, press RESET or replug the board to return to its program.",
    "調べ終わったら挿し直すと、元のプログラムに戻ります。": "When you are done, replug the board to return to its program.",
    "プログラム用256 KB＋データ用8 KBならRA4M1の構成と一致しますが、同じ構成の別品種もあるため断定はしません。":
        "256 KB of code flash plus 8 KB of data flash matches the RA4M1, but other parts share that layout, so the exact part is not confirmed.",
    "セキュアダウンロードモードのため、詳細は読み出せません。": "The chip is in secure download mode, so no details can be read.",
    "読み出し保護がかかっているか、接続できないため、チップ内部を読めませんでした。保護の解除は中身が消えるため行いません。":
        "The chip is read-protected or could not be reached, so nothing inside it could be read. Protection is never removed, because that would erase the chip.",
    "コアとは通信できましたが、登録済みのどのチップとも一致しませんでした。": "The core responded, but it matches no chip in the list.",
    "このUSB IDから安全に読み出す方法がないため、何も送っていません。BOOTモードにすると鑑定できる場合があります。":
        "There is no safe way to read this USB ID, so nothing was sent. It may be identifiable in BOOT mode.",
    "自動でBOOTSELモードに切り替えられませんでした。BOOTを押しながら挿し直してください。": "Could not switch to BOOTSEL mode automatically. Hold BOOT and replug the board.",
    "自動で切り替えられませんでした。RESETを素早く2回押してから調べてください。": "Could not switch automatically. Press RESET twice quickly, then identify again.",
    "このボードのUSBは基板上のESP32-S3につながっているため、USB経由ではRA4M1本体を読めません。":
        "This board's USB port goes to its ESP32-S3, so the RA4M1 itself cannot be read over USB.",
    "通常動作中は本体の情報を読めません。BOOTモードにしてから調べてください。": "The chip cannot be read while its program is running. Put it in BOOT mode, then identify again.",
    "STM32用の標準USBシリアルとして動いています。通常動作中は本体を読めません。BOOT0を押しながら挿し直してください。":
        "It is running as a standard STM32 USB serial port. The chip cannot be read while its program is running. Hold BOOT0 and replug the board.",
    "通常動作中は本体を読めません。Rボタンを押しながら挿し直してください。": "The chip cannot be read while its program is running. Hold the R button and replug the board.",
    "通常動作中は本体を読めません。RESETを素早く2回押すとドライブが現れ、読めるようになります。":
        "The chip cannot be read while its program is running. Press RESET twice quickly; a drive appears and the board becomes readable.",
    "通常動作中は本体を読めません。RESETを素早く2回押してから調べてください。": "The chip cannot be read while its program is running. Press RESET twice quickly, then identify again.",
    "見えているのはUSB-シリアル変換チップで、その先のマイコンは応答しませんでした。ESP系ならBOOTを押しながらもう一度調べてください。":
        "Only the USB-to-serial chip is visible; the microcontroller behind it did not respond. For an ESP board, hold BOOT and identify again.",
    "多くの機器が使う共用のUSB IDです。型番を読み出す方法には対応していません。": "This is a shared USB ID used by many devices. Reading the chip type is not supported.",
    "USB機器は見えていますが、Windowsのドライバの都合で開けませんでした。「つなぎ方」タブの『ドライバが必要と出たとき』を見てください。":
        "The USB device is visible, but Windows has no driver that lets the app open it. See \"If a driver is needed\" on the How to connect tab.",
    "COMポートが見えません。BOOTを押しながら挿し直してください。": "No COM port is visible. Hold BOOT and replug the board.",
    "ブートローダーが応答しませんでした。": "The bootloader did not respond.",
    "デバッガが複数つながっていて区別できません。1台だけにしてください。": "Several debug probes are connected and cannot be told apart. Leave only one connected.",
    "BOOTSELモードに切り替わりましたが、ドライバの都合で中を読めませんでした。挿し直すと元のプログラムに戻ります。":
        "The board switched to BOOTSEL mode, but without a driver its contents could not be read. Replug it to return to its program.",
    # エラー
    "DFUが待機状態に戻りません": "DFU did not return to idle", "PICOBOOTが見つかりません": "PICOBOOT interface not found", "DFUの窓口が見つかりません": "DFU interface not found",
    "チップ情報を取得できません": "Could not get the chip information", "WCHのブートローダーが応答しません": "The WCH bootloader did not respond", "SAM-BAの応答がありません": "No response from SAM-BA",
    "RP2350として応答しません": "The chip did not respond as an RP2350", "ルネサスのブートプログラムが応答しません": "The Renesas boot program did not respond",
    "WCHドライバで開けません": "Could not open the device with the WCH driver", "WCHのUSBドライバがありません": "The WCH USB driver is missing",
    "libusbから機器が見えません": "libusb cannot see the device", "同じ種類の機器が複数つながっていて区別できません。1台だけにしてください": "Several identical devices are connected and cannot be told apart. Leave only one connected",
    "時間内に応答がありませんでした": "No response in time", "読み出しプログラムが途中で終了しました": "The reader program stopped unexpectedly",
    # 進行表示
    "ESP系として接続を試しています…": "Trying to connect as an ESP chip…", "BOOTSELモードのチップを読んでいます…": "Reading the chip in BOOTSEL mode…", "DFUモードのチップを読んでいます…": "Reading the chip in DFU mode…",
    "基板上のデバッガ経由で読んでいます…": "Reading through the on-board debugger…", "フラッシュメモリを調べています…": "Checking the flash memory…", "ブートローダーへ切り替えています…": "Switching to the bootloader…",
    "ルネサスのブートモードを読んでいます…": "Reading Renesas boot mode…", "WCHのブートローダーを読んでいます…": "Reading the WCH bootloader…", "BOOTSELモードへ切り替えています…": "Switching to BOOTSEL mode…",
    # つなぎ方
    "ルネサス RA4M1 など": "Renesas RA4M1 and others", "STM32（ST）と互換品": "STM32 (ST) and compatibles", "Arduino・AVR": "Arduino and AVR", "ATtiny85（Digispark）": "ATtiny85 (Digispark)",
    "ドライバが必要と出たとき": "If a driver is needed", "対応していないもの": "Not supported", "挿すだけ": "Just plug in", "BOOT操作が必要": "BOOT steps needed", "ほぼ挿すだけ": "Usually just plug in",
    "ESP32 / S2 / S3 / C3 / C5 / C6 / H2 / ESP8266、XIAO ESP32シリーズ": "ESP32 / S2 / S3 / C3 / C5 / C6 / H2 / ESP8266, XIAO ESP32 series",
    "調べるとき、ボードは一度再起動します。": "The board restarts once while it is being identified.",
    "Raspberry Pi Pico / Pico 2、XIAO RP2040 / RP2350、互換ボード": "Raspberry Pi Pico / Pico 2, XIAO RP2040 / RP2350, compatible boards",
    "読み終わると自動で元のプログラムに戻ります。": "The board returns to its program automatically afterwards.", "XIAO SAMD21、Arduino Zero / MKR / Nano 33 IoT、Wio Terminal、Adafruit・SparkFunのM0 / M4": "XIAO SAMD21, Arduino Zero / MKR / Nano 33 IoT, Wio Terminal, Adafruit and SparkFun M0 / M4",
    "XIAO nRF52840 / Sense / Plus、nice!nano系、nRF52840 Dongle": "XIAO nRF52840 / Sense / Plus, nice!nano family, nRF52840 Dongle",
    "ブートローダーが名乗る内容を表示します。終わったらRESETを1回押すと戻ります。": "Shows what the bootloader reports about itself. Press RESET once afterwards to return to the program.",
    "XIAO nRF54L15 / nRF54LM20A / MG24、ST-LINK付きのNucleo": "XIAO nRF54L15 / nRF54LM20A / MG24, Nucleo boards with ST-LINK",
    "基板にデバッガが載っている版だけが対象です。XIAO nRF54LM20には載っていない版があり、その場合は読めません。": "Only for versions with an on-board debugger. Some XIAO nRF54LM20 versions have none and cannot be read.",
    "XIAO RA4M1、Arduino UNO R4 Minima / Nano R4": "XIAO RA4M1, Arduino UNO R4 Minima / Nano R4",
    "UNO R4 WiFiはUSBが別のチップ（ESP32-S3）につながっているため、挿すだけではRA4M1本体を読めません。RX系（GR-CITRUSなど）はUSB名の表示だけです。":
        "On the UNO R4 WiFi the USB port goes to a different chip (ESP32-S3), so the RA4M1 itself cannot be read just by plugging in. For RX boards such as GR-CITRUS, only the USB name is shown.",
    "Black Pill（F401/F411）、USB DFU対応のSTM32、XIAO STM32C5": "Black Pill (F401/F411), STM32 chips with USB DFU, XIAO STM32C5",
    "Blue Pill（STM32F103）は内蔵ブートローダーがUSBに対応していないため、USBケーブルだけでは読めません。ST-LINKをつなげば読めます。":
        "The Blue Pill (STM32F103) cannot be read with a USB cable alone, because its built-in bootloader has no USB support. It can be read with an ST-LINK.",
    "Uno / Nano（ATmega328P）、Mega（2560）、Leonardo / Pro Micro（32U4）": "Uno / Nano (ATmega328P), Mega (2560), Leonardo / Pro Micro (32U4)",
    "調べるとき、ボードは一度再起動します。LGT8F328Pなどの互換チップは、純正と同じ番号を返すため区別できません。":
        "The board restarts once while it is being identified. Compatible chips such as the LGT8F328P return the same ID as genuine ones and cannot be told apart.",
    "Digispark と互換ボード": "Digispark and compatible boards", "専用ドライバが必要です。": "Needs its own driver.",
    "XIAO CH32X035、CH32V103 / V20x / V30x / F20x、CH55x / CH57x / CH58x / CH59xなどUSB付きのもの": "XIAO CH32X035, CH32V103 / V20x / V30x / F20x, CH55x / CH57x / CH58x / CH59x and others with USB",
    "CH32V003はUSB機能を持たないため、USBケーブルだけでは読めません。": "The CH32V003 has no USB, so it cannot be read with a USB cable alone.",
    "WCH、Digispark、STM32のDFUで出ることがあります": "Can appear with WCH, Digispark and STM32 DFU",
    "Zadigで別の機器（マウスやキーボードなど）を選ぶと使えなくなるので、USB IDがこのアプリの表示と同じことを確かめてください。":
        "Choosing another device in Zadig, such as your mouse or keyboard, will stop it working. Check that the USB ID matches the one shown in this app.",
    "LPC1768、Spresense、K210、BL616など": "LPC1768, Spresense, K210, BL616 and others",
    "USBで挿す。": "Plug the board in over USB.", "「鑑定する」を押す（自動なら待つだけ）。": "Press Identify, or just wait if automatic mode is on.",
    "読めないとき：BOOT（基板により B や IO0）を押したままUSBを挿し、挿してから離す。もう一度「鑑定する」。": "If it cannot be read: hold BOOT (marked B or IO0 on some boards) while plugging in, then release it. Press Identify again.",
    "終わったらRESETを1回押すか、挿し直す。": "Afterwards, press RESET once or replug the board.",
    "まずUSBで挿して「鑑定する」。ArduinoやMicroPythonが動いていれば自動で切り替わる。": "Plug in and press Identify. If Arduino or MicroPython is running, the board switches automatically.",
    "切り替わらないとき：BOOT（BOOTSEL）を押したままUSBを挿し、挿してから離す。": "If it does not switch: hold BOOT (BOOTSEL) while plugging in, then release it.",
    "RPI-RP2 または RP2350 というドライブが出たら「鑑定する」。": "When a drive named RPI-RP2 or RP2350 appears, press Identify.", "SAMD51（M4）：USBで挿して「鑑定する」。自動で切り替わる。": "SAMD51 (M4): plug in and press Identify. The board switches automatically.",
    "SAMD21（M0）と、切り替わらないとき：RESETを素早く2回押してから「鑑定する」。XIAO SAMD21はボタンがないので、RSTパッドとGNDを素早く2回ショートする。":
        "SAMD21 (M0), or if it does not switch: press RESET twice quickly, then press Identify. The XIAO SAMD21 has no button, so short its RST pad to GND twice quickly.",
    "RESETを素早く2回押す。": "Press RESET twice quickly.", "USBドライブが現れたら「鑑定する」。": "When a USB drive appears, press Identify.",
    "「鑑定する」を押す。基板上のデバッガ経由でチップを直接読む。": "Press Identify. The chip is read directly through the on-board debugger.",
    "XIAO RA4M1：BOOTを押したままUSBを挿し、挿してから離す。": "XIAO RA4M1: hold BOOT while plugging in, then release it.",
    "UNO R4 Minima / Nano R4：BOOTピンとGNDをジャンパ線でつないでからUSBを挿す。出ないときはRESETを素早く2回押す。":
        "UNO R4 Minima / Nano R4: connect the BOOT pin to GND with a jumper wire, then plug in. If nothing appears, press RESET twice quickly.",
    "「鑑定する」を押す。": "Press Identify.",
    "BOOT0を押したままUSBを挿し、挿してから離す。ジャンパ式の基板はBOOT0を1側にして挿す。": "Hold BOOT0 while plugging in, then release it. On boards with a jumper, set BOOT0 to 1 and plug in.",
    "XIAO STM32C5：RESETを素早く2回押し、ドライブが現れるのを待つ。": "XIAO STM32C5: press RESET twice quickly and wait for a drive to appear.",
    "Pro Microで読めないとき：RESETを素早く2回押し、すぐに「鑑定する」。": "If a Pro Micro cannot be read: press RESET twice quickly, then press Identify right away.",
    "「挿したら自動で鑑定」をオンにする。": "Turn on \"Identify when plugged in\".",
    "USBに挿す。起動直後の数秒だけ読めるので、先に挿してしまったら挿し直す。": "Plug the board in. It is readable only for a few seconds after power-up, so replug it if it was already connected.",
    "一般のボード：BOOTを押したままUSBを挿し、挿してから離す。": "Most boards: hold BOOT while plugging in, then release it.",
    "XIAO CH32X035：Rボタンを押したままUSBを挿し、ドライブが現れるのを待つ。": "XIAO CH32X035: hold the R button while plugging in and wait for a drive to appear.",
    "読み終わると自動で元のプログラムに戻ります。RP2040では、RAMだけで動く小さな確認用プログラムを送って調べることがあります。フラッシュは書き換えません。":
        "The board returns to its program automatically afterwards. On an RP2040 the app may send a small checking program that runs from RAM only. Flash is not written.",
    "ドライバを使わず、RAMだけで動く確認用プログラムで読みました。数秒後に自動で再起動します。": "Read without a driver, using a small checking program that runs from RAM only. The board restarts by itself in a few seconds.",
    "確認用プログラムをRAMに送っています…": "Sending the checking program to RAM…", "RPI-RP2ドライブが見つかりません": "The RPI-RP2 drive was not found",
    "確認用プログラムから応答がありませんでした。挿し直してからもう一度試してください": "The checking program did not respond. Replug the board and try again", "読めませんでした": "Could not be read",
    "STM32のDFU：無料ツールZadig（約5 MB、インストール不要）で「WinUSB」を割り当てる。STM32CubeProgrammerを入れても一緒に入る。": "STM32 DFU: use the free tool Zadig (about 5 MB, no installation) to assign \"WinUSB\". STM32CubeProgrammer also installs a driver.",
    "WCH：WCH公式の書き込みツール（WCHISPTool）を入れると一緒に入る。": "WCH: installed together with WCH's own programming tool, WCHISPTool.",
    "それ以外：無料ツールZadigで、その機器に「WinUSB」を割り当てる。": "Others: use the free tool Zadig to assign \"WinUSB\" to the device.",
    "USB名とUSB IDだけを表示します。チップの種類は断定しません。": "Only the USB name and USB ID are shown. The chip type is not guessed.",
    "登録のないチップです": "Chip not in the list", "読むにはフラッシュ制御への命令が必要なため、読んでいません": "Not read, because it needs a command to the flash controller",
    "SAMの内蔵ブートローダーを読んでいます…": "Reading the built-in SAM bootloader…", "SAM3X8E（Arduino DueのUSB ID）": "SAM3X8E (Arduino Due USB ID)",
    "動作中は本体を読めません。書き込みモードへ切り替えるとプログラムが消えるため、何も送っていません。":
        "The chip cannot be read while its program is running. Switching it to programming mode would erase the program, so nothing was sent.",
    "Teensyの機種を特定できませんでした。ボードのボタンを押してから、もう一度調べてください。": "The Teensy model could not be determined. Press the button on the board, then identify again.",
    "動作中のプログラムが名乗った機種です。ボードのボタンを押してから調べると、ブートローダーから確かめられます。":
        "This model was reported by the running program. To confirm it from the bootloader, press the button on the board, then identify again.",
    "Teensy LC / 3.x / 4.x / MicroMod、Teensy 2.0系": "Teensy LC / 3.x / 4.x / MicroMod, Teensy 2.0 family",
    "読めないとき（Teensy 2.0系を含む）：ボードのボタンを1回押し、もう一度「鑑定する」。": "If it cannot be read (including the Teensy 2.0 family): press the button on the board once, then press Identify again.",
    "ボタンを押した後は、挿し直すと元のプログラムに戻ります。": "After pressing the button, replug the board to return to its program.",
    "Arduino Due、SAM3 / SAM4S / SAMx7x系のボード": "Arduino Due, boards with SAM3 / SAM4S / SAMx7x chips",
    "USBで挿して「鑑定する」。動作中はUSB名から候補だけを表示する。": "Plug in and press Identify. While a program is running, only the likely chip is shown, based on the USB ID.",
    "すでに書き込みモード（USB ID 03EB:6124）のボードは、NATIVE側のUSBに挿して「鑑定する」。チップを直接読む。":
        "If the board is already in programming mode (USB ID 03EB:6124), plug into the NATIVE USB port and press Identify. The chip is read directly.",
    "ERASEボタンを押すと書き込みモードになりますが、プログラムが消えます。消えてもよいボードだけで行ってください。":
        "Pressing the ERASE button enters programming mode but erases the program. Do this only on a board whose program you can lose.",
    "読み終わると自動で元のプログラムに戻ります。SAMD21は、自動で切り替えるとプログラムが消えるため、手で切り替えます。":
        "The board returns to its program automatically afterwards. The SAMD21 must be switched by hand, because switching it automatically would erase its program.",
    "動作中は本体を読めません。自動で切り替えるとプログラムが消えるため、何も送っていません。RESETを素早く2回押してから調べてください。":
        "The chip cannot be read while its program is running. Switching automatically would erase the program, so nothing was sent. Press RESET twice quickly, then identify again.",
    "nRF52840 Dongle：横向きのRESETボタンを1回押し、「鑑定する」。": "nRF52840 Dongle: press the sideways RESET button once, then press Identify.",
    "LPC55、MCX、i.MX RT、Kinetis（USBブート対応のもの）": "LPC55, MCX, i.MX RT and Kinetis (chips with USB boot)",
    "書き込みモードにして、チップ本体につながるUSBに挿す。多くの基板ではISPまたはBOOTを押したまま挿し、挿してから離す。":
        "Enter programming mode and plug into the USB port wired to the chip itself. On many boards, hold ISP or BOOT while plugging in, then release it.",
    "i.MX RTは、基板のスイッチで「Serial Downloader」を選んでから挿す。": "For an i.MX RT, select \"Serial Downloader\" with the switches on the board, then plug in.",
    "系統はUSB IDで決まり、型番までは分かりません。基板上のデバッガ用USBでは読めません。": "The family is determined from the USB ID; the exact part number is not available. The on-board debugger's USB port does not work for this.",
    "ブートローダーに問い合わせできなかったため、USB IDで分かる範囲だけを表示しています。": "The bootloader could not be queried, so only what the USB ID tells is shown.",
    "1つのUSB IDを複数の系統が共用しているため、型番までは分かりません。": "Several chips share this USB ID, so the exact part number is not known.",
    "内蔵RAM（ブートローダーの申告）": "Internal RAM (reported by the bootloader)", "384 KB（別に低電力用16 KB）": "384 KB (plus 16 KB low-power RAM)",
    "Nordicのブートローダーを読んでいます…": "Reading the Nordic bootloader…", "NXPのブートローダーを読んでいます…": "Reading the NXP bootloader…",
    "Nordicのブートローダーが応答しません": "The Nordic bootloader did not respond", "NXPのブートローダーが応答しません": "The NXP bootloader did not respond",
    # 画面
    "MCU鑑定": "MCU Appraiser", "同じ姿でも、正体は見抜ける。": "Same look. Different chip.", "鑑定する": "Identify", "挿したら自動で鑑定": "Identify when plugged in",
    "USB機器を探しています…": "Looking for USB devices…", "つながっている機器": "Connected devices",
    "鑑定中、ボードは一度再起動します。\nフラッシュの書き換えや消去はしません。": "The board restarts once while being identified.\nIts flash is never written or erased.",
    "鑑定結果": "Result", "つなぎ方": "How to connect", "履歴": "History", "項目": "Item", "値": "Value", "根拠": "Source", "メモ": "Note", "メモを保存": "Save note", "結果をコピー": "Copy result",
    "この機種のつなぎ方": "How to connect", "ボードをUSBで挿してください": "Plug in a board over USB",
    "挿すと自動で鑑定します。BOOT操作が必要な機種は「つなぎ方」にまとめてあります。": "It is identified automatically. Boards that need BOOT steps are listed under How to connect.",
    "固有番号を読めたボードを記録します。ダブルクリックすると、鑑定した時の内容を見られます。": "Boards whose unique ID could be read are recorded here. Double-click one to see what was found.",
    "詳細を見る": "View details", "履歴の詳細": "History details", "履歴から1件選んでください": "Choose an entry from the history",
    "CSVに保存": "Save as CSV", "選んだ1件を消す": "Delete selected", "チップ": "Chip", "最後に鑑定した日時": "Last identified", "メーカー": "Maker",
    "一覧から選んで「鑑定する」を押してください": "Choose a device and press Identify", "ボードを挿すのを待っています": "Waiting for a board", "操作が必要です": "Action needed", "まだ鑑定していません": "Not identified yet",
    "未確認の機器": "Unidentified device", "鑑定しています…": "Identifying…", "鑑定できました": "Identified", "操作が必要か、対応していない機器です": "Needs an action, or is not supported",
    "メモを保存しました": "Note saved", "結果をコピーしました": "Result copied", "CSVに保存しました": "CSV saved", "この1件を履歴から消しますか？": "Delete this entry from the history?", "特定できず": "Not identified",
    "情報": "About", "閉じる": "Close", "GitHubを開く": "Open GitHub", "ライセンスを見る": "View licenses", "バージョン": "Version",
    "本体はMITライセンスです。同梱しているesptoolなどの部品には、それぞれのライセンスが適用されます。": "This app is released under the MIT License. Bundled components such as esptool keep their own licenses.",
}

# 値が入る文。{} の中身も必要なら訳す
FORMS = [
    ("{}（内蔵ROMのUSB IDで判定）", "{} (from the built-in ROM's USB ID)"),
    ("{} または互換品", "{} or compatible"), ("未登録（ROM版 {}）", "Not in the list (ROM version {})"), ("未登録（{}）", "Not in the list ({})"), ("未登録（ROM版 {}）", "Not in the list (ROM version {})"),
    ("Arduino(AVR)として接続を試しています…（{}bps）", "Trying to connect as an Arduino (AVR)… ({} bps)"), ("{} バイト", "{} bytes"),
    ("シリーズの代表値 {}（型番で異なる場合あり）", "Typical for the series: {} (varies by part number)"), ("{}（UF2ファミリーID 0x{}）", "{} (UF2 family ID 0x{})"),
    ("STM32互換品（製造元コード：{}）", "STM32-compatible (manufacturer code: {})"), ("{}と同じIDを返すが、製造元コードがSTではない", "Returns the same ID as {}, but the manufacturer code is not ST"),
    ("{}・品番 0x{}", "{}, part 0x{}"), ("{} {}ピン", "{} {} pins"), ("読み出し失敗（{}）", "Read failed ({})"), ("領域（0x{}）", "Region (0x{})"),
    ("0x{}（メーカー名は未登録）", "0x{} (maker not in the list)"), ("0x{}（XMC または Micron/ST（IDが共通））", "0x{} (XMC or Micron/ST, which share this ID)"), ("0x{}（{}）", "0x{} ({})"),
    ("{}（Cortex-M33 ×2 / RISC-V ×2）", "{} (2× Cortex-M33 / 2× RISC-V)"), ("{}（同じ番号のため区別不可）", "{} (same ID, cannot be told apart)"),
    ("{}または互換品（シリーズは特定できず）", "{} or compatible (series not identified)"), ("{}（シリーズは特定できず）", "{} (series not identified)"), ("{}（型番は未登録）", "{} (part not in the list)"),
    ("{} シリーズ", "{} series"), ("Renesas RA（{}）", "Renesas RA ({})"), ("{}以上", "{} or more"), ("{} 系", "{} family"), ("{}：0x{}, {}", "{}: 0x{}, {}"),
    ("RA4M1（{}のUSB ID）", "RA4M1 ({} USB ID)"),
    ("{} を開けませんでした。Arduino IDEのシリアルモニタなど、同じポートを使っているソフトを閉じてください。",
     "Could not open {}. Close any other software using the port, such as the Arduino IDE serial monitor."),
    ("読み出しに失敗しました：{}", "Reading failed: {}"), ("STK500v1（{}bps）", "STK500v1 ({} bps)"),
    ("{}:{}（共用VID（{}））", "{}:{} (shared VID: {})"), ("{}:{}（{}）", "{}:{} ({})"), ("共用VID（{}）", "Shared VID ({})"),
    ("{}（{} に鑑定したボードです）", "{} (this board was identified on {})"), ("バージョン {}", "Version {}"), ("{} に鑑定した内容", "Identified on {}"),
    ("{}　USB ID {}　「鑑定する」を押すとチップを読み出します。", "{}   USB ID {}   Press Identify to read the chip."),
    ("保存できませんでした。Excelなどで開いている場合は閉じてください。\n{}", "Could not save the file. If it is open in Excel or another program, close it.\n{}"),
    ("{}など", "{} and others"), ("{}  {}", "{}  {}"),
]
_RX = [(re.compile("(.+?)".join(re.escape(x) for x in ja.split("{}")) + r"\Z", re.S), en) for ja, en in FORMS]
_JA = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff（）：。、・]")


def to_en(s):
    if not s or not _JA.search(s):
        return s
    if s in EN:
        return EN[s]
    for rx, en in _RX:
        m = rx.match(s)
        if m:
            g = iter(m.groups())
            return re.sub(r"\{\}", lambda _: to_en(next(g)), en)
    return s


def tr(s):
    return to_en(s) if current == "en" else s
