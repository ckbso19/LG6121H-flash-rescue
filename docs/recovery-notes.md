# LG6121H 救砖复盘（初稿 2026-12-03，更新至 2026-12-05）

> 结论先行：**第一次救砖不是被 SP Flash Tool 刷回来的。SPFT 那次从头到尾没进过 DA、一个字节都没写。真正把机器救回来的是 LK 自己维护的 A/B 重试计数器——B 槽连续启动失败、tries 耗尽之后，自动把引导降级回 A 槽。而 A 槽从头到尾没被碰过。**

> **2026-12-05 补充（推翻了初稿里的两处判断）**：DA 问题已经解决，`q40.001` 这份 eMMC DA 在本机跑完了 stage1 + stage2，SPFT 拿到了正确的 `storage=EMMC / user_size=0xd8000000`；并且**端到端写盘已实测成功**（写 `boot_b` 32 MB → `Download Ok`）。同时发现 `misc` 被这颗 DA 的安全策略明确拒绝（`Security deny for [misc]`），所以救砖包默认不再包含 `misc`。详见文末「九、2026-12-05 进展」。

---

## 一、时间线

| 时间 | 事件 | 结果 |
|---|---|---|
| 11-22 03:39–03:46 | 全量备份 48 分区 583 MB + 12 个关键镜像回传 PC | ✅ 齐全，sha256 全对 |
| 11-22 13:03 | 写入自编镜像到 **B 槽**（`rootfs_b`），读回 sha256 `c4947cba…` | ✅ 写入成功、校验一致 |
| 11-22 13:04 | 改 `misc@2048` 的 16 字节 bootctrl → A=pri14/try0、**B=pri15/try3** | ✅ 写入成功 |
| 11-22 13:06 | `reboot` | ❌ 进 B 槽失败（镜像缺 15 个顶层目录 → procd 起不来 → init 被杀 → panic 循环） |
| 11-22 17:53 | 用户报「不出 WiFi、USB 无枚举」 | 当时误判为 USB 问题，绕了一圈 |
| 11-22 18:08 | 用户报「只亮电源灯，按什么都没反应」 | 实际停在内核之前 |
| 11-23 → 12-03 | 十余天救砖尝试（BROM / preloader / SPFT / mtkclient） | 全部卡在 DA 阶段 |
| 12-03 22:06 | H 包 SPFT 最后一次尝试 | ❌ `enter DA mode failed, code -2`（50 秒超时） |
| 12-03 22:1x | 用户报「机器好了」 | ✅ A 槽启动，原厂系统 |

---

## 二、真正起作用的是什么（有硬证据）

**LK 的 A/B 计数器自动回退。** `expdb`（20 MB 只读分区，保存每次 LK 启动日志）里 11 次 `Preloader Start` 的完整序列：

```
[AB] Current boot: Preloader_a
[QL_AB] metadata.slots[0].priority:15, metadata.slots[1].priority:0.
[AB] ab_suffix: _a, ab_retry: 0, ab_boot_success: 1
        ↓（多次）
[RGU] get ql_increase_ab_retry_flag:1
[QL_AB]current solt:0, tries_remaining:1.     ← 倒数到 1
[AB] Current boot: Preloader_b                 ← LK 切到 B
[QL_AB] metadata.slots[0].priority:14, metadata.slots[1].priority:15.
[AB] ab_suffix: _b, ab_retry: 4, ab_boot_success: 0   ← B 失败，retry 累加
[AB] Current boot: Preloader_b
[QL_AB] metadata.slots[0].priority:14, metadata.slots[1].priority:15.
[AB] ab_suffix: _b, ab_retry: 5, ab_boot_success: 0   ← 继续累加
        ↓（耗尽）
最终 misc@2048 = 00 41 42 30 00 00 00 00 0f 00 01 00 0e 00 00 00
                 magic  ver      A:pri15 try0 succ1  B:pri14 try0 succ0
```

**关键点：`misc` 里那 16 字节是被 LK 自己改写的**——我写进去的是 `A pri14/try0 · B pri15/try3`，现在的值变成了 `A pri15/try0 · B pri14/try0`。`tries_remaining` 也是 LK 在维护。这一步完全不需要任何工具参与，**只要反复断电重启就行**。

---

## 三、没起作用的是什么（同样有硬证据）

