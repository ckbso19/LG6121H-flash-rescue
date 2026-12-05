## v1.0 — LG6121H 救砖包（实测验证）

烽火 Air（LG6121H，MT6890V / eMMC）的救砖固件与资料。

### 附件

| 文件 | 大小 | 解压后 | 内容 |
|---|---|---|---|
| `LG6121H-rescue-full-v1.0.zip` | 214.2 MB | 421.5 MB | 32 个分区 + SP Flash Tool + MTK 驱动 |
| `LG6121H-rescue-min-v1.0.zip` | 107.6 MB | 96.5 MB | `boot_a` + `rootfs_sig_a` + `rootfs_a` + 工具 + 驱动 |
| `LG6121H-stock-partitions-v1.0.zip` | 171.9 MB | 591.0 MB | 全 49 个分区原始镜像 + `SHA256SUMS.txt` |

- full  sha256 `8a103ea85ea207cb0e1ec708a83252e90f2db4fffd58e335e8a564b873d37b41`
- min   sha256 `c768b9437bbe7bb73611555722c529d8c103630d150cdf4e2f73ec744caf19c4`
- stock sha256 `c6585b151aa98214b064d1ff522316d86ce56e1806fd43fdfc62ef6cd9e71a7c`

前两个是成品包（含 scatter + DA + SP Flash Tool 配置），第三个是原料：
49 个分区镜像原样打一份，不带任何工具。full 里的 32 个 `.img` 就是从中挑出来的，
字节完全相同。`stock` 包里额外含 `boot0.img` / `boot1.img`（各 4 MB，
preloader 在 `boot0` 的 `0xF50` 起），以及 `expdb` `nvram` `nvdata` `seccfg`
这类**带本机身份数据**的分区——只当留档，别整包往第二台机器上套。

### 验证状态

2026-12-05 在本机把 full 包的 32 项分两批全部实刷：

- 第一批 20 项：`md1dsp_a [1/20]` → `loader_ext_b [20/20]`
- 第二批 11 项：`mcf1_a [1/11]` → `rootfs_b [11/11]`（353.0 MB / 17 秒）
- 零 `Security deny`，末尾 `CMD:END <result>OK`

刷完重启回读：`rootfs_a` / `rootfs_b` / `boot_a` / `boot_b` / `lk_a` / `md1img_a`
哈希与原厂完全一致，设备正常启动进系统。

唯一变动的是 `mcf1_a` / `mcf2_a` —— 设备跑在 A 槽，固件启动时自己重写了当前槽
的这两个 MCF 分区（B 槽没动）。这是正常行为，不是写坏。

### 刷机要点

工具与驱动已随包附带，**解压就能刷**：

| 随包内容 | 版本 / 说明 |
|---|---|
| `SPFlashTool/` | SP Flash Tool V6 `v6.2124.00`（Build 2021/06/15），含 `Driver.exe` |
| `drivers/MTK_USB_VCOM_Driver/` | MTK USB VCOM 驱动，含 `Win/x64/dpinst.exe` |

1. 先装驱动：双击 `SPFlashTool/Driver.exe` 或 `drivers/MTK_USB_VCOM_Driver/Win/x64/dpinst.exe`
2. 打开 `SPFlashTool/SPFlashToolV6.exe`，`Download-XML` 选**包根**的 scatter
   （工具自动读同目录的 `download_agent/flash.xml`）
3. **先点「下载」**进入等待
4. 插 USB 线（设备不接电源）
5. 按住电源键，插 DC
6. 出现 `MediaTek PreLoader USB VCOM (COM3)` 后松手

判成功看 `host.log` 的 `[n/n]` 和 `<result>OK</result>`，不是看界面的绿勾。

### 不含

`misc`（DA 报 Security deny，救砖不需要）、`nvram` / `nvdata` / `nvcfg` /
`protect1` / `protect2` / `seccfg` / `proinfo`（本机身份数据）、`preloader`
（在 eMMC boot0）。

DA 只保留原厂一份：`DA_BR.bin` 402,332 B，来自 Quectel
`RG500LEUAMR04A02E32G_40.001` 官方包的 eMMC 构建。
