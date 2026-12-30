# ViperWired · 2026-12-30 离线批次 / Offline inventory

未做真机验证。以下仅核对本批本地文件，不代表所有历史版本或其他构建环境。非官方项目，不提供厂商固件下载。

| 文件 / File | Bytes | SHA-256 | 证据 / Evidence |
|---|---:|---|---|
| `ViperWired_0078_Rollback_v1.07.01.exe` | 10992606 | `ad7ea213142a68452f6981b8fc53d245da356c825c956a9ee6a7cbad6b1b5bfc` | reference-match |
| `ViperWired_0078_Unlock_v1.99.00.exe` | 10993303 | `91c782c70103101d7e0a256bcb4d0d25791890a2fafa5c419038d97d69120e25` | reference-match |

仅校验同名、同批次文件。PowerShell：`Get-FileHash -Algorithm SHA256 -LiteralPath 文件路径`。校验失败请停止使用。

**reference-match**：对应仓库既有 SHA-256，未在本轮重新构建。 / Matched the existing reference, not rebuilt in this round.

[本批清单](SHA256SUMS_OFFLINE.txt) · [机器可读记录](offline-bundle.json) · [仓库说明](README.md)
