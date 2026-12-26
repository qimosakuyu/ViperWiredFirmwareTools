# Viper Wired (0078) Firmware Tools

> **高风险实验性固件工具 · 独立非官方项目 / Unofficial Research Project**
> 本仓库遵守零厂商专有分发原则，**不分发**任何官方更新器 `.exe` 或专有固件二进制，仅提供原创开源源码、离线构建脚本与 Unicorn ARM 仿真测试。刷写非官方固件存在变砖与失保风险；当前实机刷写与降级恢复**未验证**，一切风险由使用者自行承担。

**仅适用于初代毒蝰有线版（Razer Viper 有线，官方基线 v1.07.01）。**

## 核心解放功能

搭配开源驱动实时调节初代毒蝰传感器原本被雷云隐藏的底层能力：

- **硬件角度旋转微调（±30°）**：原厂初代毒蝰从未开放过角度校正，刷完可以直接在传感器硬件层微调握鼠偏角。
- **禁用传感器休眠**：阻止传感器进入休眠状态，架枪静止后突然拉枪零唤醒延迟。
- **直线修正与静默高度（LOD）调节**：支持实时开关与微调。
- **真实版本号同步更新**：刷完重启后升级器直接识别新版本并完成流程，不会与原厂混淆；需要还原时刷生成的回滚包即可退回官方原厂。
- **RAM 仅限当前会话（无自动重放）**：当前 `0B:86` 16 槽表仅存 RAM 用于查询与清表，不包含传感器初始化自动重放钩子；断电重启或拔插 USB 后需重新通过驱动应用高级传感器设置。

## 离线构建与测试

```powershell
# 1. 运行离线仿真测试
python test_viper0078_unlock.py

# 2. 离线合成解锁升级包与原厂回滚包（严格只读官方原版更新器）
python build_viper0078_unlock.py --official "path\to\Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe" --out-dir out
```

## 配套驱动与免责声明 / Companion Driver & Disclaimer

- **配套轻量驱动**：刷写完成后请使用 [RazerConfig](https://github.com/qimosakuyu/RazerConfig)（刷新后自动识别初代毒蝰 PMW3389 `0x0078` 并开放对应底层选项）；操作前请完全退出雷云（Razer Synapse）。
- **非官方与风险自担**：本项目为独立社区开源研究工具，与 Razer Inc. 及 PixArt Imaging 无任何隶属、授权或背书关系。本工具依据 [LICENSE](LICENSE) 按「现状」（AS IS）提供，不附带任何明示或默示担保；刷写实验性固件存在变砖、失保与异常风险，一切后果由使用者自行承担。

<!-- LEGAL-NOTICE:START -->
## 安全红线与免责声明 / Safety Redline & Disclaimer
- **刷前四项自检**：① 核对精确型号与 USB PID（严禁跨型号混刷）；② 校验文件 SHA-256；③ 备好原厂回滚包；④ 知晓刷写可能导致保修失效或设备变砖，风险自担。
- **非官方与零原厂二进制 / Non-Affiliation & No Binaries**：独立社区研究项目，与 Razer Inc. 无隶属关系，不含亦不分发任何受版权保护的原厂固件镜像；按 MIT 协议原样（AS-IS）提供，反作弊与赛事合规由用户自负。
- **免费防骗 / Free & Anti-Scam**：完整源码与脚本均在 GitHub 免费获取，二手平台付费链接均非官方渠道，作者不提供付费售后，请警惕二次打包篡改。
- **权利人通道与完整条款 / Contact & Full Terms**：权利人如有异议请通过 [GitHub Issues](https://github.com/qimosakuyu/ViperWiredFirmwareTools/issues) 联系核实处理；完整条款见 [DISCLAIMER.md](https://github.com/qimosakuyu/qimosakuyu/blob/main/DISCLAIMER.md)。
<!-- LEGAL-NOTICE:END -->
