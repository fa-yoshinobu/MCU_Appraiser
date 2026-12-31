# Third-party notices / 第三者のソフトウェアとデータ

MCU Appraiser's own code is under the MIT License (see LICENSE).
The items below keep their own licenses. License texts are in `licenses`, the bundled Python runtime, and package metadata under `python/Lib/site-packages`.

MCU鑑定の自作部分は MIT ライセンスです。以下にはそれぞれのライセンスが適用されます。

## Bundled programs and libraries (Windows package)

| Component | License | How it is used |
|---|---|---|
| esptool | GPL-2.0-or-later | Run as a separate process by `app/esp_worker.py`. The installed Python source is in `python/Lib/site-packages/esptool`. The source distribution is available from [esptool 5.7.0](https://pypi.org/project/esptool/5.7.0/#files) |
| pyOCD | Apache-2.0 | Library |
| Python, Tcl/Tk | PSF-2.0, Tcl/Tk license | Runtime |
| pyserial, pyusb | BSD-3-Clause | Libraries |
| libusb (libusb-package) | LGPL-2.1-or-later (wrapper Apache-2.0) | Separate DLL. See the [libusb source](https://github.com/libusb/libusb/releases) and [wheel build sources](https://github.com/pyocd/libusb-package/releases) |
| hidapi | See its license file | Library |

Other Python dependencies and their versions are listed in the installed `*.dist-info` package metadata.

## Data and code used in `app/mcuid`

Their license texts are in the `licenses` folder of this repository as well.

| Source | License | What was used |
|---|---|---|
| Raspberry Pi picotool | BSD-3-Clause | `flash_id.bin`, a small routine that reads the flash ID |
| stlink-org/stlink | BSD-3-Clause | STM32 device IDs and memory sizes |
| STM32 CMSIS device headers | Apache-2.0 / BSD-3-Clause | Register addresses |
| Microchip ATDF files | Apache-2.0 | AVR signatures and memory sizes |
| ch32-rs/ch32-data | MIT OR Apache-2.0 | WCH device IDs |
| cnlohr/ch32fun (minichlink) | MIT | WCH USB bootloader type codes and flash sizes |
| shumatech/BOSSA | BSD-3-Clause | SAM D, SAM3, SAM4 and SAMx7x device IDs |
| nxp-mcuxpresso/spsdk | BSD-3-Clause | NXP bootloader USB IDs |
| PaulStoffregen/cores | MIT-style (PJRC) | Teensy USB revision codes |
| Koromix/tytools | Public domain | Teensy bootloader model codes |
| microsoft/uf2 | MIT | UF2 family IDs |

## Built into `app/helper/rp2040_reader.uf2` and `app/helper/rp2350_reader.uf2`

Source is in `helper`. These are small RAM-only programs, sent to an RP2040 when no USB driver is available and to an RP2350 to read its flash ID.

| Source | License |
|---|---|
| Raspberry Pi Pico SDK | BSD-3-Clause |
| TinyUSB | MIT |
| Newlib and the GCC runtime library | BSD-style / GPL-3.0 with the GCC Runtime Library Exception |
