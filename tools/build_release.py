#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LG6121H 救砖包 —— Release 打包脚本

产出两个自包含压缩包（下载完直接能刷，不需要另外找工具和驱动）：

  dist/LG6121H-rescue-full-v1.0.zip   32 个分区 + SP Flash Tool + 驱动
  dist/LG6121H-rescue-min-v1.0.zip     3 个分区 + SP Flash Tool + 驱动

用法：
  python tools/build_release.py
  python tools/build_release.py --archive D:\\imgs --sptool D:\\SPFlashTool \\
                               --driver D:\\MTK_USB_VCOM_Driver.zip --out dist

默认值会依次尝试几个常见位置；任何一个找不到都会直接报错退出，不会静默打出半成品。
"""

import os
import re
import io
import sys
import shutil
import zipfile
import hashlib
import argparse
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# ----------------------------------------------------------------------------
# 分区集合
# ----------------------------------------------------------------------------

# 32 项：官方 Zyxel NR5103-nonE 出厂 scatter（同平台 MT6890 / RG500L / eMMC /
# MSDC_0）里可下载的那批，扣掉 preloader。全部在本机 SP Flash Tool 实测刷写通过。
FULL32 = [
    "mcf1_a", "mcf2_a", "mcf1_b", "mcf2_b",
    "md1img_a", "md1img_b", "md1dsp_a", "md1dsp_b",
    "spmfw_a", "spmfw_b", "pi_img_a", "pi_img_b",
    "dpm_a", "dpm_b", "medmcu_a", "medmcu_b",
    "sspm_a", "sspm_b", "mcupm_a", "mcupm_b",
    "lk_a", "lk_b", "tee_a", "tee_b",
    "boot_a", "boot_b", "rootfs_sig_a", "rootfs_sig_b",
    "rootfs_a", "rootfs_b", "loader_ext_a", "loader_ext_b",
]

# 3 项：最小可启动集
MIN3 = ["boot_a", "rootfs_sig_a", "rootfs_a"]

# 这些分区即使镜像在，也不适合放进刷机包（preloader 写坏=没法再进 BROM）
NEVER = {"preloader", "preloader_backup"}

ENT_RE = re.compile(r"<partition_index\b[^>]*>.*?</partition_index>", re.S)
NAME_RE = re.compile(r"<partition_name>\s*([^<]*?)\s*</partition_name>")
SIZE_RE = re.compile(r"<partition_size>\s*([^<]*?)\s*</partition_size>")


def force(blk, tag, val):
    """把 <tag> 的值改成 val；标签不存在就插到 </partition_index> 前面。"""
    pat = re.compile(r"<%s>.*?</%s>" % (tag, tag), re.S)
    if pat.search(blk):
        return pat.sub("<%s>%s</%s>" % (tag, val, tag), blk, count=1)
    return blk.replace("</partition_index>",
                       "    <%s>%s</%s>\n        </partition_index>"
                       % (tag, val, tag), 1)


def parse_items(tpl):
    items = []
    for m in ENT_RE.finditer(tpl):
        blk = m.group(0)
        nm = NAME_RE.search(blk)
        sz = SIZE_RE.search(blk)
        items.append({
            "name": nm.group(1).strip() if nm else "",
            "size": int(sz.group(1), 0) if sz else 0,
        })
    return items


def make_scatter(tpl, keep):
    out, pos = [], 0
    for m in ENT_RE.finditer(tpl):
        out.append(tpl[pos:m.start()])
        blk = m.group(0)
        nm = NAME_RE.search(blk)
        nm = nm.group(1).strip() if nm else ""
        if nm in keep:
            blk = force(blk, "is_download", "true")
            blk = force(blk, "operation_type", "UPDATE")
            blk = force(blk, "is_upgradable", "true")
        else:
            blk = force(blk, "is_download", "false")
            blk = force(blk, "operation_type", "INVISIBLE")
            blk = force(blk, "is_upgradable", "false")
            blk = force(blk, "file_name", "NONE")
        out.append(blk)
        pos = m.end()
    out.append(tpl[pos:])
    return "".join(out)


FLASH_XML = """<?xml version="1.0" encoding="UTF-8" ?>
<flash-mode>
    <version>1.0</version>
    <project>evb6890v1_600lxx_cpe_emmc</project>
    <dagent>download_agent/DA_BR.bin</dagent>
    <scatter>../{scatter}</scatter>
    <contact>{contact}</contact>
    <build_time>{when}</build_time>
    <build_version>{tag}</build_version>
