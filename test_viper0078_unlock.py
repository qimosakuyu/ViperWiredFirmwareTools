"""Offline Unicorn ARM Cortex-M0+ closed-loop test suite for
Razer Viper Wired (0078, v1.07.01_r1, PMW3389 16K) 0B:86 Unlock.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_viper0078_unlock as bv

REQ_FLAG = 0x0400034A
PKT_BUF = 0x04000AB0


def load_stock() -> bytes:
    env_p = os.environ.get("VIPER0078_STOCK")
    if env_p and Path(env_p).is_file():
        return bv.load_stock_fw(Path(env_p))
    raise FileNotFoundError("Set VIPER0078_STOCK to stock Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe")


def make_pkt(cmd_class: int, cmd_id: int, args: bytes, data_size: int | None = None, bad_xor: bool = False) -> bytes:
    pkt = bytearray(90)
    pkt[1] = 0x1F
    pkt[5] = len(args) if data_size is None else data_size
    pkt[6] = cmd_class
    pkt[7] = cmd_id
    pkt[8 : 8 + len(args)] = args
    x = 0
    for b in pkt[2:88]:
        x ^= b
    pkt[88] = (x ^ 0xFF) if bad_xor else x
    return bytes(pkt)


class Viper0078Harness:
    def __init__(self, img: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0x20000000, 0x20000)
        self.uc.mem_map(0x04000000, 0x10000)
        self.uc.mem_write(bv.BASE, img)
        self.sensor: dict[int, int] = {
            0x10: 0x20,  # PMW3389 Config2 (Rest_En=1, bit 5)
            0x11: 0x00,  # PMW3389 Angle_Tune (0 deg)
            0x42: 0x00,  # PMW3389 Angle_Snap (off, bit 7)
            0x63: 0x02,  # PMW3389 Lift_Config (LOD 2mm)
        }
        self.read_override: dict[int, int] = {}
        self.stock_0b_calls = 0
        self.uc.hook_add(UC_HOOK_CODE, self._on_code)

    def _on_code(self, uc, addr, _sz, _):
        if addr == 0x04007F00:
            uc.emu_stop()
            return
        if addr == bv.STOCK_SPI_WRITE:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0xFF
            val = uc.reg_read(UC_ARM_REG_R1) & 0xFF
            self.sensor[reg] = val
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            return
        if addr == bv.STOCK_SPI_READ:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0xFF
            val = self.read_override[reg] if reg in self.read_override else self.sensor.get(reg, 0)
            uc.reg_write(UC_ARM_REG_R0, val)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            return
        if addr == bv.STOCK_0B_HANDLER:
            self.stock_0b_calls += 1
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            return

    def send(self, cmd_class: int, cmd_id: int, args: bytes, *, data_size: int | None = None, bad_xor: bool = False) -> bytes:
        pkt = make_pkt(cmd_class, cmd_id, args, data_size=data_size, bad_xor=bad_xor)
        self.uc.mem_write(PKT_BUF, pkt)
        self.uc.mem_write(REQ_FLAG, b"\x01")
        self.uc.reg_write(UC_ARM_REG_SP, bv.SP_INIT)
        self.uc.reg_write(UC_ARM_REG_LR, 0x04007F00 | 1)
        self.uc.emu_start(bv.DISPATCH_ENTRY | 1, 0x04007F00, count=100000)
        return bytes(self.uc.mem_read(PKT_BUF, 90))


def test_build_refuses_existing_output() -> None:
    with tempfile.TemporaryDirectory() as td:
        output = Path(td) / "existing.exe"
        sentinel = b"preserve-this-existing-artifact"
        output.write_bytes(sentinel)
        try:
            bv.build_sfx(Path(td) / "missing-official.exe", output, None, "1.99.00")
        except FileExistsError:
            pass
        else:
            raise AssertionError("build_sfx must refuse an existing output path")
        assert output.read_bytes() == sentinel, "existing output was modified"


def run_all() -> None:
    test_build_refuses_existing_output()
    stock = load_stock()
    patched, meta = bv.build_unlock_image(stock)
    passed = 0

    def ok(name: str, detail: str = "") -> None:
        nonlocal passed
        passed += 1
        print(f"  [PASS {passed:02d}] {name}" + (f" ({detail})" if detail else ""))

    h = Viper0078Harness(patched)

    # T01: PMW3389 Config2 (0x10) disable Rest_En + readback
    r = h.send(0x0B, 0x86, bytes([1, 0x00, 0x10, 0x00]))
    assert r[0] == 2 and r[8] == 0xAA and r[11] == 0x00 and h.sensor[0x10] == 0x00
    ok("T01 0B:86 WRITE PMW3389 0x10 Config2 (Disable Rest)", "0x20 -> 0x00")

    # T02: PMW3389 Angle_Tune (0x11) hardware rotation compensation write & read
    r = h.send(0x0B, 0x86, bytes([1, 0x00, 0x11, 0x04]))
    assert r[0] == 2 and r[8] == 0xAA and r[11] == 0x04 and h.sensor[0x11] == 0x04
    r = h.send(0x0B, 0x86, bytes([2, 0x00, 0x11, 0x00]))
    assert r[0] == 2 and r[8] == 0xAA and r[11] == 0x04
    ok("T02 0B:86 WRITE/READ PMW3389 0x11 Angle_Tune", "0x04 (+4 deg) verified")

    # T03: op=4 QUERY count & op=3 CLEAR
    assert h.send(0x0B, 0x86, bytes([4, 0, 0, 0]))[11] == 2
    assert h.send(0x0B, 0x86, bytes([3, 0, 0, 0]))[11] == 0
    ok("T03 0B:86 op=4 QUERY & op=3 CLEAR", "count 2 -> 0")

    # T04: 16-slot full table returns 0xEE on 17th entry
    for i in range(16):
        assert h.send(0x0B, 0x86, bytes([1, 0x00, 0x10 + i, 0x01]))[8] == 0xAA
    r_full = h.send(0x0B, 0x86, bytes([1, 0x00, 0x30, 0x01]))
    assert r_full[0] == 3 and r_full[8] == 0xEE
    ok("T04 16-slot RAM table full guard", "0xEE on 17th entry")

    # T05: Reject non-zero bank (PMW3389 single-page), reg>=0x7F, invalid op, bad XOR
    assert h.send(0x0B, 0x86, bytes([1, 0x01, 0x11, 0x00]))[0] == 5
    assert h.send(0x0B, 0x86, bytes([1, 0x00, 0x7F, 0x00]))[0] == 5
    assert h.send(0x0B, 0x86, bytes([2, 0x00, 0x11, 0x01]))[0] == 5
    assert h.send(0x0B, 0x86, bytes([1, 0x00, 0x11, 0x00]), bad_xor=True)[0] == 3
    ok("T05 Single-page bank!=0 / invalid / bad-XOR reject", "status=5 / status=3")

    # T05a: op=0 (invalid) rejects with status=5
    assert h.send(0x0B, 0x86, bytes([0, 0x00, 0x11, 0x00]))[0] == 5
    ok("T05a op=0 invalid rejects", "status=5")

    # T05b: op=5 (invalid) rejects with status=5
    assert h.send(0x0B, 0x86, bytes([5, 0x00, 0x11, 0x00]))[0] == 5
    ok("T05b op=5 invalid rejects", "status=5")

    # T06: Stock 0x0B passthrough
    h.send(0x0B, 0x01, bytes([0, 0, 0, 0]))
    assert h.stock_0b_calls == 1
    ok("T06 Stock 0x0B passthrough", "routed to 0x2000A2A8")

    # T07: Internal FW version bumped to v1.99.00 (00:81 / 00:87)
    r81 = h.send(0x00, 0x81, b"", data_size=2)
    r87 = h.send(0x00, 0x87, b"", data_size=4)
    assert r81[0] == 2 and r81[8:10] == bytes([1, 99])
    assert r87[0] == 2 and r87[8:12] == bytes([1, 99, 0, 0])
    ok("T07 Internal FW version (00:81 / 00:87)", "reports v1.99.00 (01 63 00 00)")

    # T08: op=0x1F Auth Fingerprint (modelId=0x36, author=qimosakuyu)
    r_auth = h.send(0x0B, 0x86, bytes([0x1F]) + bytes(16), data_size=17)
    assert r_auth[8] == 0xAA and r_auth[9:11] == b"SY" and r_auth[11] == 1 and r_auth[12] == 0x36
    assert r_auth[13:23] == b"qimosakuyu"
    ok("T08 0B:86 op=0x1F Auth Fingerprint", "SY v1 modelId=0x36 qimosakuyu")

    # T09: op=1 readback mismatch returns status=3, 0xDD and does NOT pollute RAM table
    assert h.send(0x0B, 0x86, bytes([3, 0, 0, 0]))[11] == 0
    h.read_override[0x42] = 0x00
    r_dd = h.send(0x0B, 0x86, bytes([1, 0x00, 0x42, 0x80]))
    h.read_override.clear()
    assert r_dd[0] == 3 and r_dd[8] == 0xDD
    assert h.send(0x0B, 0x86, bytes([4, 0, 0, 0]))[11] == 0
    ok("T09 0B:86 op=1 readback mismatch", "status=3, 0xDD, RAM count remains 0")

    print(f"\nALL {passed}/{passed} VIPER0078 UNLOCK TESTS PASSED! (hook={meta['hook_bytes']} B @ {meta['overlay_va']})")


if __name__ == "__main__":
    run_all()
