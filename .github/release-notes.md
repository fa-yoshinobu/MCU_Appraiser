## Download

- [Windows x64 ZIP]({zip_url})
- [SHA-256 checksum]({checksum_url})

## Getting started

Extract the entire ZIP, open the `MCU_Appraiser` folder, and run `MCU_Appraiser.exe`. Connect a microcontroller board by USB and follow the in-app connection guide for its chip family.

Requires Windows 10 or 11 (x64). Python 3.12 and Tcl/Tk are bundled.

## Changes

### Added

- A new Report data window shows the raw exchange with the board, to copy or save for bug reports. Nothing is sent automatically, and the board's program and its output are not recorded.
- On an RP2350, the flash maker and exact size are read with a small RAM-only program, even when the flash is empty. Flash is never written.
- STM32, GD32 and AT32 chips in DFU mode now show their USB serial number, bootloader version and memory regions even when no dedicated driver is installed.
- STM32H5 chips in DFU mode are recognised, with their flash size and unique ID read from the chip.
- ESP32-P4 results show the RAM and PSRAM specifications and the PSRAM size code recorded in the chip.

### Changed

- Flash IDs starting with 0x20, which several makers share, now show XMC or Micron when only one of them uses the full ID.
- Memory sizes reported by a DFU bootloader are now labelled Self-reported instead of Read. No size is given when reports disagree or cannot be confirmed without a driver.
- Memory sizes now use one format, such as "8 MB".

### Fixed

- In-package memory was shown as "None recorded" on chips whose record cannot be read. Every ESP32-P4 has in-package PSRAM.
- The flash size of an RP2350 could be shown smaller than it is when the same contents were stored in two places.

<!-- virustotal:start -->
## Security scan

VirusTotal scan pending.
<!-- virustotal:end -->
