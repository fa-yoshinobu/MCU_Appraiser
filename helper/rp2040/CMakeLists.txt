cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD pico)
set(PICO_PLATFORM rp2040)
include(pico_sdk_import.cmake)
project(rp2040_reader C CXX ASM)
pico_sdk_init()

add_executable(rp2040_reader main.c)
pico_set_binary_type(rp2040_reader no_flash) # RAMだけで動く。フラッシュには書き込まれない
target_include_directories(rp2040_reader PRIVATE ${CMAKE_CURRENT_LIST_DIR})
target_link_libraries(rp2040_reader pico_stdlib hardware_flash hardware_watchdog tinyusb_device tinyusb_board)
pico_enable_stdio_usb(rp2040_reader 0)
pico_enable_stdio_uart(rp2040_reader 0)
pico_add_extra_outputs(rp2040_reader)
