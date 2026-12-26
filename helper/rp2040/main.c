// RP2040 / RP2350の外付けフラッシュのIDを読み、USBシリアル番号の文字列に載せて知らせる小さなプログラム。
// RAMだけで動き、フラッシュの消去・書き込みはしない。数秒後に自分で再起動し、元のプログラムに戻る。
//
// Reads the flash ID of an RP2040 or RP2350 board and reports it in the USB serial-number string.
// Runs from RAM only and never erases or writes flash. Restarts by itself after a few seconds.
//
// SPDX-License-Identifier: MIT
//
// 文字列の形 / format:
//   RP2040: "MCUA1" + ROM版(1桁16進) + JEDEC ID(6桁) + フラッシュの固有番号(16桁)
//   RP2350: "MCUB1" + ROM版(1桁16進) + JEDEC ID(6桁) + チップID(16桁)
#include <string.h>
#include "bsp/board_api.h"
#include "hardware/flash.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/stdlib.h"
#include "tusb.h"
#if PICO_RP2350
#include "pico/unique_id.h"
#define TAG "MCUB1"
#define PRODUCT "MCU Appraiser RP2350 reader"
#define PID 0x0009  // Pico SDKの標準ID (RP2350 CDC)
#else
#define TAG "MCUA1"
#define PRODUCT "MCU Appraiser RP2040 reader"
#define PID 0x000a  // Pico SDKの標準ID (RP2040 CDC)
#endif

static char serial[5 + 1 + 6 + 16 + 1] = TAG;

static void put_hex(char **p, uint8_t v) {
    static const char d[] = "0123456789ABCDEF";
    *(*p)++ = d[v >> 4];
    *(*p)++ = d[v & 15];
}

static void read_ids(void) {
    char *p = serial + 5;
    *p++ = "0123456789ABCDEF"[*(const volatile uint8_t *)0x13 & 15];  // 内蔵ROMの版
    uint8_t tx[13] = {0x9f}, rx[13] = {0};  // JEDEC ID
    flash_do_cmd(tx, rx, 4);
    for (int i = 1; i < 4; i++) put_hex(&p, rx[i]);
#if PICO_RP2350
    pico_unique_board_id_t id;
    pico_get_unique_board_id(&id);  // 内蔵ROMから取れるチップ自身のID
    for (int i = 0; i < 8; i++) put_hex(&p, id.id[i]);
#else
    memset(tx, 0, sizeof tx);
    tx[0] = 0x4b;  // 固有番号
    flash_do_cmd(tx, rx, 13);
    for (int i = 5; i < 13; i++) put_hex(&p, rx[i]);
#endif
    *p = 0;
}

static const tusb_desc_device_t dev = {
    .bLength = sizeof(tusb_desc_device_t), .bDescriptorType = TUSB_DESC_DEVICE, .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC, .bDeviceSubClass = MISC_SUBCLASS_COMMON, .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE, .idVendor = 0x2e8a, .idProduct = PID,
    .bcdDevice = 0x0100, .iManufacturer = 1, .iProduct = 2, .iSerialNumber = 3, .bNumConfigurations = 1};

#define CFG_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN)
static const uint8_t cfg[] = {
    TUD_CONFIG_DESCRIPTOR(1, 2, 0, CFG_LEN, 0, 250),
    TUD_CDC_DESCRIPTOR(0, 0, 0x81, 8, 0x02, 0x82, 64)};

uint8_t const *tud_descriptor_device_cb(void) { return (uint8_t const *)&dev; }
uint8_t const *tud_descriptor_configuration_cb(uint8_t i) { (void)i; return cfg; }

uint16_t const *tud_descriptor_string_cb(uint8_t i, uint16_t lang) {
    (void)lang;
    static uint16_t buf[40];
    const char *s = i == 1 ? "MCU Appraiser" : i == 2 ? PRODUCT : i == 3 ? serial : NULL;
    size_t n = 0;
    if (i == 0) { buf[1] = 0x0409; n = 1; }
    else if (!s) return NULL;
    else for (; s[n] && n < 39; n++) buf[n + 1] = s[n];
    buf[0] = (uint16_t)(TUSB_DESC_STRING << 8 | (2 * n + 2));
    return buf;
}

int main(void) {
    read_ids();
    tusb_init();
    absolute_time_t end = make_timeout_time_ms(20000);  // PCに認識されなくても必ず終わる
    bool seen = false;
    while (!time_reached(end)) {
        tud_task();
        if (!seen && tud_mounted()) {
            seen = true;
            end = make_timeout_time_ms(5000);
        }
    }
    watchdog_reboot(0, 0, 0);
    while (true) tight_loop_contents();
}
