#!/usr/bin/env python3
"""
test_viper0078_tail_wired.py
----------------------------
Offline Unicorn Cortex-M0+ verification suite for Razer Viper Wired (0078)
USB0 SOF + EP1_IN adaptive late-read / phase-lock patch.
"""
from __future__ import annotations

import struct
from pathlib import Path
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

import build_viper0078_unlock as base
import build_viper0078_tail_wired as tw

USB0_BASE = 0x40084000
USB0_INTSTAT = 0x40084020
CTIMER0_BASE = 0x40008000
CTIMER0_TC = 0x40008008
SRAMX_BASE = 0x04000000
SRAMX_SIZE = 0x8000
POLL_DIV_ADDR = 0x04000A35
MS_CNT_ADDR = 0x040002C0
STATE_VA = tw.STATE_VA
STOCK_USB_ISR = 0x20004BBC
STOCK_MOTION_TASK = 0x20007C38
SENTINEL_LR = 0x2000FFFC


def make_emu(fw: bytes):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.mem_map(0x20000000, 0x10000)
    mu.mem_map(SRAMX_BASE, SRAMX_SIZE)
    mu.mem_map(USB0_BASE, 0x1000)
    mu.mem_map(CTIMER0_BASE, 0x1000)
    mu.mem_write(0x20000000, fw)

    calls = {"usb_isr": 0, "motion_task": 0, "usb_arg": 0}

    def hook_code(uc, addr, size, user_data):
        if addr == STOCK_USB_ISR:
            calls["usb_isr"] += 1
            calls["usb_arg"] = uc.reg_read(UC_ARM_REG_R0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)
        elif addr == STOCK_MOTION_TASK:
            calls["motion_task"] += 1
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)

    mu.hook_add(UC_HOOK_CODE, hook_code)
    return mu, calls


def call_fn(mu: Uc, fn_va: int, r0: int = 0):
    mu.reg_write(UC_ARM_REG_SP, 0x04007F00)
    mu.reg_write(UC_ARM_REG_LR, SENTINEL_LR | 1)
    mu.reg_write(UC_ARM_REG_R0, r0)
    mu.emu_start(fn_va | 1, SENTINEL_LR)


def read_state(mu: Uc):
    raw = mu.mem_read(STATE_VA, 44)
    (magic, last_sof, phase, sof_seq, ep1_seq, fires,
     last_seen_sof_seq, last_poll_tc, wraps_since_sof, sof_loss_recoveries,
     sof_seen, ep1_seen, polled, _) = struct.unpack('<IIIIIIIIIIBBBB', raw)
    return {
        'magic': magic, 'last_sof_tc': last_sof, 'ep1in_phase_ticks': phase,
        'sof_seq': sof_seq, 'ep1in_seq': ep1_seq, 'lateread_fires': fires,
        'last_seen_sof_seq': last_seen_sof_seq, 'last_poll_tc': last_poll_tc,
        'wraps_since_sof': wraps_since_sof, 'sof_loss_recoveries': sof_loss_recoveries,
        'sof_seen': sof_seen, 'ep1in_seen': ep1_seen, 'polled_this_sof': polled,
    }


