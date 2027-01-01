cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD pico2)
set(PICO_PLATFORM rp2350-arm-s)
include(pico_sdk_import.cmake)
project(rp2350_reader C CXX ASM)
pico_sdk_init()

add_executable(rp2350_reader ../rp2040/main.c) # RP2040版と同じソース
pico_set_binary_type(rp2350_reader no_flash) # RAMだけで動く。フラッシュには書き込まれない
target_include_directories(rp2350_reader PRIVATE ${CMAKE_CURRENT_LIST_DIR}/../rp2040)
target_link_libraries(rp2350_reader pico_stdlib hardware_flash hardware_watchdog pico_unique_id tinyusb_device tinyusb_board)
pico_enable_stdio_usb(rp2350_reader 0)
pico_enable_stdio_uart(rp2350_reader 0)
pico_add_extra_outputs(rp2350_reader)
include(../ram_flash.cmake)