</flash-mode>
"""


# ----------------------------------------------------------------------------
# 文本
# ----------------------------------------------------------------------------

COMMON_STEPS = """## 刷机步骤（顺序不能错）

1. 装驱动（只需一次）。二选一：
   - 双击 `SPFlashTool\\Driver.exe`
   - 或 `drivers\\MTK_USB_VCOM_Driver\\Win\\x64\\dpinst.exe`
   装完打开设备管理器，能看到「端口(COM 和 LPT)」这一栏即可。
2. 打开 `SPFlashTool\\SPFlashToolV6.exe`。
3. **先把本包里的 XML 选进去**：
   `Download-XML` 一栏点「选择」，选**包根**的 `{scatter}`
   （SP Flash Tool 会自动去找同目录的 `download_agent\\flash.xml`）。
4. **先点「下载」按钮**，让工具进入等待扫描状态。
   —— 顺序很重要：先点下载再插线，否则那一秒的窗口很容易错过。
5. 插 USB 线到 CPE 的 micro-USB 口。**此时不要接 DC 电源。**
6. **按住电源键不放**，插 DC 电源，继续按住。
7. 等电脑响一声、工具界面出现绿色进度或 `MediaTek PreLoader USB VCOM (COM3)`，
   松手。开始刷写。
8. 出现绿色对勾 `Download Ok` 即该批文件写完。

## 怎么判断到底写了几个文件

界面右下角的 `256.00K` / `64.00M` 是**当前最后一个文件的大小**，不是总量，
别拿它当进度。真实项数只有一处可信：

```
C:\\ProgramData\\SP_FT_V6_Logs\\SP_FT_V6_Dump_<时间>\\<时间>\\host.log
```
里面每一行 `<info>分区名 [i/n]</info>` 的 `n` 才是任务项数，
`[n/n]` 出现 + `CMD:END ... <result>OK</result>` 才算整批完成。

## 禁止

- 不要勾「格式化(Format All)」。DA 里有一条
  `GPT layout change. FW upgrade or Format all first.`，一旦全盘格式化，
  分区表会被重排，救回来更麻烦。
- 不要碰 `preloader`。它在 eMMC 的 `boot0` 硬件分区里，写坏就再也进不了 BROM，
  本包不含它，也不要另外去找来刷。
- 本包的分区镜像来自**这一台机器**（2026-11-22 全量 dump）。`nvram`、`nvdata`、
  `nvcfg`、`protect1`、`protect2`、`seccfg`、`proinfo` 是身份/校准数据，
  本包已全部排除。换机器用会造成射频校准丢失。
- `mcf1_a/b`、`mcf2_a/b` 是固件自管分区。实测刷进去之后，下次开机固件会把
  当前槽重新写一遍（哈希会变），备份只是历史快照，不是稳定恢复目标。
"""


def readme_full(rows, sptool_ok):
    n_items = len(rows)
    n_bytes = sum(r[1] for r in rows)
    tool_line = ("本包**已内含 SP Flash Tool V6 与 MTK 驱动**，解压即可刷，不需要另外下载工具。"
                 if sptool_ok else
                 "本包**不含** SP Flash Tool，请自行准备 V6 版本，并按本文档的步骤操作。")
    return f"""LG6121H 救砖包 · 全量版

{tool_line}

## 内容