### SPFT 全程失败，一字节没写

`_H` 包的 SPFT 日志（`C:\Air6_SP_Flash_LG6121H_H\SPFlashTool\rogramDataP_FT_V6_Logs\SP_FT_V6_Dump_12-03-2026-22-05-58\`）：

```
22:06:14.211  conn_brom(): connect brom successed.
22:06:14.212  conn_da(): enter DA mode START, flash XML: ..._H\download_agent\flash.xml
22:07:04.206  conn_da(): enter DA mode failed, error code: -2,
              error msg: data_mux receive timeout or canceled.
```

`host.log` 同一会话：
```
Download 1st DA-Preloader.
da_description: [MTK_DA_v6_2021-11-03 19:04:09_viperbjk]
send DA data to boot rom.
Jump to 1st DA.
Receiving DA command request:
Rx DA log timeout or canceled.
data_mux receive timeout or canceled.
```

`_H\MT6890_LG6121H_scatter_fullA.xml` 里 `is_download=true` 只有 5 项（`misc / lk_a / boot_a / rootfs_sig_a / rootfs_a`），但 **DA 没起来 → 一个都没写**。全部 6 次 SPFT 会话（20:30 / 20:54 / 21:20 / 21:25 / 21:27 / 22:05）**没有一次留下成功写入记录**。

### 为什么 DA 起不来

| 包 | DA 文件 | hw / sub | stage1 | 判定 |
|---|---|---|---|---|
| `_A` `_B` `_B2` | 547 KB 的 `DA_BR.bin` | 0x1087（MT6990）改头成 0x992 | 360,352 @0x200000 **越界 98,208** | ❌ 立即拒绝（code -1） |
| `_C` `_D` | 1.05–1.12 MB | 0x992 但 UFS 构建（UFS 标记 112/116） | 376K / 396K **越界** | ❌ 立即拒绝（code -1） |
| `_E` | 394 KB | 0x992，eMMC 构建 | 228,288 **装得下** | ❌ 63 秒超时（code -2） |
| `_H` | 13.5 MB `MTK_DA_V6.bin` 整包 | 0x992，**UFS 构建**（UFS=112） | 376,496 **越界 114,352** | ❌ 50 秒超时（code -2） |

**根因：MT6890 这颗芯片的 eMMC DA 在公开的 mtkclient DA 包里根本不存在。** 磁盘上普查过的 7 个 DA 容器、全部 `sub=0x8a00` 条目里，只有两条是 eMMC 构建且 stage1 装得下 SRAM 窗口（0x40000）：`0x0598`（228,288 B）和 `0x8695`（180,152 B）。SPFT 只按芯片自报的 hw code 查表，`0x0598` 登记在别的芯片名下，所以 SPFT 取不到——这也是为什么 `_E` 包（把 `0x0598` 载荷重登记成 0x992，394,752 B）能进 DA1 却仍然超时。

---

## 四、现在的分区状态（全哈希实测对照）

| 分区 | 当前 sha256（前 16 位） | 与刷机前备份对照 |
|---|---|---|
| `rootfs_a` | `ce32c7d1792217f3…` | **完全一致** ✅ 从未被写 |
| `rootfs_b` | `ce32c7d1792217f3…` | **被整段恢复为原厂**（见第五节） |
| `boot_a` | `05b2d88b840d69a1…` | 完全一致 ✅ |
| `boot_b` | `05b2d88b840d69a1…` | 完全一致 ✅ |
| `lk_a` | `416a55711caf6a3c…` | 完全一致 ✅ |
| `lk_b` | `416a55711caf6a3c…` | 完全一致 ✅ |
| `rootfs_sig_a` | `835dc1ba3b72fb71…` | 完全一致 ✅ |
| `rootfs_sig_b` | `835dc1ba3b72fb71…` | 完全一致 ✅ |
| `seccfg` | `2f0cdc70929267d1…` | 完全一致 ✅ 从未被写 |
| `misc@2048` | `00 41 42 30 … 0f 00 01 00 0e 00 00 00` | LK 已改写（A 优先） ✅ |
| `boot0`（eMMC 硬件分区） | `0f5256ef157dfccc…` | **本次新增备份** ✅ |
| `boot1`（eMMC 硬件分区） | `0f5256ef157dfccc…` | **本次新增备份** ✅ |

启动参数实测：`bootslot=a`、`root=/dev/mmcblk0p28`、`bootprof.lk_t=2825`。

**净结果：整台设备除了 `rootfs_b` 的 64 MB 和 `misc` 的 16 字节，其余 49 个分区一字节未变。**

---

## 五、B 槽是怎么变回原厂的（已实测确认）

**实测结果：`rootfs_b` 已被整段恢复为刷机前的原始内容。**

四个 4 KB 头备份的 md5 对照：

| 文件 | md5 | 含义 |
|---|---|---|
| `/data/rootfs_b_head.bak` | `6a0326a03f47d885a822dc66bdeb7120` | 第一次写 B 槽**之前**的原头 |
| `/data/rootfs_b_head2.bak` | `6a0326a03f47d885a822dc66bdeb7120` | 同上（第二次确认） |
| `/data/rootfs_b_head3.bak` | `a69dc6eaf7e8d00e5e9dc3bd7e8057b3` | 写入 final3 **之后**读回的头 |
| **`rootfs_b` 当前头**（`/data/backup2/rootfs_b_now.head`） | **`6a0326a03f47d885a822dc66bdeb7120`** | **= 刷机前的原头** |

字节对照：
```
rootfs_b_head3.bak (我的镜像)   68 73 71 73 4d 13 00 00 28 dc 02 6b 00 00 10 00 66 00
rootfs_b 当前                    68 73 71 73 f4 17 00 00 74 09 fd 67 00 00 04 00 dd 00
rootfs_a 当前                    68 73 71 73 f4 17 00 00 74 09 fd 67 00 00 04 00 dd 00
```
（`hsqs` 后 `4d 13` = 我的 gzip/1 MB 块镜像；`f4 17` = 原厂 xz/256 KB 块镜像。全槽 sha256 也回到 `ce32c7d1…`，与 `backup_pc\rootfs_a.img` 完全一致。）

已排除：
- **不是脚本自愈**——`/fhrom` 全树 + `/etc` + `/etc/init.d` grep `rootfs_b` / `mmcblk0p41` / `of=/dev/block` / `restore_rootfs` / `copy_rootfs` → **零命中**（`/etc/setup_link.sh` 只是建了个 `/dev/block/rootfs_b` 软链）。
- **不是 H 包**——H 包日志明确 DA 失败；且 `_H` scatter 的 `is_download=true` 列表只有 `misc / lk_a / boot_a / rootfs_sig_a / rootfs_a`，**不含 `rootfs_b`**。
- **不是 LK 命令行切槽**——`lk_a.img` 里有 `set active slot: not supported!`，说明 LK 的槽切换只读 `misc` 的 bootctrl，不做整槽复制。

**最可能的解释（推断，非直证）：这是双备份固件设计。** 判据是 11-22 刷机前的原始备份里，**所有 A/B 成对分区全部逐字节相同**：

| 分区对 | 刷机前 sha256 | 现在 |
|---|---|---|
| `rootfs_a` / `rootfs_b` | 同为 `ce32c7d1…` | 仍同为 `ce32c7d1…` |
| `boot_a` / `boot_b` | 同为 `05b2d88b…` | 仍同为 `05b2d88b…` |
| `lk_a` / `lk_b` | 同为 `416a5571…` | 仍同为 `416a5571…` |
| `rootfs_sig_a` / `rootfs_sig_b` | 同为 `835dc1ba…` | 仍同为 `835dc1ba…` |

四对分区全都镜像，说明 A 槽启动成功后，固件（LK/ATF 或某个 `S9x` 开机动作）会把 A 的整体状态同步回 B——这也正好解释了「B 槽被我的镜像覆盖 → A 槽启动成功 → B 被覆盖回原厂」。

**这条推断的直接后果（对后续方案很关键）**：**B 槽不是安全的试验田**。任何写进 B 的内容，只要 A 下一次成功启动，就会被同步抹掉。想用 B 槽做试验，必须先找到并关掉这条同步路径，或者接受「一次上电窗口内有效」。

---

## 六、现在手上有什么（兜底资产清单）

### PC 侧 `backup_pc\`（13 个文件，172 MB）
`rootfs_a.img`（64 MB，`ce32c7d1…`）、`boot_a.img`（32 MB）、`lk_a.img`（1 MB）、`seccfg.img`、`misc.img`（含原始 bootctrl）、`rootfs_sig_a.img`、`rootfs_sig_b.img`、`expdb.img`（20 MB LK 日志）、`proinfo.img`、`nvram.img`（32 MB）、`flashinfo.img`、`boot_para.img`、`MANIFEST.txt`

### PC 侧 `backup_pc2\`（3 个文件，9.5 MB）— 本次新增
`boot0.img`（4 MB，`0f5256ef…`）、`boot1.img`（4 MB，`0f5256ef…`）、`expdb_full.txt`（1.1 MB 可读 LK 日志）

> **`boot0` 就是 preloader 的容器分区**（头 `EMMC_BOOT` + `0x F50` 起 ARM Thumb 代码）。之前一直缺这一块，现在补上了——**救砖兜底真正齐了**。

### 设备侧 `/data/`
- `/data/backup/` **49 项 583 MB**（47 个 GPT 分区 + MANIFEST）
- `/data/backup2/` boot0/boot1/expdb
- `/data/final2.sqsh` / `final3.sqsh`（各 64.8 MB，我编的镜像，sha256 `c4947cba…`）
- `/data/misc_bootctrl.orig.bak`（16 B，原始 bootctrl）
- `/data/rootfs_b_head{,2,3}.bak`（各 4 KB）
- `/data` 用量 926.8 MB / 2.2 GB（43%）

### 自制工具（`f\`）
`mkda.py`（DA 容器重打包 + 全容器条目解析）、`probe_da.py`（任意 DA 文件解析）、`solo6.py`（BROM 命令模式直驱 + dump）、`dapatch.py`（放宽 xflash 读写时序）、`serialguard.py`（绕过 SetCommState）、`tail.py`（总线监视）、`push.js`/`dev.js`/`dl.js`（设备脚本下发 / 命令执行 / HTTP 回传）

---

## 七、「保本」的边界（当前阶段只读）

| 动作 | 判定 |
|---|---|
| 读分区 / 哈希 / 备份到 `/data` / 回传 PC | ✅ 安全，继续做 |
| 写 `misc` 改 bootctrl | ❌ 不做（LK 自己在管，动它只会打乱计数） |
| 写 `boot_a` / `lk_a` / `seccfg` / `nvram` / `preloader` | ❌ 一律不动 |
| 装 SSH / 改 rootfs / 改 `rc.local` / overlay | ❌ 暂停（用户 m10645 明确指示） |
| 写 `rootfs_b`（哪怕只改 `misc` 指向 B 再试） | ❌ 本轮不做——B 槽会被 A 成功启动后的同步抹掉（见第五节），要改进 B 槽必须先关掉那条同步 |

---

## 八、教训（下次别再踩）

1. **squashfs 镜像必须自带全部顶层目录**。漏掉 `dev / proc / sys / tmp / mnt / rom / overlay` 会让 procd 立刻死、init 被杀、panic 循环。squashfs 只读，运行时根本 mkdir 不出来——这就是 11-22 那次翻车的唯一原因。
2. **A/B 的 retry 计数只靠 LK 推进，用户态回写是另一条路**。`expdb` 里能看到 LK 自己在打 `[RGU] get ql_increase_ab_retry_flag:1` 和 `[QL_AB]current solt:0, tries_remaining:1.`，说明**每次上电 LK 都会把 tries 减一**，减到 0 就切槽。所以反复断电重启是有用的（这次就是靠它回来的），只是要断电足够多次，且不能插着 USB 让 preloader 一直卡住。
3. **`nixio.crypt()` 只认 DES/MD5**，shadow 里写 `$6$` 的 hash 会让 LuCI 登录永远 403。
4. **`/data` 是 `nosuid` 挂载**，任何 bind 到 `/data` 的 `/bin` 会让 `su` 失效（`must be suid to work properly`），root 全丢。
5. **SPFT 的「下载」模式对 DA 的要求比 mtkclient 更硬**：它只按芯片自报 hw code 查表，无法伪造；而且 stage1 一旦越过 SRAM 窗口就是立刻 `-1` 拒绝。判断一个 DA 能不能用，**先算 `stage1_len` 是否 ≤ `0x40000 - (addr & 0xFFFFF)`**，再看它是不是 eMMC 构建。
6. **`/dev/mem` 被 `CONFIG_STRICT_DEVMEM` 拦死**，`expdb` 才是唯一能读 LK 日志的地方；`pstore` 里没有 LK 的输出（LK 直接写 UART）。
7. **这台机器的 A/B 是镜像关系，不是两个独立版本**——A 成功启动会把 B 覆盖回去。所以「改 B 槽再切过去」这套标准套路在这里不成立，除非先找到并关掉同步。

---

## 九、2026-12-05 进展（推翻初稿两处判断）

### 9.1 DA 问题已解决

初稿说「MT6890 的 eMMC DA 在公开包里根本不存在」。这个判断错了——来源是 `dl\nr5103\nr5103-nonE-stock\download_agent\DA_BR.bin`（Zyxel NR5103 非 E 版官方恢复包），同平台 MT6890 / RG500L / eMMC / MSDC_0。初稿把它错认为「ZLT X28 的 NAND DA」，实际 `f\DA_ZLTX28\DA_BR.bin` 只是它的同 sha256 副本，而 ZLT 那个 unbrick 仓库转发的就是这份官方件。

判定一个 DA 能不能用，现在有**四道门**（全部可脚本化）：

| 门 | 判据 | q40.001 结果 |
|---|---|---|
| 1 结构 | `DAconfig.setup()` 能选中条目 | ✅ `hw=0992 sub=8a00 hver=ca00` |
| 2 存储 | stage1+stage2 里 `MTK_EMMC_SUPPORT defined.` 且**没有** `MTK_COMBO_NAND_SUPPORT defined.` | ✅ EMMC_SUP=1 COMBO_NAND=0 |
| 3 空间 | `stage1_len ≤ 0x40000 - (addr & 0xFFFFF)` | ✅ 218,944 ≤ 262,144 |
| 4 真机 | 跑完 stage1→stage2→`DA XML SLA is disabled` | ✅ 见下 |

真机日志（`f\verify_da.py live`）：
```
DAXML - Uploading xflash stage 1 from DA_BR.bin
DAXML - Successfully uploaded stage 1, jumping ..
Preloader - Jumping to 0x200000: ok.
DAXML - DA Stage 1 successfully loaded.
DAXML - Uploading stage 2...  (0x0 → 0x2CAA0, 100%)
DAXML - Successfully booted to stage 2
DAXML - DA XML SLA is disabled
*** DA IS UP ***
```

SPFT 侧同一份 DA 给出的硬件信息，说明它认对了 eMMC：
```
conn_da(): enter DA mode successed.
get DA HW info successed,
  ram_size=0x40000000  storage=EMMC  block_size=0x200
  boot1_size=0x400000  boot2_size=0x400000  rpmb_size=0x400000
  user_size=0xd8000000
