# ViperWiredFirmwareTools 初代毒蝰有线版（0078）离线固件工具箱

> **2026-12-30 · 离线校验 / Offline only** · [本批文件与验证范围](OFFLINE.md) · [SHA-256](SHA256SUMS_OFFLINE.txt) · [JSON](offline-bundle.json)
> 未做真机刷写、掉电或恢复验收。仓库不分发厂商二进制。 / No device or recovery test; no vendor binaries.

> ViperWiredFirmwareTools — Razer Viper Wired (0078, PMW3389) Offline Firmware Unlock Toolkit

## 1. 硬件范围与安全边界 / Hardware Scope & Boundaries

- **适用型号 / Model**: Razer Viper Wired（初代毒蝰有线版，USB PID `0x0078`）
- **传感器 / Sensor**: PixArt PMW3389
- **官方基线 / Stock Base**: `Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe`（本仓不分发任何原厂二进制）
- **实机验证状态 / Physical Verification**: `physical_flash_verified: false`（**未做真机实测**，仅通过离线构建与 Unicorn ARM 仿真测试 T01–T09）
- **持久化边界 / Persistence**: 当前 `0B:86` 16 槽表仅保存在 RAM，断电或拔插 USB 后恢复原厂默认，需重新通过驱动应用。

## 2. 离线构建与配套驱动 / Offline Build & Companion Driver

1. 离线运行仿真回归：`python test_viper0078_unlock.py`（需自备官方基线更新器路径 via `VIPER0078_STOCK`）。
2. 离线合成解锁包与回滚包：`python build_viper0078_unlock.py --official "path\to\Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe" --out-dir out`
3. 配套驱动：使用 [RazerConfig](https://github.com/qimosakuyu/RazerConfig) 自动识别 `0x0078`（PMW3389）并开放角度微调、防休眠、直线修正与 LOD 控制。
4. 回滚说明：运行生成的回滚包可写入离线校验一致的原厂代码段；实际硬件是否允许降级恢复尚未经真机验证，刷写风险自担。
