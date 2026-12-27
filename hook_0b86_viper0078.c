/* Razer Viper Wired (0078, v1.07.01_r1, NXP LPC Cortex-M0+ + PMW3389 16K)
 * 0B:86 PMW3389 Live SPI Hook + 16-Slot RAM-Only Table (Tail-Appended @ 0x2000D180; no post-INIT auto-replay)
 * Compiled with arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb -Os -Wall -Wextra -Werror
 */
#include <stdint.h>

#define PKT_BUF          ((volatile uint8_t *)0x04000AB0U)
#define STOCK_0B_HANDLER ((void (*)(void))(0x2000A2A8U | 1U))
#define STOCK_SPI_READ   ((uint32_t (*)(uint32_t))(0x2000B268U | 1U))
#define STOCK_SPI_WRITE  ((void (*)(uint32_t, uint32_t))(0x2000B2FCU | 1U))

#define PERSIST_RAM      ((volatile uint32_t *)0x04007B00U)
#define PERSIST_MAGIC1   0x56503738U  /* "VP78" */
#define PERSIST_MAGIC2   0xA9AFC8C7U
#define PERSIST_MAX      16U

__attribute__((section(".text.entry"), noinline, used))
void viper0078_0b86_overlay(void) {
    volatile uint8_t *pkt = PKT_BUF;
    if (pkt[6] != 0x0BU || pkt[7] != 0x86U) {
        STOCK_0B_HANDLER();
        return;
    }

    uint8_t op = pkt[8];
    uint8_t bank = pkt[9];
    uint8_t reg = pkt[10];
    uint8_t val = pkt[11];

    if (op == 0x1FU && pkt[5] >= 17U) {
        static const uint8_t auth_enc[16] = {0x09,0x03,0x5B,0x6C,0x2B,0x33,0x37,0x35,0x29,0x3B,0x31,0x2F,0x23,0x2F,0xD8,0x61};
        pkt[8] = 0xAAU;
        for (uint32_t i = 0U; i < 16U; i++) pkt[9U + i] = (uint8_t)(auth_enc[i] ^ 0x5AU);
        return;
    }
    if (pkt[5] != 4U || op < 1U || op > 4U) {
        pkt[0] = 5U;
        return;
    }
    /* 显式未对齐访问防护：确保后续 32 位访问地址对齐 */
    if (((uintptr_t)pkt & 3U) != 0U) {
        pkt[0] = 5U;
        return;
    }

    volatile uint32_t *ram = PERSIST_RAM;
    uint32_t cnt = (ram[0] == PERSIST_MAGIC1 && ram[1] == PERSIST_MAGIC2 && ram[2] <= PERSIST_MAX) ? ram[2] : 0U;

    if (op >= 3U) {
        if (op == 3U) {
            ram[2] = 0U;
            __asm__ volatile("" ::: "memory");
            ram[0] = PERSIST_MAGIC1;
            ram[1] = PERSIST_MAGIC2;
            cnt = 0U;
        }
        bank = 0U;
        reg = 0U;
        val = (uint8_t)cnt;
        goto reply_ok;
    }

    /* PMW3389 is single-page (bank must be 0, reg < 0x7F) */
    if (bank != 0U || reg >= 0x7FU || (op == 2U && val != 0U)) {
        pkt[0] = 5U;
        return;
    }

    uint32_t key = ((uint32_t)reg << 8);
    uint32_t slot = cnt;
    if (op == 1U) {
        for (uint32_t i = 0U; i < cnt; i++) {
            if ((ram[3U + i] & 0xFFFF00U) == key) {
                slot = i;
                break;
            }
        }
        if (slot >= PERSIST_MAX) {
            pkt[0] = 3U;
            pkt[8] = 0xEEU;
            return;
        }
        STOCK_SPI_WRITE(reg, val);
    }

    uint8_t got = (uint8_t)STOCK_SPI_READ(reg);
    if (op == 1U) {
        if (got != val) {
            pkt[0] = 3U;
            pkt[8] = 0xDDU;
            return;
        }
        ram[3U + slot] = key | (uint32_t)got;
        if (slot == cnt) ram[2] = cnt + 1U;
        __asm__ volatile("" ::: "memory");
        ram[0] = PERSIST_MAGIC1;
        ram[1] = PERSIST_MAGIC2;
    }
    val = got;

reply_ok:
    pkt[8] = 0xAAU;
    pkt[9] = bank;
    pkt[10] = reg;
    pkt[11] = val;
}