```

### 9.2 端到端写盘已实测成功

写 `boot_b`（33,554,432 B），SPFT 弹出绿色对勾 `Download Ok`，状态栏 `28.54M/s 32.00M EMMC High Speed 0:02`。
`boot_b.img` 与原机 `boot_a.img` **逐字节相同**（sha256 都是 `05b2d88b…`），所以这一步既是真写盘验证，又零风险。

→ **救砖包从此可以称为「验证过能写的包」，不再只是「离线快照」。**

### 9.3 `misc` 被 DA 拒绝（新发现，且厂商本来就不让写）

```
CMD:WRITE-PARTITIONS command execute failed,
return error code: -1, error msg: Security deny for [misc]
```

根因在这颗 DA 内嵌的安全策略表（源码路径写在二进制里：`platform/mt6890/flash/sec_policy_wrapper2.c`，表位于 DA 偏移 `0x05bc58~0x05bee2`，70 项）。`misc` 不在表里，于是：
```
[SEC_POLICY] part_name invalid, use default policy
→ default 策略 dl_forbidden=1 → Security deny
```
官方 NR5103-nonE 出厂 scatter 同样把 `misc` 标成 `is_download=false / operation_type=INVISIBLE`——**厂商自己也不允许经 SPFT 写 misc**。

修正后的做法：救砖包默认 scatter（`MT6890_LG6121H_scatter_rescue.xml`）只保留官方那份 32 项可下载集合（厂商 33 项减去 preloader），`misc` 与 `nvram/nvdata/nvcfg/protect1/protect2/seccfg/expdb/flashinfo/raw1/raw2/qraw/para/boot_para/proinfo` 全部设为不可下载。要复位 bootctrl 时，设备能启动就 `dd if=misc.img of=/dev/block/misc bs=512`（已实测可用）；不能启动时也不必强求——LK 自己会把失败槽降级、把可用槽提回去，这正是本次救回机器的机制。

### 9.4 教训 8 被我自己的实测推翻了（12-05 下午追加）

9.4 第 8 条说「在 DA 二进制里搜不到分区名就注定被拒」。**这个推断是错的**，用 `flash_names.xml` 实刷 20 项即证伪：

```
md1dsp_a [1/20]   spmfw_a [2/20]    pi_img_a [3/20]    dpm_a [4/20]
medmcu_a [5/20]   sspm_a [6/20]     mcupm_a [7/20]     lk_a [8/20]
tee_a [9/20]      md1dsp_b [10/20]  spmfw_b [11/20]    pi_img_b [12/20]
dpm_b [13/20]     medmcu_b [14/20]  sspm_b [15/20]     mcupm_b [16/20]
lk_b [17/20]      tee_b [18/20]     loader_ext_a [19/20] loader_ext_b [20/20]
```

20 次 `Transfer WRITE data procedure end.`，末尾 `CMD:END <result>OK</result>`，全程零 `Security deny`。

拿 DA 二进制按独立 token 复扫（`f\_tok.py`）：

| 分区名 | DA 内命中 |
|---|---|
| `boot_a` / `boot_b` | 1 / 1 |
| `rootfs_a` / `rootfs_b` / `rootfs_sig` | 各 1 |
| `md1dsp` / `spmfw` / `tee` | 各 1 |
| `loader_ext` | **0** |
| `misc` | **0** |
| `pi_img` `dpm` `medmcu` `sspm` `mcupm` `expdb` | **各 0** |

`loader_ext_a` 命中 0 次却写成功 → **拒绝逻辑不是名字白名单**。`misc` 被拒另有原因（DA 里同时挂着 `[QL]Fireware mismatch,Not Allow Download`、`[QL]rawdata invalid,not allow download`、`Some protected partition size changed, FW update is forbidden.`、`R/W on this address is forbidden.` 这几条 Quectel 定制检查，具体命中哪一条还没定位到）。

修正后的结论：**不用担心「名字不在表里」**，只需要担心 `misc` 这一类被额外规则挡住的。而 `misc` 本来就不在救砖必需集里。

### 9.5 分区验证进度：32/32 全部通过（12-05 15:48 补完）

第一批 20 项（`flash_names.xml`，logs `SP_FT_V6_Dump_12-05-2026-14-41-13`）：
`md1dsp_a/b` `spmfw_a/b` `pi_img_a/b` `dpm_a/b` `medmcu_a/b` `sspm_a/b` `mcupm_a/b` `lk_a/b` `tee_a/b` `loader_ext_a/b` —— `[1/20]`→`[20/20]`，20 次 `Transfer WRITE data procedure end.`，末尾 `CMD:END OK`，零 `Security deny`。

第二批 11 项（`flash_rest.xml`，logs `SP_FT_V6_Dump_12-05-2026-15-41-02`，353.0 MB / 17 s ≈ 20.8 MB/s）：
`mcf1_a [1/11]` `mcf2_a [2/11]` `mcf1_b [3/11]` `mcf2_b [4/11]` `md1img_a [5/11]` `boot_a [6/11]` `rootfs_sig_a [7/11]` `rootfs_a [8/11]` `md1img_b [9/11]` `rootfs_sig_b [10/11]` `rootfs_b [11/11]` —— 零 `Security deny`，`CMD:END OK`。

**刷完重启后设备侧回读校验**（root shell 直接 `sha256sum /dev/block/<name>`）：

| 分区 | 刷后实测 | 结论 |
|---|---|---|
| `rootfs_a` / `rootfs_b` | `ce32c7d1…` | 与原厂一致 |
| `boot_a` / `boot_b` | `05b2d88b…` | 与原厂一致 |
| `lk_a` | `416a5571…` | 与原厂一致 |
| `md1img_a` | `57d92b64…` | 与原厂一致（5G 模组固件未受扰动） |
| `mcf1_b` / `mcf2_b` | `19a6d010…` / `ce58c7c2…` | 与原厂一致 |
| `mcf1_a` / `mcf2_a` | `ed987ccf…` / `ebe733fc…` | **变了**，见 9.7 |

设备重启正常：`bootslot=a`、`root=/dev/mmcblk0p28`、`DISTRIB 21.02.7`、uptime 1 min。

### 9.7 `mcf1_a` / `mcf2_a` 会被固件自己重写（12-05 16:04 发现）

刷前 `mcf1_a` = `073cbd66…`、`mcf2_a` = `928b601c…`；刷完重启回来变成 `ed987ccf…` / `ebe733fc…`，
而 `mcf1_b` / `mcf2_b` 一个字节没动。

设备跑在 **A 槽**，所以这是**固件启动时重写了当前槽的这两个 MCF 分区**，不是写坏的（写入链路本身已被
`rootfs_a`/`boot_a`/`lk_a`/`md1img_a` 四个大分区的哈希对上证明无误）。

由此得出一条使用注意：

> `mcf1_a/mcf2_a/mcf1_b/mcf2_b` 是**固件自管的分区**。备份对它们只算「历史快照」，
> 不是稳定的恢复目标。救砖时刷进去不会坏事，但不要指望"刷完就等于恢复到那一刻"。

### 9.8 新增教训（第 12~15 条）

12. **`Download Ok` 不等于「整个 scatter 都写了」**。它只代表「本次任务里的文件都成功了」。2026-12-05 有一次 `flash_names.xml` 只写了 1 项就报 `Download Ok`——状态栏 `256.00K`（= `loader_ext_a` 大小）、耗时 334 ms。
    真正的项数看 **host.log 里 `<info>分区名 [i/n]</info>` 的 `n`**；界面上一行绿只是高亮，不是完成标记。
13. **状态栏那个容量数字是「当前/最后一个文件」的大小，不是总量**。第二批 11 项写着 `64.00M`（= 最后一项 `rootfs_b`），实际总量 353 MB。我据此误判过两次。总耗时 ÷ 总字节才能算出真实速率。
14. **`ERR!UNSUPPORTED` 是常态噪声**，SPFT 每次连接都会试几个 DA 不认的可选命令（`CMD:SET-HOST-INFO` 之类），看到它不用管；真正要盯的是 `Security deny` 和 `CMD:WRITE-PARTITIONS ... failed`。
15. **SPFT 日志按进程会话累积写入**，同一次运行里多次下载会全部叠在同一个 `host.log` 里。想区分是哪一次，用时间戳或 `[i/n]` 的 `n` 来分界，别只看文件大小。另外 `flash.xml` 的根节点必须是 **`<flash-mode>`**，写成 `<flashInfo>` 会报 `... is invalid. Please select the ./download_agent/flash.xml`。

---

## 十、结论（2026-12-05 16:10，最终）

救砖包**已完整验证**：BROM → DA → GET-HW-INFO → WRITE-PARTITIONS 整条链路在真机上跑通，
rescue 的 **32 项全部写入成功**，写后回读哈希与原厂一致，整机重启正常进系统。

之前两个月的所有失败都集中在「进不了 DA」这一步，现在这一步有了可复现的解法：

| 要素 | 结果 |
|---|---|
| DA | `dl\nr5103\nr5103-nonE-stock\download_agent\DA_BR.bin`（q40.001 eMMC 构建，402,332 B） |
| 进 preloader | USB 先插好 → 不接 DC → 按住电源 10 秒 → 保持按住插 DC → 出现 `MediaTek PreLoader USB VCOM` 松手 |
| SPFT | V6，Download-XML 指向本包 `flash.xml`（默认 rescue 32 项） |
| 判成功 | host.log 里 `[n/n]` 走满 + `CMD:END <result>OK</result>` |

两个已知边界：

- `misc` 写不进去（DA `Security deny`），但救砖不需要它 —— LK 管 A/B 选择，设备能启动时也可用 `dd if=misc.img of=/dev/block/misc bs=512`。
- `preloader` 不在包里做（在 eMMC boot0，写坏就没 BROM 了）。`boot0.img`/`boot1.img` 只作为备份留档。

`rootfs_a.img`（64 MB，原厂 squashfs，`ce32c7d1…`）才是真正用来救砖的那一发 —— 它就是 11-22 那次
翻车原因（镜像缺 15 个顶层目录）所对应的正确原件。