# MCU鑑定 / MCU Appraiser

USBでつないだマイコンボードの、チップの種類・固有番号・リビジョン・メモリ容量を調べるWindowsアプリです。
見た目がそっくりなボードや、型番のないボードを見分けるために作りました。日本語と英語を切り替えられます。

*A Windows app that identifies the chip on a USB-connected microcontroller board: type, unique ID, revision and memory sizes. Made for boards that look alike or carry no markings. Switchable between Japanese and English.*

> **実機で読み取りを確認したチップ（v0.1）**：ESP32-C3、ESP32-S3、RP2040。それ以外は、エミュレーターか模擬デバイスだけで確認しています。
> ***Read successfully on real boards (v0.1):** ESP32-C3, ESP32-S3 and RP2040. Everything else has been checked only with an emulator or simulated devices.*

![MCU鑑定の画面 / Screenshot](docs/screenshot.png)

## ダウンロード / Download

[Releases](https://github.com/fa-yoshinobu/MCU_Appraiser/releases) から `MCU_Appraiser.zip` を取得し、「すべて展開」してから `MCU_Appraiser.exe` を開いてください。Pythonのインストールは不要です。
*Get `MCU_Appraiser.zip` from [Releases](https://github.com/fa-yoshinobu/MCU_Appraiser/releases), choose Extract All, then open `MCU_Appraiser.exe`. Python does not need to be installed.*

## 方針 / Principles

- 値ごとに根拠を示します：**読出**（実際に読んだ値）、**仕様値**（仕様書の値）、**自己申告**（ボードのソフトが名乗った値）、**不明**。
  *Every value shows its source: Read, Datasheet, Self-reported or Unknown.*
- 読めないものは推測せず「不明」と表示します。 *What cannot be read is shown as Unknown, never guessed.*
- フラッシュの書き換え・消去・保護解除はしません。 *It never writes, erases or unprotects flash.*

- RP2040では、RAMだけで動く小さな確認用プログラムを送ってフラッシュ容量を調べることがあります（ソースは `helper/rp2040`）。
  *On an RP2040 the app may send a small RAM-only program to find the flash size. Its source is in `helper/rp2040`.*

## 対象 / Supported

| メーカー / Maker | チップ / Chips | つなぎ方 / How to connect |
|---|---|---|
| Espressif | ESP8266, ESP32, S2, S3, C3, C5, C6, H2 … | 挿すだけ / just plug in |
| Raspberry Pi | RP2040, RP2350 | ほぼ挿すだけ / usually just plug in |
| Microchip | ATmega328P, 2560, 32U4, ATtiny85 / SAMD21, SAMD51 | ほぼ挿すだけ / usually just plug in |
| Nordic | nRF52840 / nRF54L15, nRF54LM20A | RESETを2回 / RESET twice; 挿すだけ / just plug in |
| Silicon Labs | EFR32MG24 | 挿すだけ / just plug in |
| ST | STM32 (USB DFU, ST-LINK) | BOOT0 |
| Renesas | RA4M1 | BOOT |
| WCH | CH32V, CH32X035, CH55x | BOOT |

詳しい手順はアプリの「つなぎ方」にあります。 *Step-by-step instructions are in the app under How to connect.*

## ソースから動かす / Run from source

Python 3.12 (Windows)

```
pip install -r requirements.txt
python app/app.py
```

## ライセンス / License

MIT License. Copyright (c) 2026 fa-yoshinobu

esptool（GPL-2.0-or-later）は組み込まず、別のプログラムとして呼び出しています。詳しくは [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) をご覧ください。
*esptool (GPL-2.0-or-later) is not built in; it is run as a separate program. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).*