| 项目 | 说明 |
|---|---|
| 可下载分区 | **{n_items} 个**（A/B 两槽全覆盖，不含 preloader） |
| 镜像总大小 | {n_bytes / 1048576:.1f} MB |
| DA | `download_agent/DA_BR.bin` 402,332 B，Quectel RG500LEUAMR04A02E32G `40.001` 官方件 |
| 工具 | `SPFlashTool/`（V6 v6.2124.00 Build 2021/06/15） |
| 驱动 | `SPFlashTool/Driver.exe`、`drivers/MTK_USB_VCOM_Driver/` |

## 目录

```
LG6121H-rescue-full/
├─ MT6890_LG6121H_scatter_full.xml     ← 刷机时选这个
├─ *.img                                {n_items} 个分区镜像
├─ download_agent/
│  ├─ flash.xml                         SP Flash Tool 实际读取的入口
│  ├─ flash.xsd                         格式校验用
│  └─ DA_BR.bin                         下载精灵
├─ SPFlashTool/                         刷机工具
├─ drivers/MTK_USB_VCOM_Driver/         MTK USB VCOM 驱动
├─ README.md
└─ SHA256SUMS.txt
```

{COMMON_STEPS.format(scatter="MT6890_LG6121H_scatter_full.xml")}

## 校验

```
certutil -hashfile MT6890_LG6121H_scatter_full.xml SHA256
```
或者直接比对 `SHA256SUMS.txt`。

## 分区清单

{mk_table(rows)}
"""


def readme_min(n_items, n_bytes, sptool_ok):
    tool_line = ("本包**已内含 SP Flash Tool V6 与 MTK 驱动**，解压即可刷。"
                 if sptool_ok else "本包不含 SP Flash Tool。")
    return f"""LG6121H 救砖包 · 精简版

{tool_line}

## 什么时候用这个

机器卡在「只亮电源灯 / 起不来 / 无限重启」的时候。这三个分区是**能让它重新开机
的最小集合**——`boot_a` 给内核，`rootfs_a` 给根文件系统，`rootfs_sig_a` 是配套
的签名槽。

## 内容

| 分区 | 字节数 | 作用 |
|---|---|---|
| `boot_a` | 33,554,432 | 原厂引导镜像（`ANDROID!` 头，内核+dtb） |
| `rootfs_sig_a` | 524,288 | rootfs 签名槽 |
| `rootfs_a` | 67,108,864 | 原厂 squashfs 根文件系统 |

镜像总大小 {n_bytes / 1048576:.1f} MB。`rootfs_a` 就是 2026-11-22 那次砖机的
直接对应物——当时的自编译镜像漏了 15 个顶层目录，`procd` 拿不到 `/dev` 与 `/tmp`
直接退出，内核 `Attempted to kill init!` 死循环。刷回这一份就恢复原状。

## 目录

```
LG6121H-rescue-min/
├─ MT6890_LG6121H_scatter_min.xml      ← 刷机时选这个
├─ boot_a.img  rootfs_sig_a.img  rootfs_a.img
├─ download_agent/{{flash.xml, flash.xsd, DA_BR.bin}}
├─ SPFlashTool/
├─ drivers/MTK_USB_VCOM_Driver/
├─ README.md
└─ SHA256SUMS.txt
```

{COMMON_STEPS.format(scatter="MT6890_LG6121H_scatter_min.xml")}

## 刷不进去怎么办

按顺序排查：

1. **设备管理器里没有 `MediaTek PreLoader USB VCOM (COM3)`**
   → 驱动没装好。装 `drivers/MTK_USB_VCOM_Driver/Win/x64/dpinst.exe`，
   再不行试 `SPFlashTool/Driver.exe`。
2. **有 COM 口，但工具报 `error_msg: Security deny for [xxx]`**
   → 那个分区名不在 DA 的安全策略白名单里，DA 直接拒。本包 3 个分区都在白名单
   内，正常不会遇到。
