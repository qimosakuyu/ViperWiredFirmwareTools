# Viper Wired (0078) Firmware Tools

> **高风险实验性固件工具 · 独立非官方项目 / Unofficial Research Project**
> 本仓库遵守零厂商专有分发原则，**不分发**任何官方更新器 `.exe` 或专有固件二进制，仅提供原创开源源码、离线构建脚本与 Unicorn ARM 仿真测试。刷写非官方固件存在变砖与失保风险；当前实机刷写与降级恢复**未验证**，一切风险由使用者自行承担。

**仅适用于初代毒蝰有线版（Razer Viper，USB `0x0078`，官方固件 `v1.07.01_r1`，NXP LPC Cortex-M0+ + PMW3389 5G 16K）。**

## 核心解放功能

利用固件尾部空白 Flash 区（`0x2000D180`，原固件 `0x20000000..0x2000D16C` 之后）尾插 ARM Cortex-M0+ `0B:86` 实时 PMW3389 SPI 读写钩子与 16 槽 RAM 记录表（ARM GCC 14.2.1 `-Wall -Wextra -Werror` 零警告）：

- **解锁老代 PMW3389 隐藏底层寄存器（单页 `bank = 0`）**：
  - `0x11`（`Config2` bit5 `Rest_En`）：**禁用传感器休眠**，架枪零唤醒延迟
  - `0x41`（`Angle_Tune`）：**硬件角度旋转微调（±30°）**（原厂初代毒蝰雷云从未开放）
  - `0x42`（`Angle_Snap`）：**硬件直线修正**实时开关
  - `0x63`（`Lift_Config`）：**静默高度（LOD）**底层档位
  - `0x1A`（`Run_Downshift`）：静态降频进入阈值
- **真实内部版本号同步升级**：内部 `00:81` / `00:87`（`0x2000BB1C`）从 `v1.07.01` 同步升至 **`v1.99.00`**，刷完重启后升级器直接识别完成不混淆；回滚包（`9.99.99` 门槛）可刷回原厂 `v1.07.01`。

## 离线验收与构建

```powershell
# 1. 运行 Unicorn ARM Cortex-M0+ 闭环测试（7/7 PASS）
python test_viper0078_unlock.py

# 2. 离线合成解锁升级包与原厂回滚包（严格只读官方原版 EXE）
python build_viper0078_unlock.py --official "path\to\Viper_Mouse_FirmwareUpdater_v1.07.01_r1.exe" --out-dir out
```
