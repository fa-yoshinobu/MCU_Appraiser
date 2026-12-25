# Third-party notices / 第三者のソフトウェアとデータ

MCU Appraiser's own code is under the MIT License (see LICENSE).
The items below keep their own licenses. Full texts are in the `licenses` folder of the Windows package.

MCU鑑定の自作部分は MIT ライセンスです。以下にはそれぞれのライセンスが適用されます。

## Bundled programs and libraries (Windows package)

| Component | License | How it is used |
|---|---|---|
| esptool | GPL-2.0-or-later | Run as a separate process by `app/esp_worker.py`. Its complete Python source is in `python/Lib/site-packages/esptool` |
| pyOCD | Apache-2.0 | Library |
| Python, Tcl/Tk | PSF-2.0, Tcl/Tk license | Runtime |
| pyserial, pyusb | BSD-3-Clause | Libraries |
| libusb (libusb-package) | LGPL-2.1 (wrapper Apache-2.0) | Separate DLL |
| hidapi | See its license file | Library |

Other Python packages installed as dependencies are listed in `licenses` as well.

## Data and code used in `app/mcuid`

Their license texts are in the `licenses` folder of this repository as well.

| Source | License | What was used |
|---|---|---|
| Raspberry Pi picotool | BSD-3-Clause | `flash_id.bin`, a small routine that reads the flash ID |
| stlink-org/stlink | BSD-3-Clause | STM32 device IDs and memory sizes |
| STM32 CMSIS device headers | Apache-2.0 / BSD-3-Clause | Register addresses |
| Microchip ATDF files | Apache-2.0 | AVR signatures and memory sizes |
| ch32-rs/ch32-data | MIT OR Apache-2.0 | WCH device IDs |
| shumatech/BOSSA | BSD-3-Clause | SAM D device IDs |
| microsoft/uf2 | MIT | UF2 family IDs |

## Built into `app/helper/rp2040_reader.uf2`

Source is in `helper/rp2040`. It is a small RAM-only program sent to an RP2040 when no USB driver is available.

| Source | License |
|---|---|
| Raspberry Pi Pico SDK | BSD-3-Clause |
| TinyUSB | MIT |
| Newlib and the GCC runtime library | BSD-style / GPL-3.0 with the GCC Runtime Library Exception |