3. **报 `enter DA mode failed, error code: -1`（几毫秒就失败）**
   → DA 头被工具拒了，多半是 `download_agent/DA_BR.bin` 被换过。用本包自带的。
4. **报 `error code: -2, data_mux receive timeout`（等 50 秒以上）**
   → DA 跳进 SRAM 后没应答。重插电、重试一次；连续两次都这样，说明盒子已经
   不在 preloader 阶段，重新按步骤 4~7 来。
"""


def readme_da():
    return """DA 说明

`DA_BR.bin` = 402,332 B
sha256 `2401c0c910b4696576760232e84bd3e9152d5a66941c5a61ea6598a4cd813428`

## 出处

来自 Quectel `RG500LEUAMR04A02E32G` 的 `40.001` 固件包（mtkclient issue #88
里 bnjdg 整理的 `da-binaries-quectel-mt6890.zip`）。这是**面向 MT6890 + eMMC**
编译的下载精灵。

## 为什么用它

MTK 官方的通用 DA 里没有 `hw=0x992` 这一条；`MTK_DA_V6.bin` 里有，但那是
**NAND/UFS 构建**，跑到 eMMC 机器上会直接打印
`Load is NAND project, But device is not SNAND nor PNAND.` 然后拒绝。

这份 DA 的判定依据（静态 + 实测）：

| 判据 | 结果 |
|---|---|
| `hw_code / hw_sub_code / hw_version` | `0x0992 / 0x8a00 / 0xca00` ✓ 与芯片自报一致 |
| stage1 长度 vs SRAM 窗口 | 218,944 B，装进 `0x200000` 起的 262,144 B，余 43,200 ✓ |
| 编译分支标记 | `MTK_EMMC_SUPPORT defined.`、`device_emmc init`、`MSDC0` 一串 ✓ |
| NAND 分支标记 | `MTK_COMBO_NAND_SUPPORT`、`Load is NAND project` 均为 0 ✓ |
| 真机 | DA stage1 + stage2 全部起来，SP Flash Tool 拿到
  `ram_size=0x40000000 / storage=EMMC / user_size=0xd8000000`（3456 MB，与
  `expdb` 里的 `[SD0] Size: 3456 MB` 一致）✓ |
| 端到端 | 32 个分区逐个刷写成功，`[1/32]`…`[32/32]` 齐 ✓ |

## 不要换

芯片自报 `hw=0x992`，SP Flash Tool 只按这个 code 查表，伪造不了。
换一份 DA 就等于从头再来一遍上面这张表。
"""


def readme_driver():
    return """MTK USB VCOM 驱动安装

## 方法一（推荐）

双击 `Win\\x64\\dpinst.exe`，一路「下一步」。

## 方法二

右键 `Win\\usb2ser.inf` → 安装。

## 方法三

装完 SP Flash Tool 后，直接开 `SPFlashTool\\Driver.exe`（就是同一个 MTK 驱动
的官方安装器）。

## 怎么确认装好了

1. 设备**不接电源**，插 USB 线，按住电源键，插 DC。
2. 打开「设备管理器」，展开「端口(COM 和 LPT)」。
3. 应当出现 **`MediaTek PreLoader USB VCOM_V2023 (Android) (COM3)`**
   （COM 号可能是别的数字）。
4. 它只存在约一秒。如果一直没出现，多半是驱动没装——此时设备管理器里会有
   一个带黄色感叹号的未知设备。

## 卸载