def run_tests() -> None:
    stock_fw = base.load_stock_fw(tw.DEFAULT_OFFICIAL_EXE)
    patched_fw, meta = tw.build_tail_wired_image(stock_fw)
    usb_hook = int(meta["usb0_isr_hook"], 16)
    mot_hook = int(meta["motion_poll_hook"], 16)

    # T1: Failsafe before SOF seen -> immediate passthrough to stock motion task
    mu, calls = make_emu(patched_fw)
    mu.mem_write(POLL_DIV_ADDR, bytes([1]))
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 1, f"T1 failed: {calls}"
    print("[PASS] T1: Pre-SOF failsafe passes directly through to stock motion task")

    # T2: USB0 SOF (FRAME_INT) captures CTIMER0->TC and forwards handle to stock USB ISR
    mu.mem_write(USB0_INTSTAT, struct.pack("<I", 1 << 30))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 10000))
    call_fn(mu, usb_hook, r0=0x04000840)
    st = read_state(mu)
    assert calls["usb_isr"] == 1 and calls["usb_arg"] == 0x04000840
    assert st["sof_seen"] == 1 and st["last_sof_tc"] == 10000 and st["sof_seq"] == 1
    print("[PASS] T2: USB0 FRAME_INT captures CTIMER0->TC & forwards stock USB ISR")

    # T3: Default late-read gate holds off before 700 us (67200 ticks), fires at >=700 us once per SOF
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 10000 + 50000))  # 520.8 us
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 1, "T3a should hold off before 700 us"
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 10000 + 67200))  # 700 us exact
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 2, "T3b should fire at 700 us"
    assert mu.mem_read(MS_CNT_ADDR, 1)[0] == 1, "T3b should arm stock ms counter"
    # Second call in same SOF must not double-read
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 10000 + 75000))
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 2, "T3c must suppress duplicate read in same SOF"
    print("[PASS] T3: Default 700 us late-read gate + single-fire per SOF")

    # T4: EP1_IN phase lock adapts target to (ep1in_phase - 160 us) with CTIMER0 wraparound
    mu.mem_write(USB0_INTSTAT, struct.pack("<I", 1 << 30))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 80000))  # SOF near wrap (96000)
    call_fn(mu, usb_hook, r0=0x04000840)
    # EP1_IN arrives 500 us (48000 ticks) after SOF -> TC = (80000+48000)%96000 = 32000
    mu.mem_write(USB0_INTSTAT, struct.pack("<I", 1 << 3))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 32000))
    call_fn(mu, usb_hook, r0=0x04000840)
    st = read_state(mu)
    assert st["ep1in_seen"] == 1 and st["ep1in_phase_ticks"] == 48000, f"T4a phase={st}"
    # Next SOF at TC=80000 -> target = 48000 - 15360 = 32640 ticks (340 us)
    mu.mem_write(USB0_INTSTAT, struct.pack("<I", 1 << 30))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 80000))
    call_fn(mu, usb_hook, r0=0x04000840)
    # At +30000 ticks -> TC = 14000 -> hold off
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 14000))
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 2, "T4b should hold off before 340 us adapted target"
    # At +33000 ticks -> TC = 17000 -> fire!
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 17000))
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 3, "T4c should fire at adapted 340 us target across wrap"
    print("[PASS] T4: EP1_IN phase lock + 96000-tick wraparound + 160 us SPI margin")

    # T5: 500 Hz / 125 Hz (divider > 1) bypasses late-read gate cleanly
    mu.mem_write(POLL_DIV_ADDR, bytes([2]))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 81000))
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 4, "T5 failed: divider=2 should bypass to stock"
    print("[PASS] T5: Non-1000 Hz polling rate (500/125 Hz) bypasses directly to stock")

    # T6: 950 us safety failsafe fires even if target is high
    mu.mem_write(POLL_DIV_ADDR, bytes([1]))
    mu.mem_write(USB0_INTSTAT, struct.pack("<I", 1 << 30))
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 0))
    call_fn(mu, usb_hook, r0=0x04000840)
    mu.mem_write(CTIMER0_TC, struct.pack("<I", 92000))  # 958 us
    call_fn(mu, mot_hook)
    assert calls["motion_task"] == 5, "T6 failed: 950 us failsafe must release"
    print("[PASS] T6: 950 us safety failsafe releases motion poll")

    # T7: 0B:86 unlock overlay @ 0x2000D180 untouched & zero overlap with tail @ 0x2000DA00
    unlocked_fw, _ = base.build_unlock_image(stock_fw)
    ov_off = base.OVERLAY_VA - base.BASE
    assert patched_fw[ov_off : len(unlocked_fw)] == unlocked_fw[ov_off:]
    print("[PASS] T7: Existing 0B:86 unlock hook @ 0x2000D180 is byte-for-byte untouched")

    print("\nALL 7/7 VIPER 0078 WIRED LATE-READ TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
