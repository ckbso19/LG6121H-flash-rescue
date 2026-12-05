# LG6121H 救砖资料

烽火 Air（FiberHome LG6121H）5G CPE 的救砖包与刷机记录。

这台机器原厂就跑 OpenWrt 21.02.7（MT6890V，aarch64，squashfs + eMMC），
因为一次自编译固件写错槽位变成砖机，最后靠 SP Flash Tool 恢复。
这里留档的是**恢复用的分区镜像、原始 scatter、验证过的 DA，以及全部踩坑记录**。

## 机器信息

| 项 | 值 |
|---|---|
| SoC | MediaTek MT6890V（`hw_code 0x0992` / `hw_sub_code 0x8a00` / `hw_ver 0xca00`） |
| 存储 | eMMC 3.375 GiB，51 个 GPT 分区 + `boot0`/`boot1` 硬件分区 |
| 原厂系统 | OpenWrt 21.02.7 (`r16847-f8282da11e`)，target `gem6xxx/evb6890v1_600lxx_cpe_emmc` |
| 内核 | 5.4.238 aarch64 |
| Wi-Fi | MT7916AN + MT7976（PCIe `14c3:7906`，`mt_wifi` 闭源驱动） |
| 5G 模组 | Quectel RG600L-EU，走 MTK 私有 CCCI/CLDMA（`/dev/ccci_*`） |
| 安全启动 | `sbc_en = 0`（LK 不强制验签，rootfs 可整包替换） |

## 三个包

都放在 **Releases** 里（仓库本身只存小文件）。

| 包 | 大小 | 解压后 | 内容 | 用在哪 |
|---|---|---|---|---|
| `LG6121H-rescue-full-v1.0.zip` | 214.2 MB | 421.5 MB | 32 个分区 + 刷机工具 + 驱动 | 通用救砖 |
| `LG6121H-rescue-min-v1.0.zip` | 107.6 MB | 96.5 MB | `boot_a` + `rootfs_sig_a` + `rootfs_a` + 工具 + 驱动 | 只坏了根文件系统 |
| `LG6121H-stock-partitions-v1.0.zip` | 171.9 MB | 591.0 MB | **全 49 个分区原始镜像**，无工具 | 留档 / 自己组包 |

前两个是**下完就能刷**的成品——解压后直接用，不用另外找工具、也不用另外装驱动：

```
LG6121H-rescue-full/
├─ MT6890_LG6121H_scatter_full.xml   刷机时选这个
├─ *.img                             32 个分区镜像
├─ download_agent/                   flash.xml + flash.xsd + DA_BR.bin
├─ SPFlashTool/                      SP Flash Tool V6（v6.2124.00）+ Driver.exe
└─ drivers/MTK_USB_VCOM_Driver/      MTK USB VCOM 驱动（含 x64/x86 dpinst）
```

第三个是**原料**——没有工具、没有 scatter、没有 DA，只有 49 个 `.img` 和一份
`SHA256SUMS.txt`。想自己决定刷哪几个分区、或想留一份完整固件，用这个。

**full 包的 32 项**取自官方 Zyxel NR5103-nonE 出厂 scatter（同平台 MT6890 / RG500L /
eMMC / MSDC_0）里标为可下载的完整集合，去掉 preloader —— 这是唯一有厂商背书的组合。
2026-12-05 在本机分两批全部实刷通过，刷完重启回读哈希与原厂一致。

**min 包**只有 3 项。`rootfs_a` 是 64 MB 原厂 squashfs，哈希 `ce32c7d1…`，
它就是当年那次砖机（自编译镜像漏了 15 个顶层目录导致 init 被杀）的正确对应物。

### 原始镜像包（第三个）

`LG6121H-stock-partitions-v1.0.zip` 解压后 591 MB / 51 个文件：

```
47 个 GPT 分区镜像   misc seccfg expdb nvram nvdata nvcfg proinfo boot_para
                     para protect1 protect2 mcf1_a/b mcf2_a/b md1img_a/b
                     md1dsp_a/b spmfw_a/b pi_img_a/b dpm_a/b medmcu_a/b
                     sspm_a/b mcupm_a/b lk_a/b tee_a/b boot_a/b
                     rootfs_sig_a/b rootfs_a/b loader_ext_a/b raw1 raw2
                     qraw fh_plugs fh_data fh_conf user_data flashinfo
 2 个 eMMC 硬件分区   boot0.img / boot1.img（各 4 MB，preloader 就在 boot0 的 0xF50 起）
 SHA256SUMS.txt       51 条，与文件名逐条对应
```

**它跟前两个包的关系**：full 包里那 32 个 `.img` 就是从这 49 个里挑出来的，
字节完全相同。所以如果你只想要「能刷」，下 full；想要「完整留档」，下这个。

**用之前要知道两件事**：

1. `expdb.img`、`boot0.img` 里有这台机器自己的东西——`expdb` 是 LK 启动日志区，
   里面写着 `ME_ID`、eMMC CID、`[SD0] Size` 等；`boot0` 里的 preloader 是这台
   的构建。**换到第二台机器上不要整包套用**，尤其 `nvram` `nvdata` `nvcfg`
   `protect1` `protect2` `seccfg` `proinfo` 这几个是身份与校准数据。