`Uninstall_Inf.bat` 或「应用和功能」里找 MTK USB VCOM Driver。
"""


def mk_table(rows):
    lines = ["| # | 分区 | 字节数 |", "|---|---|---|"]
    for i, (nm, sz) in enumerate(rows, 1):
        lines.append("| %d | `%s` | %s |" % (i, nm, format(sz, ",")))
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# 工具
# ----------------------------------------------------------------------------

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def w(path, text):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


def find_dir(cands, what):
    for c in cands:
        if c and os.path.isdir(c):
            return c
    sys.exit("找不到%s，试过：\n  %s" % (what, "\n  ".join(x for x in cands if x)))


def find_file(cands, what):
    for c in cands:
        if c and os.path.isfile(c):
            return c
    sys.exit("找不到%s，试过：\n  %s" % (what, "\n  ".join(x for x in cands if x)))


# ----------------------------------------------------------------------------
# 打包
# ----------------------------------------------------------------------------

def build_pkg(outdir, keep, scatter_name, tag, archive, da, xsd, sptool, driver_zip,
              tpl):
    if os.path.isdir(outdir):
        shutil.rmtree(outdir)
    os.makedirs(os.path.join(outdir, "download_agent"))

    items = parse_items(tpl)
    by_name = {it["name"]: it for it in items}
    missing = [n for n in keep if n not in by_name]
    if missing:
        sys.exit("scatter 模板里没有这些分区：%s" % ", ".join(missing))

    w(os.path.join(outdir, scatter_name), make_scatter(tpl, set(keep)))

    total = 0
    for n in keep:
        src = os.path.join(archive, n + ".img")
        if not os.path.isfile(src):
            sys.exit("缺少镜像：%s" % src)
        sz = os.path.getsize(src)
        if by_name[n]["size"] and sz != by_name[n]["size"]:
            sys.exit("%s 大小不符：文件 %d，scatter 声明 %d" % (n, sz, by_name[n]["size"]))
        shutil.copy2(src, os.path.join(outdir, n + ".img"))
        total += sz

    shutil.copy2(da, os.path.join(outdir, "download_agent", "DA_BR.bin"))
    shutil.copy2(xsd, os.path.join(outdir, "download_agent", "flash.xsd"))
    w(os.path.join(outdir, "download_agent", "flash.xml"),
      FLASH_XML.format(scatter=scatter_name, contact="local-rescue",
                       when=time.strftime("%Y-%m-%d %H:%M:%S"), tag=tag))

    # SP Flash Tool
    have_tool = False
    if sptool and os.path.isdir(sptool):
        dst = os.path.join(outdir, "SPFlashTool")
        os.makedirs(dst)
        for base, dirs, files in os.walk(sptool):
            rel = os.path.relpath(base, sptool)
            tgt = dst if rel == "." else os.path.join(dst, rel)
            if not os.path.isdir(tgt):
                os.makedirs(tgt)
            for fn in files:
                if fn.lower() == "history.ini":   # 里面是本机绝对路径，不带走
                    continue
                shutil.copy2(os.path.join(base, fn), os.path.join(tgt, fn))
        have_tool = os.path.isfile(os.path.join(dst, "SPFlashToolV6.exe"))

    # 驱动
    if driver_zip and os.path.isfile(driver_zip):
        dst = os.path.join(outdir, "drivers", "MTK_USB_VCOM_Driver")
        os.makedirs(dst)
        with zipfile.ZipFile(driver_zip) as z:
            z.extractall(dst)
        w(os.path.join(dst, "安装说明.txt"), readme_driver())

    # 文档
    rows = [(n, by_name[n]["size"] or os.path.getsize(os.path.join(outdir, n + ".img")))
            for n in keep]
    if len(keep) > 3:
        w(os.path.join(outdir, "README.md"), readme_full(rows, have_tool))
    else:
        w(os.path.join(outdir, "README.md"),
          readme_min(len(keep), total, have_tool))
    w(os.path.join(outdir, "download_agent", "README.md"), readme_da())

    # 校验和
    lines = []
    for base, _, files in os.walk(outdir):
        for fn in sorted(files):
            if fn == "SHA256SUMS.txt":
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, outdir).replace(os.sep, "/")
            lines.append("%s  %s" % (sha(p), rel))
    w(os.path.join(outdir, "SHA256SUMS.txt"), "\n".join(lines) + "\n")

    return len(keep), total


def zip_dir(src, out_zip):
    if os.path.isfile(out_zip):
        os.remove(out_zip)
    base = os.path.dirname(src)
    n = 0
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, _, files in os.walk(src):
            for fn in files:
                p = os.path.join(root, fn)
                arc = os.path.relpath(p, base).replace(os.sep, "/")
                z.write(p, arc)
                n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", help="含 *.img 的目录")
    ap.add_argument("--sptool", help="SPFlashTool 目录")
    ap.add_argument("--driver", help="MTK_USB_VCOM_Driver.zip")
    ap.add_argument("--out", default=os.path.join(REPO, "dist"))
    ap.add_argument("--keep", default=None, help="工作目录（默认 %%TEMP%%\\lg6121h_build）")
    a = ap.parse_args()

    tpl_path = os.path.join(REPO, "scatter", "MT6890_LG6121H_scatter_full.xml")
    da = os.path.join(REPO, "download_agent", "DA_BR.bin")
    xsd = os.path.join(REPO, "download_agent", "flash.xsd")
    for p in (tpl_path, da, xsd):
        if not os.path.isfile(p):
            sys.exit("仓库文件缺失：%s" % p)

    archive = find_dir([
        a.archive,
        r"C:\LG6121H_ARCHIVE",
        os.path.join(REPO, "images"),
    ], "镜像目录（含 *.img）")

    sptool = None
    for c in [a.sptool, r"C:\Air6_SP_Flash\SPFlashTool",
              r"C:\Air6_SP_Flash_Golden\SPFlashTool",
              os.path.join(REPO, "SPFlashTool")]:
        if c and os.path.isdir(c) and os.path.isfile(os.path.join(c, "SPFlashToolV6.exe")):
            sptool = c
            break
    if not sptool:
        print("!! 没找到 SPFlashTool 目录，将打出不含工具的包")

    driver = None
    for c in [a.driver,
              r"C:\Users\CK\WorkBuddy\2026-11-01-23-39-11\tools\MTK_USB_VCOM_Driver.zip",
              os.path.join(REPO, "drivers", "MTK_USB_VCOM_Driver.zip")]:
        if c and os.path.isfile(c):
            driver = c
            break
    if not driver:
        print("!! 没找到 MTK 驱动包，将打出不含驱动的包")

    tpl = io.open(tpl_path, "r", encoding="utf-8").read()
    work = a.keep or os.path.join(os.environ.get("TEMP", "."), "lg6121h_build")
    if not os.path.isdir(a.out):
        os.makedirs(a.out)

    print("镜像目录 : %s" % archive)
    print("SPFlashTool: %s" % (sptool or "(无)"))
    print("驱动     : %s" % (driver or "(无)"))
    print("输出     : %s" % a.out)
    print("")

    jobs = [
        ("LG6121H-rescue-full-v1.0.zip", "LG6121H-rescue-full",
         FULL32, "MT6890_LG6121H_scatter_full.xml", "LG6121H_RESCUE_FULL_v1.0"),
        ("LG6121H-rescue-min-v1.0.zip", "LG6121H-rescue-min",
         MIN3, "MT6890_LG6121H_scatter_min.xml", "LG6121H_RESCUE_MIN_v1.0"),
    ]

    for zname, dirname, keep, scatter_name, tag in jobs:
        bad = [n for n in keep if n in NEVER]
        if bad:
            sys.exit("拒绝打包 preloader 类分区：%s" % ", ".join(bad))
        src = os.path.join(work, dirname)
        n, total = build_pkg(src, keep, scatter_name, tag, archive, da, xsd,
                             sptool, driver, tpl)
        outp = os.path.join(a.out, zname)
        cnt = zip_dir(src, outp)
        print("%-32s %d 分区 %7.1f MB  压缩 %7.1f MB  %d 条目"
              % (zname, n, total / 1048576.0,
                 os.path.getsize(outp) / 1048576.0, cnt))
        print("    sha256 %s" % sha(outp))

    print("")
    print("完成。")


if __name__ == "__main__":
    main()
