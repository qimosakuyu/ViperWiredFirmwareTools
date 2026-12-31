"""Offline tail-appended PMW3389 0B:86 Unlock + Version Bump builder for
Razer Viper Wired (0078, v1.07.01_r1, NXP LPC Cortex-M0+ + PMW3389 16K).

Appends compiled 0B:86 hook to unused tail Flash @ 0x2000D180, bumps internal
firmware version (00:81 / 00:87 @ 0x2000BB1C) from v1.07.01 -> v1.99.00, and
rebuilds the offline SFX EXE via .NET ResourceWriter with full readback checks.

Strictly offline: never runs any vendor updater and never touches hardware.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import io
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from output_guard import create_owned_temp, cleanup_owned_temp, publish_verified_outputs

HERE = Path(__file__).resolve().parent

BASE = 0x20000000
ORIG_SIZE = 53612                  # 0xD16C
OVERLAY_VA = 0x2000D180            # Tail blank Flash region
SP_INIT = 0x04007FFC

DISPATCH_ENTRY = 0x2000A0F4
HOOK_0B_CALL_SITE = 0x2000A172
STOCK_0B_HANDLER = 0x2000A2A8
STOCK_SPI_READ = 0x2000B268
STOCK_SPI_WRITE = 0x2000B2FC

INTERNAL_VER_VA = 0x2000BB1C
INTERNAL_VER_STOCK = bytes([1, 7, 1])
INTERNAL_VER_PATCHED = bytes([1, 99, 0])  # v1.99.00 matches UPGRADE_GATE_VER

OFFICIAL_FILENAME = "Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe"
EXPECTED_OFFICIAL_EXE_SHA256 = "6176814b9afdb66f1109aeec6d3c3bc2d1ffed949438558978e8356a14ce3195"
ZIP_START_OFFSET = 0x0004D800
UPGRADE_GATE_VER = "1.99.00"
ROLLBACK_GATE_VER = "9.99.99"
STOCK_VER = "1.07.01"


def encode_bl(src: int, dst: int) -> bytes:
    off = dst - (src + 4)
    assert -(1 << 24) <= off < (1 << 24) and (off & 1) == 0
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (1 ^ i1) ^ s
    j2 = (1 ^ i2) ^ s
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    return struct.pack("<HH", 0xF000 | (s << 10) | imm10, 0xD000 | (j1 << 13) | (j2 << 11) | imm11)


def _read_7bit_int(data: bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("Truncated 7-bit integer")
        b = data[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
        if shift > 35:
            raise ValueError("7-bit integer overflow")


def parse_dotnet_resources(data: bytes) -> dict[str, dict]:
    if len(data) < 12:
        raise ValueError("Truncated .resources stream")
    magic, = struct.unpack_from("<I", data, 0)
    if magic != 0xBEEFCACE:
        raise ValueError(f"Invalid .resources magic: 0x{magic:08X}")
    _, hdr_size = struct.unpack_from("<II", data, 4)
    pos = 12 + hdr_size
    if pos + 12 > len(data):
        raise ValueError("Truncated .resources header")
    _, num_res, num_types = struct.unpack_from("<III", data, pos)
    if num_res > 10000 or num_types > 10000:
        raise ValueError(f"Unreasonable .resources counts: num_res={num_res}, num_types={num_types}")
    pos += 12
    for _ in range(num_types):
        n, pos = _read_7bit_int(data, pos)
        if pos + n > len(data):
            raise ValueError("Truncated .resources type name")
        pos += n
    pos = (pos + 7) & ~7
    pos += 4 * num_res
    if pos + 4 * num_res + 4 > len(data):
        raise ValueError("Truncated .resources name table")
    name_offs = struct.unpack_from(f"<{num_res}I", data, pos)
    pos += 4 * num_res
    data_sec = struct.unpack_from("<I", data, pos)[0]
    name_sec = pos + 4
    entries = {}
    for noff in name_offs:
        n, p = _read_7bit_int(data, name_sec + noff)
        if p + n + 4 > len(data):
            raise ValueError("Truncated .resources entry name")
        name = data[p : p + n].decode("utf-16le")
        doff = struct.unpack_from("<I", data, p + n)[0]
        tcode, dp = _read_7bit_int(data, data_sec + doff)
        if tcode == 1:
            slen, dp = _read_7bit_int(data, dp)
            if dp + slen > len(data):
                raise ValueError("Truncated .resources string value")
            val = data[dp : dp + slen].decode("utf-8")
            entries[name] = {"val": val, "str_offset": dp, "str_len": slen}
        elif tcode == 8:
            if dp + 4 > len(data):
                raise ValueError("Truncated .resources int32 value")
            entries[name] = {"val": struct.unpack_from("<i", data, dp)[0]}
    return entries


def decode_ihex(entries: dict[str, dict], prefix: str) -> bytes:
    items = sorted((int(k[len(prefix):]), entries[k]["val"]) for k in entries if k.startswith(prefix) and k[len(prefix):].isdigit())
    chunks = {}
    cur = 0
    for _, line in items:
        s = line.strip()
        assert s.startswith(":"), f"Invalid Intel HEX prefix: {s[:20]}"
        rec = bytes.fromhex(s[1:])
        assert len(rec) >= 5 and len(rec) == 5 + rec[0] and (sum(rec) & 0xFF) == 0, f"Invalid Intel HEX record: {s[:20]}"
        _, addr, kind, payload = rec[0], int.from_bytes(rec[1:3], "big"), rec[3], rec[4:-1]
        if kind == 2:
            assert len(payload) == 2, f"Bad IHEX type 02 length: {len(payload)}"
            cur = int.from_bytes(payload, "big") << 4
        elif kind == 4:
            assert len(payload) == 2, f"Bad IHEX type 04 length: {len(payload)}"
            cur = int.from_bytes(payload, "big") << 16
        elif kind == 0:
            chunks[cur + addr] = payload
        elif kind == 1:
            assert len(payload) == 0, f"Bad IHEX EOF length: {len(payload)}"
            break
    assert chunks, f"Empty IHEX image for prefix {prefix}"
    lo = min(chunks)
    assert lo == BASE, f"Unexpected IHEX base address: 0x{lo:08X}"
    hi = max(a + len(p) for a, p in chunks.items())
    out = bytearray(b"\xFF" * (hi - lo))
    for a, p in chunks.items():
        out[a - lo : a - lo + len(p)] = p
    return bytes(out)


def encode_ihex_lines(fw: bytes, base_va: int = BASE, start_addr: int = 0x200000C1) -> list[str]:
    def rec(addr: int, kind: int, payload: bytes) -> str:
        raw = bytes([len(payload), (addr >> 8) & 0xFF, addr & 0xFF, kind]) + payload
        cs = (-sum(raw)) & 0xFF
        return ":" + (raw + bytes([cs])).hex().upper()

    lines = [rec(0, 4, struct.pack(">H", (base_va >> 16) & 0xFFFF))]
    cur_hi = (base_va >> 16) & 0xFFFF
    for off in range(0, len(fw), 16):
        va = base_va + off
        hi = (va >> 16) & 0xFFFF
        if hi != cur_hi:
            lines.append(rec(0, 4, struct.pack(">H", hi)))
            cur_hi = hi
        lines.append(rec(va & 0xFFFF, 0, fw[off : off + 16]))
    lines.append(rec(0, 5, struct.pack(">I", start_addr)))
    lines.append(rec(0, 1, b""))
    return lines


def load_stock_fw(official_exe: Path) -> bytes:
    raw = official_exe.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest().lower()
    if actual_sha != EXPECTED_OFFICIAL_EXE_SHA256:
        raise ValueError(f"Official EXE SHA-256 mismatch: {actual_sha} != {EXPECTED_OFFICIAL_EXE_SHA256}")
    if raw[ZIP_START_OFFSET : ZIP_START_OFFSET + 4] != b"PK\x03\x04":
        raise ValueError("SFX ZIP start signature mismatch")
    with zipfile.ZipFile(io.BytesIO(raw[ZIP_START_OFFSET:]), "r") as zf:
        assert zf.testzip() is None, "Official SFX ZIP CRC check failed"
        ents = parse_dotnet_resources(zf.read("DeviceUpdater.resources"))
    line_num = ents.get("DevFWLineNum", {}).get("val")
    if line_num is None or not isinstance(line_num, int) or line_num <= 0:
        raise ValueError(f"Invalid DevFWLineNum: {line_num!r}")
    fw = decode_ihex(ents, "DevFWLine")
    assert len(fw) == ORIG_SIZE, f"Unexpected DevFW size: {len(fw)}"
    if line_num != len([k for k in ents if k.startswith("DevFWLine") and k[len("DevFWLine"):].isdigit()]):
        raise ValueError(f"DevFWLineNum mismatch: {line_num} != actual IHEX line count")
    return fw


def _find_tool(name: str) -> str:
    if name == "arm-none-eabi-gcc":
        env_gcc = os.environ.get("ARM_NONE_EABI_GCC")
        if env_gcc and Path(env_gcc).is_file():
            return env_gcc
    env_dir = os.environ.get("ARM_GCC_DIR")
    if env_dir:
        base = Path(env_dir)
        for cand in (base / name, base / f"{name}.exe", base / "bin" / name, base / "bin" / f"{name}.exe"):
            if cand.is_file():
                return str(cand)
    hit = shutil.which(name)
    if hit:
        return hit
    if os.name == "nt":
        roots = [
            Path(p)
            for p in (
                os.environ.get("ProgramFiles(x86)"),
                os.environ.get("ProgramFiles"),
                os.environ.get("SystemDrive", "C:") + "/Tools",
            )
            if p
        ]
        for root in roots:
            if not root.is_dir():
                continue
            for pat in (
                f"Arm GNU Toolchain arm-none-eabi/*/bin/{name}.exe",
                f"xpack-arm-none-eabi-gcc*/bin/{name}.exe",
            ):
                for cand in sorted(root.glob(pat), reverse=True):
                    if cand.is_file():
                        return str(cand)
    raise FileNotFoundError(
        f"Tool not found: {name}. Install Arm GNU Toolchain on PATH or set ARM_GCC_DIR / ARM_NONE_EABI_GCC."
    )


def compile_hook() -> bytes:
    gcc = _find_tool("arm-none-eabi-gcc")
    objcopy = _find_tool("arm-none-eabi-objcopy")
    with tempfile.TemporaryDirectory() as td:
        elf = Path(td) / "hook.elf"
        bin_p = Path(td) / "hook.bin"
        subprocess.run(
            [
                gcc, "-mcpu=cortex-m0plus", "-mthumb", "-Os",
                "-Wall", "-Wextra", "-Werror",
                "-ffreestanding", "-nostdlib", "-fno-builtin",
                "-T", str(HERE / "hook_0b86_viper0078.ld"),
                str(HERE / "hook_0b86_viper0078.c"),
                "-o", str(elf),
            ],
            check=True,
        )
        subprocess.run([objcopy, "-O", "binary", "-j", ".text", str(elf), str(bin_p)], check=True)
        code = bin_p.read_bytes()
    assert 0 < len(code) <= 2048
    return code


def build_unlock_image(stock_img: bytes) -> tuple[bytes, dict]:
    assert len(stock_img) == ORIG_SIZE
    hook_code = compile_hook()
    mut = bytearray(stock_img)

    assert mut[HOOK_0B_CALL_SITE - BASE : HOOK_0B_CALL_SITE - BASE + 4] == encode_bl(HOOK_0B_CALL_SITE, STOCK_0B_HANDLER)
    assert mut[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] == INTERNAL_VER_STOCK

    mut[HOOK_0B_CALL_SITE - BASE : HOOK_0B_CALL_SITE - BASE + 4] = encode_bl(HOOK_0B_CALL_SITE, OVERLAY_VA)
    mut[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] = INTERNAL_VER_PATCHED

    pad = (OVERLAY_VA - BASE) - len(mut)
    assert pad >= 0
    mut.extend(b"\xFF" * pad)
    mut.extend(hook_code)
    meta = {
        "orig_size": ORIG_SIZE,
        "new_size": len(mut),
        "overlay_va": hex(OVERLAY_VA),
        "hook_bytes": len(hook_code),
        "fw_sha256": hashlib.sha256(mut).hexdigest(),
    }
    return bytes(mut), meta


def _rebuild_dotnet_resources(orig_res: bytes, new_ver: str, new_lines: list[str] | None) -> bytes:
    assert re.fullmatch(r"\d+\.\d+\.\d+", new_ver), f"Invalid version string: {new_ver!r}"
    with tempfile.TemporaryDirectory() as td:
        in_p = Path(td) / "in.resources"
        out_p = Path(td) / "out.resources"
        lines_p = Path(td) / "lines.txt"
        in_p.write_bytes(orig_res)
        if new_lines is not None:
            lines_p.write_text("\n".join(new_lines), encoding="ascii")
        ps = r"""
