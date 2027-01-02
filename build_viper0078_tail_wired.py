#!/usr/bin/env python3
"""
build_viper0078_tail_wired.py
-----------------------------
Offline builder for Razer Viper Wired (PID 0078, LPC51U68 + PMW3389):
Preserves the existing 0B:86 unlock hook @ 0x2000D180 untouched, appends the
Cortex-M0+ USB0 SOF + EP1_IN adaptive late-read payload @ 0x2000DA00, patches
ONLY 2 BL instructions (0x20002AEE USB0 ISR & 0x20007B62 motion task), and
builds an offline preview SFX EXE (physical_flash_verified: false).
"""
from __future__ import annotations

import os
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import build_viper0078_unlock as base

HERE = Path(__file__).resolve().parent
TAIL_VA = 0x2000DA00
STATE_VA = 0x2000DC40

USB0_ISR_BL_SITE = 0x20002AEE
MOTION_TASK_BL_SITE = 0x20007B62

DEFAULT_OFFICIAL_EXE = Path(os.environ.get("RAZER_OFFICIAL_DIR", ".")) / "Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe"
OUT_EXE_NAME = "Viper_0078_v1.99.00_sync_lateread_preview.exe"


def compile_tail_hook() -> tuple[bytes, dict[str, int]]:
    gcc = base._find_tool("arm-none-eabi-gcc")
    objcopy = base._find_tool("arm-none-eabi-objcopy")
    nm = base._find_tool("arm-none-eabi-nm")

    src = HERE / "wired_lateread_viper0078.c"
    ld = HERE / "wired_lateread_viper0078.ld"
    with tempfile.TemporaryDirectory() as td:
        elf = Path(td) / "tail.elf"
        bin_path = Path(td) / "tail.bin"
        subprocess.run(
            [
                gcc,
                "-mcpu=cortex-m0plus",
                "-mthumb",
                "-Os",
                "-ffreestanding",
                "-nostdlib",
                "-fno-builtin",
                "-Wl,--gc-sections",
                f"-T{ld}",
                str(src),
                "-o",
                str(elf),
            ],
            check=True,
        )
        subprocess.run([objcopy, "-O", "binary", str(elf), str(bin_path)], check=True)
        nm_out = subprocess.check_output([nm, "-n", str(elf)], text=True)
        syms: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[2] in ("usb0_isr_hook", "motion_poll_hook"):
                syms[parts[2]] = int(parts[0], 16)
        assert "usb0_isr_hook" in syms and "motion_poll_hook" in syms, f"Missing syms: {syms}"
        raw = bin_path.read_bytes()
    assert len(raw) <= (STATE_VA - TAIL_VA), f"Tail payload too large: {len(raw)} B"
    return raw, syms


def build_tail_wired_image(stock_fw: bytes) -> tuple[bytes, dict]:
    unlocked_fw, unlock_meta = base.build_unlock_image(stock_fw)
    tail_bin, syms = compile_tail_hook()

    mut = bytearray(unlocked_fw)
    tail_off = TAIL_VA - base.BASE
    assert len(mut) <= tail_off, f"Unlock image overlaps TAIL_VA: 0x{base.BASE + len(mut):X} > 0x{TAIL_VA:X}"
    mut.extend(b"\xFF" * (tail_off - len(mut)))
    mut.extend(tail_bin)
    # Pad to 4-byte alignment
    if len(mut) % 4:
        mut.extend(b"\xFF" * (4 - (len(mut) % 4)))

    # Verify original BL instructions before patching
    orig_usb_bl = bytes(mut[USB0_ISR_BL_SITE - base.BASE : USB0_ISR_BL_SITE - base.BASE + 4])
    exp_usb_bl = base.encode_bl(USB0_ISR_BL_SITE, 0x20004BBC)
    assert orig_usb_bl == exp_usb_bl, f"Unexpected USB0 BL @ 0x{USB0_ISR_BL_SITE:X}: {orig_usb_bl.hex()}"

    orig_mot_bl = bytes(mut[MOTION_TASK_BL_SITE - base.BASE : MOTION_TASK_BL_SITE - base.BASE + 4])
    exp_mot_bl = base.encode_bl(MOTION_TASK_BL_SITE, 0x20007C38)
    assert orig_mot_bl == exp_mot_bl, f"Unexpected motion BL @ 0x{MOTION_TASK_BL_SITE:X}: {orig_mot_bl.hex()}"

    mut[USB0_ISR_BL_SITE - base.BASE : USB0_ISR_BL_SITE - base.BASE + 4] = base.encode_bl(
        USB0_ISR_BL_SITE, syms["usb0_isr_hook"]
    )
    mut[MOTION_TASK_BL_SITE - base.BASE : MOTION_TASK_BL_SITE - base.BASE + 4] = base.encode_bl(
        MOTION_TASK_BL_SITE, syms["motion_poll_hook"]
    )

    meta = {
        "model": "Razer Viper Wired (0078, LPC51U68 + PMW3389)",
        "unlock_meta": unlock_meta,
        "tail_va": hex(TAIL_VA),
        "tail_size": len(tail_bin),
        "state_va": hex(STATE_VA),
        "usb0_isr_hook": hex(syms["usb0_isr_hook"]),
        "motion_poll_hook": hex(syms["motion_poll_hook"]),
        "final_size": len(mut),
        "final_sha256": hashlib.sha256(mut).hexdigest(),
        "physical_flash_verified": False,
    }
    return bytes(mut), meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--official-exe", type=Path, default=DEFAULT_OFFICIAL_EXE)
    ap.add_argument("--out", type=Path, default=HERE / OUT_EXE_NAME)
    args = ap.parse_args()

    stock_fw = base.load_stock_fw(args.official_exe)
    patched_fw, meta = build_tail_wired_image(stock_fw)
    sfx_meta = base.build_sfx(args.official_exe, args.out, patched_fw, base.UPGRADE_GATE_VER)
    meta["sfx"] = {
        "output_exe": str(args.out),
        "size": args.out.stat().st_size,
        "sha256": hashlib.sha256(args.out.read_bytes()).hexdigest(),
        "gate_ver": base.UPGRADE_GATE_VER,
        "details": sfx_meta,
    }
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