2. `boot0.img` / `boot1.img` 是 eMMC 的硬件分区，**SP Flash Tool 里对应
   `EMMC_BOOT1` / `EMMC_BOOT2` region，不是普通分区**。写它需要 scatter 里
   `SYS0 preloader` / `SYS1 preloader_backup` 那两条，而且写坏了就没有 BROM 了。
   除非确定自己在干什么，否则只读不写。

### 包里故意没有的东西

| 分区 | 原因 |
|---|---|
| `misc` | DA 返回 `Security deny for [misc]`，写不进去；救砖也不需要（LK 自己管 A/B） |
| `nvram` `nvdata` `nvcfg` `protect1` `protect2` `seccfg` `proinfo` | 本机身份与校准数据，覆盖会丢 IMEI 一类信息 |
| `expdb` `flashinfo` `para` `raw1` `raw2` `qraw` | 日志与厂商保留区 |
| `preloader` | 在 eMMC `boot0`，写坏就没有 BROM 了 |

## 怎么刷

工具和驱动都在包里，解压即可用。

0. **先装驱动**（只需一次）：双击 `SPFlashTool/Driver.exe`，
   或 `drivers/MTK_USB_VCOM_Driver/Win/x64/dpinst.exe`。
   装好后设备管理器里会多出「端口(COM 和 LPT)」一栏。
1. 打开 `SPFlashTool/SPFlashToolV6.exe`，`Download-XML` 选**包根**的
   `MT6890_LG6121H_scatter_full.xml`（工具会自动去读同目录的
   `download_agent/flash.xml`）
2. **先点「下载」**，让它进入等待扫描状态
3. 插上 USB 数据线（设备此时还不接电源）
4. 按住电源键不放，同时插上 DC 电源
5. 等电脑出现 `MediaTek PreLoader USB VCOM (COM3)`，松手

顺序别搞反：**软件必须先进入下载等待，再上电**。反过来永远抓不到那个窗口。

### 判断成功

看 `host.log`，不是看界面：

```
<info>rootfs_a [8/11]</info>
...
<result>OK</result>
```

`[i/n]` 的 `n` 才是本次真实任务项数，必须走满 `[n/n]`。

- 绿色 **`Download Ok`** 只代表「本次任务里的文件都成功了」，不代表整个 scatter 都写了。
- 状态栏那个容量数字是**最后一个文件**的大小，不是总量。
- `ERR!UNSUPPORTED` 是常态噪声（SPFT 会试几个 DA 不认的可选命令），不用管。

### 三条不要碰

1. 不要点「格式化全部 + 下载」——scatter 里 GPT 布局一旦变会要求先 format
2. 不要写 `preloader`
3. 不要把本包镜像刷到第二台机器上

## DA

`download_agent/DA_BR.bin`，402,332 B
sha256 `2401c0c910b4696576760232e84bd3e9152d5a66941c5a61ea6598a4cd813428`

出处 Quectel `RG500LEUAMR04A02E32G_40.001` 官方固件包，是 **eMMC 构建**。
详见 [`download_agent/README.md`](download_agent/README.md)。

扫过工作区 11 个 DA 容器、上百个条目，能同时满足
「`hw 0x0992` + `sub 0x8a00` + `hver 0xca00` + stage1 不越 SRAM 窗口 +
`MTK_EMMC_SUPPORT` 且不含 `MTK_COMBO_NAND_SUPPORT`」的只有这一份。

网上能搜到的 MT6890 DA 绝大多数是 NAND 构建，放上来会直接报
`Load is NAND project, But device is not SNAND nor PNAND.`，
再往后就是 `All storage init fail`。

## 仓库结构

```
README.md
LICENSE
docs/
  recovery-notes.md      完整复盘：从变砖到恢复，含时间线与 15 条教训
  da-verification.md     DA 四道门（结构/存储/空间/真机）的判据与实测数据
  partition-table.md     51 个分区 + boot0/boot1 的地址与尺寸
  stock-dump.md          原始镜像包 49 个文件的清单与 sha256
scatter/
  MT6890_LG6121H_scatter_full.xml   55 条目，32 项可下载
  MT6890_LG6121H_scatter_min.xml    55 条目，3 项可下载
download_agent/
  DA_BR.bin                         原厂 eMMC DA
  flash_full.xml / flash_min.xml    分别指向上面两个 scatter
  flash.xsd
tools/
  build_release.py    从分区镜像 + scatter 模板打出 full/min 两个 zip（含工具与驱动）
```

一键上传脚本**不在仓库里**——它只对本机有意义（要带 90 MB 的便携 git/gh），
留在本地单独放。上面的包可以手动拖到 Releases 页面上传。

`scatter/` 里的 XML 与 release 包里的一致，改包时替换 `<is_download>` 即可。

## 关于镜像来源

所有 `.img` 都是 2026-11-22 在设备**正常运行态**下，root shell 里逐分区
`dd if=/dev/block/<name> of=... bs=1M` 读出来的，不是从任何升级包里提取的。
每个分区的 sha256 都与设备侧 MANIFEST 双向核对过。

四对 A/B 分区（`rootfs` / `boot` / `lk` / `rootfs_sig`）当时**逐字节相同**，
说明这台的 A/B 是镜像关系而不是两个版本 —— 也因此「改 B 槽再切过去」这套
常规玩法在这里不成立，A 槽成功启动会把 B 覆盖回去。

## 许可

代码与文档 MIT，见 [LICENSE](LICENSE)。
分区镜像与 DA 是厂商固件，仅作为个人设备恢复的资料留档，不提供任何担保。
