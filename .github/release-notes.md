## Download

- [Windows x64 ZIP]({zip_url})
- [SHA-256 checksum]({checksum_url})

## Getting started

Extract the entire ZIP, open the `MCU_Appraiser` folder, and run `MCU_Appraiser.exe`. Connect a microcontroller board by USB and follow the in-app connection guide for its chip family.

Requires Windows 10 or 11 (x64). Python 3.12 and Tcl/Tk are bundled.

## Changes

### Fixed

- **SAMD21 boards are no longer switched to the bootloader automatically.** On v0.1.5 and earlier, identifying a SAMD21 board (XIAO SAMD21, Arduino Zero, MKR, Nano 33 IoT) while an Arduino sketch was running could erase the start of that sketch. If a board stopped working after being identified, upload its sketch again. Now press RESET twice before identifying it. SAMD51 boards are not affected.

### Added

The chips below were tested with simulated devices only and have not been confirmed on real boards yet. Please send the Report data if a result looks wrong.

- Teensy LC, 3.x, 4.x and MicroMod are recognised as soon as they are plugged in. Teensy 2.0 boards are recognised after pressing the button.
- More WCH chips: CH32V103, CH32V317, CH32F20x, CH32H41x, CH565/569, CH570 to CH573, CH581 to CH585, CH591/592 and CH643.
- Adafruit, SparkFun and more Arduino SAMD21 and SAMD51 boards are read from the chip itself.
- SAM3, SAM4S and SAMx7x chips, including the Arduino Due, are read in programming mode. A running Due is only named as a likely chip, because switching it would erase its program.
- The Nordic USB bootloader, as on the nRF52840 Dongle, now gives the chip type and memory sizes.
- NXP LPC55, MCX, i.MX RT and Kinetis chips are recognised in programming mode by family, with memory sizes and unique ID where the chip reports them.
- STM32WBA2, WBA5 and WBA6 and STM32H7R/H7S were added. The WBA5 needs an ST-LINK.
- ESP32-C5 and ESP32-C61 results show the internal RAM size.

<!-- virustotal:start -->
## Security scan

VirusTotal scan pending.
<!-- virustotal:end -->