$rr = New-Object System.Resources.ResourceReader($env:VW_IN)
$rw = New-Object System.Resources.ResourceWriter($env:VW_OUT)
$hasNew = Test-Path -LiteralPath $env:VW_LINES
$en = $rr.GetEnumerator()
while ($en.MoveNext()) {
    $k = [string]$en.Key
    $v = $en.Value
    if ($hasNew -and ($k -match '^DevFWLine\d+$' -or $k -eq 'DevFWLineNum')) { continue }
    if ($k -eq 'DevFWVer') { $v = $env:VW_VER }
    $rw.AddResource($k, $v)
}
$rr.Close()
if ($hasNew) {
    $arr = Get-Content -LiteralPath $env:VW_LINES -Encoding Ascii
    for ($i = 0; $i -lt $arr.Length; $i++) {
        $rw.AddResource(('DevFWLine' + $i), [string]$arr[$i])
    }
    $rw.AddResource('DevFWLineNum', [int]$arr.Length)
}
$rw.Generate()
$rw.Close()
"""
        env = os.environ.copy()
        env["VW_IN"] = str(in_p)
        env["VW_OUT"] = str(out_p)
        env["VW_LINES"] = str(lines_p)
        env["VW_VER"] = new_ver
        ps_exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        if not os.path.isfile(ps_exe):
            ps_exe = "powershell"
        subprocess.run([ps_exe, "-NoProfile", "-Command", ps], check=True, env=env)
        return out_p.read_bytes()


def _calc_pe_checksum(data: bytes) -> int:
    pe_off, = struct.unpack_from("<I", data, 0x3C)
    csum_off = pe_off + 24 + 64
    total = 0
    for i in range(0, len(data), 2):
        if i == csum_off or i == csum_off + 2:
            continue
        w = data[i] | ((data[i + 1] << 8) if i + 1 < len(data) else 0)
        total += w
        total = (total & 0xFFFF) + (total >> 16)
    total = (total & 0xFFFF) + (total >> 16)
    return (total + len(data)) & 0xFFFFFFFF


def build_sfx(official_exe: Path, output_exe: Path, fw_target: bytes | None, gate_ver: str) -> dict:
    if output_exe.exists():
        raise FileExistsError(f"Output already exists; choose a new path to preserve the existing artifact: {output_exe}")
    if not official_exe.is_file():
        raise FileNotFoundError(f"Official input not found: {official_exe}")
    if official_exe.resolve() == output_exe.resolve():
        raise ValueError(f"Output path must not be the same file as official input: {output_exe}")
    raw = official_exe.read_bytes()
    if raw[ZIP_START_OFFSET : ZIP_START_OFFSET + 4] != b"PK\x03\x04":
        raise ValueError("SFX ZIP start signature mismatch")
    with zipfile.ZipFile(io.BytesIO(raw[ZIP_START_OFFSET:]), "r") as old_zip:
        res_bytes = old_zip.read("DeviceUpdater.resources")
        entries = parse_dotnet_resources(res_bytes)
        off_fw = decode_ihex(entries, "DevFWLine")
        assert len(off_fw) == ORIG_SIZE

        new_lines = encode_ihex_lines(fw_target) if fw_target is not None else None
        new_res = _rebuild_dotnet_resources(res_bytes, gate_ver, new_lines)

        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as nz:
            for info in old_zip.infolist():
                data = new_res if info.filename == "DeviceUpdater.resources" else old_zip.read(info.filename)
                zi = zipfile.ZipInfo(filename=info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                nz.writestr(zi, data, compress_type=info.compress_type)
    zip_bytes = zbuf.getvalue()

    sfx_mut = bytearray(raw[:ZIP_START_OFFSET])
    pe_off, = struct.unpack_from("<I", sfx_mut, 0x3C)
    opt_magic, = struct.unpack_from("<H", sfx_mut, pe_off + 24)
    assert opt_magic in (0x10B, 0x20B), f"Unsupported PE optional magic: 0x{opt_magic:X}"
    dd_off = pe_off + 24 + (96 if opt_magic == 0x10B else 112)
    struct.pack_into("<II", sfx_mut, dd_off + 32, 0, 0)
    final_exe = bytearray(sfx_mut) + zip_bytes
    csum_off = pe_off + 24 + 64
    struct.pack_into("<I", final_exe, csum_off, _calc_pe_checksum(final_exe))

    output_exe.parent.mkdir(parents=True, exist_ok=True)
    tmp_out, tmp_stream, tmp_identity = create_owned_temp(output_exe)
    try:
        with tmp_stream as f:
            f.write(final_exe)
            f.flush()
            os.fsync(f.fileno())
        rb = tmp_out.read_bytes()
        assert _calc_pe_checksum(rb) == struct.unpack_from("<I", rb, csum_off)[0]
        assert struct.unpack_from("<II", rb, dd_off + 32) == (0, 0)
        with zipfile.ZipFile(io.BytesIO(rb[ZIP_START_OFFSET:]), "r") as rb_zip:
            assert rb_zip.testzip() is None
            rb_ent = parse_dotnet_resources(rb_zip.read("DeviceUpdater.resources"))
        assert rb_ent["DevFWVer"]["val"] == gate_ver
        if new_lines is not None:
            if rb_ent["DevFWLineNum"]["val"] != len(new_lines):
                raise RuntimeError(f"DevFWLineNum mismatch: {rb_ent['DevFWLineNum']['val']} != {len(new_lines)}")
        rb_fw = decode_ihex(rb_ent, "DevFWLine")
        expected_fw = off_fw if fw_target is None else fw_target
        assert rb_fw == expected_fw
        # Atomically install without replacing an existing candidate (same-directory hard link).
        os.link(tmp_out, output_exe)
    finally:
        cleanup_owned_temp(tmp_out, tmp_identity)
    return {
        "path": str(output_exe), "size": len(rb),
        "sha256": hashlib.sha256(rb).hexdigest(),
        "gate_ver": gate_ver,
        "fw_len": len(rb_fw),
        "fw_sha256": hashlib.sha256(rb_fw).hexdigest(),
    }



def publish_output_pair(staged_paths: list[Path], final_paths: list[Path], marker_path: Path) -> None:
    records = []
    expected = {}
    for path in staged_paths:
        raw = path.read_bytes()
        record = {"name": path.name, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        records.append(record)
        expected[path.name] = (len(raw), record["sha256"])
    marker_bytes = (json.dumps({"status": "VERIFIED_COMPLETE", "artifacts": records},
                               ensure_ascii=False, indent=2)).encode("utf-8")

    def verify(path: Path) -> None:
        raw = path.read_bytes()
        size, digest = expected[path.name]
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("Output-set readback mismatch: " + str(path))

    publish_verified_outputs(staged_paths, final_paths, marker_path, marker_bytes, verify)

def main() -> None:
    ap = argparse.ArgumentParser(description="Build Viper Wired (0078) PMW3389 0B:86 Unlock + Rollback EXEs")
    ap.add_argument("--official", required=True, help="Path to stock Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe")
    ap.add_argument("--out-dir", default=str(HERE / "out"), help="Output directory")
    args = ap.parse_args()

    official_exe = Path(args.official)
    out_dir = Path(args.out_dir)
    stock_fw = load_stock_fw(official_exe)
    patched_fw, meta = build_unlock_image(stock_fw)
    print("BUILD META:", meta)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_u = out_dir / f"ViperWired_0078_Unlock_v{UPGRADE_GATE_VER}.exe"
    out_r = out_dir / f"ViperWired_0078_Rollback_v{STOCK_VER}.exe"
    with tempfile.TemporaryDirectory(prefix=".r3-viper0078-", dir=out_dir) as stage_dir:
        stage = Path(stage_dir)
        staged_u, staged_r = stage / out_u.name, stage / out_r.name
        r_unlock = build_sfx(official_exe, staged_u, patched_fw, UPGRADE_GATE_VER)
        r_roll = build_sfx(official_exe, staged_r, None, ROLLBACK_GATE_VER)
        publish_output_pair([staged_u, staged_r], [out_u, out_r],
                             out_dir / f"{out_u.stem}-build-complete.json")
    r_unlock["path"] = str(out_u)
    r_roll["path"] = str(out_r)
    print("UNLOCK  :", r_unlock)
    print("ROLLBACK:", r_roll)
    print("VIPER0078_UNLOCK_EXE_VERIFIED_OK")


if __name__ == "__main__":
    main()
