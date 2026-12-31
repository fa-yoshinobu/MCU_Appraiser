# MCU鑑定 / MCU Appraiser

USBでつないだマイコンボードの、チップの種類・固有番号・リビジョン・メモリ容量を調べるWindowsアプリです。
見た目がそっくりなボードや、型番のないボードを見分けるために作りました。日本語と英語を切り替えられます。

*A Windows app that identifies the chip on a USB-connected microcontroller board: type, unique ID, revision and memory sizes. Made for boards that look alike or carry no markings. Switchable between Japanese and English.*

![MCU鑑定の画面 / Screenshot](docs/screenshot.png)

## ダウンロード / Download

Windows 10 / 11（64ビット、x64）向けの最新版です。

- [Windows x64 ZIP](https://github.com/fa-yoshinobu/MCU_Appraiser/releases/latest/download/MCU_Appraiser-win-x64.zip)
- [SHA-256 チェックサム](https://github.com/fa-yoshinobu/MCU_Appraiser/releases/latest/download/MCU_Appraiser-win-x64.zip.sha256)

ZIPを「すべて展開」し、`MCU_Appraiser` フォルダー内の `MCU_Appraiser.exe` を開いてください。Python 3.12 と Tcl/Tk は同梱されています。USBボードを接続し、アプリの「つなぎ方」で対象チップの手順を確認してください。

*On Windows 10 or 11 (x64), extract the entire ZIP, then run `MCU_Appraiser.exe` inside the `MCU_Appraiser` folder. Python 3.12 and Tcl/Tk are bundled. Connect a USB board and follow the in-app How to connect guide for its chip family.*

## 方針 / Principles

- 値ごとに根拠を示します：**読出**（実際に読んだ値）、**仕様値**（仕様書の値）、**自己申告**（ボードのソフトが名乗った値）、**不明**。
  *Every value shows its source: Read, Datasheet, Self-reported or Unknown.*
- 読めないものは推測せず「不明」と表示します。 *What cannot be read is shown as Unknown, never guessed.*
- フラッシュの書き換え・消去・保護解除はしません。 *It never writes, erases or unprotects flash.*

- RP2040とRP2350では、RAMだけで動く小さな確認用プログラムを送ってフラッシュ容量を調べることがあります（ソースは `helper`）。
  *On an RP2040 or RP2350 the app may send a small RAM-only program to find the flash size. Its source is in `helper`.*

## 対象 / Supported

| メーカー / Maker | チップ / Chips | つなぎ方 / How to connect |
|---|---|---|
| Espressif | ESP8266, ESP32, S2, S3, C3, C5, C6, H2 … | 挿すだけ / just plug in |
| Raspberry Pi | RP2040, RP2350 | ほぼ挿すだけ / usually just plug in |
| Microchip | ATmega328P, 2560, 32U4, ATtiny85 / SAMD51 | ほぼ挿すだけ / usually just plug in |
| Microchip | SAMD21 | RESETを2回 / RESET twice |
| Microchip | SAM3X8E (Arduino Due), SAM3, SAM4S, SAMx7x | 書き込みモードのみ / programming mode only |
| PJRC (NXP, Microchip) | Teensy 2.0, LC, 3.x, 4.x, MicroMod | 挿すだけ（2.0系はボタン） / just plug in (2.0: press the button) |
| Nordic | nRF52840 / nRF54L15, nRF54LM20A | RESETを2回（Dongleは1回）/ RESET twice (Dongle: once); 挿すだけ / just plug in |
| NXP | LPC55, MCX, i.MX RT, Kinetis | 書き込みモード / programming mode |
| Silicon Labs | EFR32MG24 | 挿すだけ / just plug in |
| ST | STM32 (USB DFU, ST-LINK) | BOOT0 |
| Renesas | RA4M1 | BOOT |
| WCH | CH32V, CH32F20x, CH32X035, CH32L103, CH32H41x, CH55x, CH57x, CH58x, CH59x, CH565/569, CH643 | BOOT |

詳しい手順はアプリの「つなぎ方」にあります。 *Step-by-step instructions are in the app under How to connect.*

## 不具合の報告 / Reporting a problem

鑑定した後に「報告用データ」を押し、内容を確認してコピーし、[Issues](https://github.com/fa-yoshinobu/MCU_Appraiser/issues) に貼ってください。ボードの固有番号が含まれます。自動では送信しません。
*After identifying the board, press Report data, check the text, copy it and paste it into an [issue](https://github.com/fa-yoshinobu/MCU_Appraiser/issues). It includes the board's unique ID. Nothing is sent automatically.*

## ソースから動かす / Run from source

Python 3.12 (Windows)

```
pip install -r requirements.txt
python app/app.py
```

## 配布用ビルド / Build a release package

Windows x64 の Python 3.12（pip、Tcl/Tk 付き）と MinGW-w64 の `gcc`、`windres` を PATH に追加し、リポジトリのルートで実行します。

*Run from the repository root with Windows x64 Python 3.12 (including pip and Tcl/Tk), MinGW-w64 `gcc` and `windres` on PATH.*

```powershell
python .github/scripts/release_assets.py
```

- `artifacts/release/MCU_Appraiser.exe` — 同じフォルダー内に依存ファイルを配置します。 / Dependencies are placed alongside the executable.
- `artifacts/release/MCU_Appraiser-win-x64.zip`
- `artifacts/release/MCU_Appraiser-win-x64.zip.sha256`

タグ付き配布の準備と検査については [launcher/README.md](launcher/README.md) を参照してください。
*See [launcher/README.md](launcher/README.md) for tagged releases and scans.*

## 変更履歴と作業項目 / Changelog and tasks

- [CHANGELOG.md](CHANGELOG.md)
- [TODO.md](TODO.md)

## ライセンス / License

MIT License. Copyright (c) 2026 fa-yoshinobu

esptool（GPL-2.0-or-later）は組み込まず、別のプログラムとして呼び出しています。詳しくは [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) をご覧ください。
*esptool (GPL-2.0-or-later) is not built in; it is run as a separate program. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).*
