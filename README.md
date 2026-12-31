# Viper Wired (0078) Firmware Tools

> [!WARNING]
> **使用前必读 · 非官方 · 本批仅离线验证**　实验性固件研究工具，不是官方更新器。错刷可能造成鼠标或接收器永久失效，回滚不保证成功。普通调参无需刷固件。
> [完整风险和责任边界 / Read before use](DISCLAIMER.md) · [许可 / License](LICENSE) · [反馈 / Issues](https://github.com/qimosakuyu/ViperWiredFirmwareTools/issues)
> Experimental firmware tools. The mouse or receiver can become permanently unusable. Recovery is not guaranteed. Offline checks only; no hardware validation.

> **2026-12-30 · 离线校验 / Offline only** · [本批文件与验证范围](OFFLINE.md) · [SHA-256](SHA256SUMS_OFFLINE.txt) · [JSON](offline-bundle.json)
> 未做真机刷写、掉电或恢复验收。仓库不分发厂商二进制。 / No device or recovery test; no vendor binaries.


> **高风险实验性固件工具 · 独立非官方项目 / Unofficial Research Project**
> 本仓库遵守零厂商专有分发原则，**不分发**任何官方更新器 `.exe` 或专有固件二进制，仅提供原创开源源码、离线构建脚本与 Unicorn ARM 仿真测试。刷写非官方固件存在变砖与失保风险；当前实机刷写与降级恢复**未验证**（`physical_flash_verified: false`，未做真机实测），一切风险由使用者自行承担。

**仅适用于初代毒蝰有线版（Razer Viper 有线，官方基线 v1.07.01）。**

## 核心解放功能

搭配开源驱动实时调节初代毒蝰传感器原本被雷云隐藏的底层能力：

- **离线候选能力**：源码包含传感器角度校正相关的离线分析与构建逻辑；±30°范围内的实体设备效果尚未完成真机验证，不应视为已确认的硬件能力。
- **禁用传感器休眠候选**：源码包含传感器 Run/Rest 设置路径；设备是否接受、Rest 状态及首帧唤醒延迟均未完成真机验证。
- **直线修正与静默高度（LOD）候选**：源码包含相关寄存器映射；设备是否接受、轨迹变化与实际抬起/落地阈值均未完成真机验证。
- **版本标识与恢复边界**：候选包包含版本标识处理逻辑，但升级器识别行为及回滚包能否被实体设备接受均未完成真机验证；不得据此承诺升级完成或可恢复。
- **RAM 仅限当前会话（无自动重放）**：当前 `0B:86` 16 槽表仅存 RAM 用于查询与清表，不包含传感器初始化自动重放钩子；断电重启或拔插 USB 后需重新通过驱动应用高级传感器设置。

## 离线构建与测试

```powershell
# 1. 运行离线仿真测试
python test_viper0078_unlock.py

# 2. 离线合成解锁升级包与原厂回滚包（严格只读官方原版更新器）
python build_viper0078_unlock.py --official "path\to\Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe" --out-dir out
```

## 产物校验和（SHA-256）

- 解锁包：`ViperWired_0078_Unlock_v1.99.00.exe`（`10993303` B，`DevFWLineNum = 3383`）
  SHA-256: `91c782c70103101d7e0a256bcb4d0d25791890a2fafa5c419038d97d69120e25`
- 回滚包：`ViperWired_0078_Rollback_v1.07.01.exe`（`10992606` B）
  SHA-256: `ad7ea213142a68452f6981b8fc53d245da356c825c956a9ee6a7cbad6b1b5bfc`

## 配套驱动 / Companion Driver

- **配套轻量驱动源码**：RazerConfig 源码包含 PMW3389（PID `0x0078`）设备分支；实体设备自动识别、刷写后兼容性和底层选项可用性均为 `NOT VERIFIED`。不要据此运行固件候选或连接设备刷写。

## 验证状态与使用边界 / Verification Status & Usage Boundary

本仓库当前仅有离线源码分析、构建与仿真证据；尚未完成实体设备刷写、角度校正效果、版本识别、断电保持、唤醒及官方恢复验收。驱动或升级器显示状态、离线仿真和文件哈希一致均不能单独证明硬件功能生效。真机验证完成前，不建议在唯一主力设备上尝试实验候选，也不得宣称回滚包必然可恢复。

<!-- LEGAL-NOTICE:START -->
## 安全红线与免责声明 / Safety Redline & Disclaimer
- **刷前四项自检**：① 核对精确型号与 USB PID（严禁跨型号混刷）；② 校验文件 SHA-256；③ 备好原厂回滚包；④ 知晓刷写可能导致保修失效或设备变砖，风险自担。
- **非官方与零原厂二进制 / Non-Affiliation & No Binaries**：独立社区研究项目，与 Razer Inc. 及 PixArt Imaging 无隶属关系，不含亦不分发任何受版权保护的原厂固件镜像；依据本仓 [LICENSE](LICENSE)（非商用许可）按原样（AS-IS）提供，反作弊与赛事合规由用户自负。
- **免费防骗 / Free & Anti-Scam**：完整源码与脚本均在 GitHub 免费获取，严禁商用与二手平台付费倒卖；作者不提供付费售后，请警惕二次打包篡改。
- **权利人通道与完整条款 / Contact & Full Terms**：权利人如有异议请通过 [GitHub Issues](https://github.com/qimosakuyu/ViperWiredFirmwareTools/issues) 联系核实处理；完整条款见 [DISCLAIMER.md](https://github.com/qimosakuyu/qimosakuyu/blob/main/DISCLAIMER.md)。
<!-- LEGAL-NOTICE:END -->
