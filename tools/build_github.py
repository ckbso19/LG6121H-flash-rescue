# -*- coding: utf-8 -*-
"""
生成用于 GitHub 留档的两套包（full / min）+ 仓库骨架。

与本地 PKG 的差别：
  1) DA 只保留原厂那一份（q40.001, 402,332 B），其余 12 个变体全部剔除
  2) 只出两个版本：full(32 项) / min(3 项)
  3) 不带 SP Flash Tool（授权与体积），README 里写清版本号
  4) 进 preloader 的顺序按实测更正：软件先点下载 → 再插 USB → 按住电源插 DC
"""
import os, re, io, shutil, hashlib, zipfile, time
import xml.etree.ElementTree as ET

SRC    = r"C:\Air6_SP_Flash_LG6121H_FULL"
RP     = r"C:\LG6121H_GITHUB"
TPL    = os.path.join(SRC, "MT6890_LG6121H_scatter_rescue.xml")
DA     = os.path.join(SRC, "download_agent", "DA_BR.bin")
XSD    = os.path.join(SRC, "download_agent", "flash.xsd")
DOCS   = r"C:\Users\CK\WorkBuddy\2026-11-01-23-39-11"

DA_SHA = "2401c0c910b4696576760232e84bd3e9152d5a66941c5a61ea6598a4cd813428"

RESCUE32 = ["mcf1_a", "mcf2_a", "mcf1_b", "mcf2_b",
            "md1img_a", "md1img_b", "md1dsp_a", "md1dsp_b",
            "spmfw_a", "spmfw_b", "pi_img_a", "pi_img_b",
            "dpm_a", "dpm_b", "medmcu_a", "medmcu_b",
            "sspm_a", "sspm_b", "mcupm_a", "mcupm_b",
            "lk_a", "lk_b", "tee_a", "tee_b",
            "boot_a", "boot_b", "rootfs_sig_a", "rootfs_sig_b",
            "rootfs_a", "rootfs_b", "loader_ext_a", "loader_ext_b"]
MIN3 = ["boot_a", "rootfs_sig_a", "rootfs_a"]

BLOCK = re.compile(r'(?s)<partition_index[^>]*>.*?</partition_index>')

ENTRY = """进入 preloader（实测有效，顺序别搞反）
------------------------------------
  1. SP Flash Tool 里选好 Download-XML，先点「下载」——让它进入等待状态
  2. 插上 USB 数据线（此时设备还没接电源）
  3. 按住电源键不放，同时插上 DC 电源
  4. 等电脑上出现 "MediaTek PreLoader USB VCOM (COM3)"，松手

  软件必须先进入下载等待，再上电；反过来永远抓不到窗口。
"""

JUDGE = """判断成功（别被界面骗）
----------------------
  host.log 里 <info>分区名 [i/n]</info> 走满 [n/n]，末尾 <result>OK</result>

  - 绿色 "Download Ok" 只代表「本次任务里的文件都成功了」，
    不代表整个 scatter 都写了。真实项数只看 [i/n] 的 n。
  - 状态栏那个容量数字是「最后一个文件」的大小，不是总量。
  - ERR!UNSUPPORTED 是常态噪声（SPFT 会试几个 DA 不认的可选命令），不用管。
"""

DONT = """三条不要碰
----------
  1. 不要点「格式化全部 + 下载」（Format All + Download）
  2. 不要写 preloader —— 它在 eMMC boot0，写坏就没有 BROM 了
  3. 不要把本包里的分区镜像刷到第二台机器上（本包无 nvram/nvdata，
     但一旦你自己加进来，那些是本机身份与校准数据）
"""

FULL_README = """LG6121H 救砖包 · 全量版
=======================

适用：烽火 LG6121H（MT6890V / eMMC）5G CPE
内容：32 个分区，A/B 两槽全覆盖，合计 421.5 MB
验证：2026-12-05 在本机分两批全部实刷成功，刷完重启回读哈希与原厂一致

包含
----
  mcf1_a/b  mcf2_a/b          各 8 MB
  md1img_a/b                  各 80 MB    5G 模组固件
  md1dsp_a/b                  各 10 MB
  spmfw_a/b  pi_img_a/b       各 1 MB
  dpm_a/b  medmcu_a/b         各 1 MB
  sspm_a/b  mcupm_a/b         各 1 MB
  lk_a/b                      各 1 MB
  tee_a/b                     各 1 MB
  boot_a/b                    各 32 MB
  rootfs_sig_a/b            各 512 KB
  rootfs_a/b                  各 64 MB
  loader_ext_a/b            各 256 KB

不包含（故意）
--------------
  misc        DA 会返回 Security deny，写不进去；救砖也不需要它
  nvram nvdata nvcfg protect1 protect2 seccfg proinfo
              身份与校准数据，属于本机独有
  expdb flashinfo para raw1 raw2 qraw
              日志与厂商保留区
  preloader   在 eMMC boot0

为什么是这 32 项
----------------
取自官方 Zyxel NR5103-nonE 出厂 scatter（同平台 MT6890 / RG500L / eMMC /
MSDC_0）中标记为可下载的完整集合，去掉 preloader。是唯一有厂商背书的集合。

""" + ENTRY + """
""" + JUDGE + """
""" + DONT + """

DA
--
download_agent/DA_BR.bin  402,332 B  sha256 2401c0c9…
取自 Quectel RG500LEUAMR04A02E32G_40.001 官方固件包，是原厂 eMMC 构建。
不用换，也不要用别的 DA（网上能搜到的多数是 NAND 构建，会报
"Load is NAND project"）。
"""

MIN_README = """LG6121H 救砖包 · 精简版
=======================

适用：烽火 LG6121H（MT6890V / eMMC）5G CPE
内容：3 个分区，合计 96.5 MB
场景：系统起不来 / 卡 logo / panic 循环，而 5G 模组分区没被写过

包含
----
  boot_a          33,554,432 B   ANDROID! 启动镜像
  rootfs_sig_a       524,288 B   签名槽
  rootfs_a        67,108,864 B   原厂 squashfs 根文件系统

`rootfs_a` 就是 2026-11-22 那次砖机的直接对应物 —— 当时的自编译镜像漏了
15 个顶层目录（dev/proc/sys/tmp/mnt/rom/overlay 等），squashfs 只读没法
mkdir，procd 起来就死、内核 panic。这个 64 MB 的 img 是原厂原件，哈希
ce32c7d1…，写回去就能启动。

如果你的 5G 模组分区也被写坏了（刷过 md1img），用全量版。

""" + ENTRY + """
""" + JUDGE + """
""" + DONT

DA_README = """DA 说明
=======
本目录只保留一份 DA：`DA_BR.bin`（402,332 B）

  sha256  2401c0c910b4696576760232e84bd3e9152d5a66941c5a61ea6598a4cd813428
  出处    Quectel RG500LEUAMR04A02E32G_40.001 官方固件包
  构建    MTK_DA_v6_2023-12-20 13:07:58，eMMC 分支
  实测    stage1 218,944 B @0x200000（SRAM 窗口 0x40000 内），
          跑完 stage1+stage2，SPFT 拿到 ram_size=0x40000000 storage=EMMC
          block_size=0x200 user_size=0xd8000000

为什么只有一份
--------------
网上能找到的 MT6890 DA 大多是 NAND 构建（含 "Load is NAND project" 分支），
放到 eMMC 机上会直接拒绝初始化存储。这台机器需要的条件很窄：

  hw_code 0x0992 + hw_sub_code 0x8a00 + hw_ver 0xca00
  且 stage1 ≤ 0x40000 - (addr & 0xFFFFF)（即不能越 SRAM 窗口）
  且编译时带 MTK_EMMC_SUPPORT、不带 MTK_COMBO_NAND_SUPPORT

扫过工作区里 11 个 DA 容器、上百个条目，同时满足的只有这一份。

恢复它之前我们试过 12 个变体（重打包、改 hw code、改分支），全部失败，
所以不要再往里塞别的 DA。
"""


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def load_items():
    t = io.open(TPL, encoding="utf-8").read()
    items = []
    for m in BLOCK.finditer(t):
        b = m.group(0)
        nm = re.search(r'<partition_name>(.*?)</partition_name>', b).group(1)
        sz = int(re.search(r'<partition_size>(.*?)</partition_size>', b).group(1), 16)
        addr = re.search(r'<linear_start_addr>(.*?)</linear_start_addr>', b)
        items.append(dict(m=m, name=nm, body=b, size=sz,
                          addr=int(addr.group(1), 16) if addr else 0,
                          dl='<is_download>true</is_download>' in b))
    return t, items


def make_scatter(t, items, keep):
    out, pos = [], 0
    for it in items:
        b = it["body"]
        if it["name"] not in keep:
            b = (b.replace('<is_download>true</is_download>', '<is_download>false</is_download>')
                  .replace('<operation_type>UPDATE</operation_type>', '<operation_type>INVISIBLE</operation_type>')
                  .replace('<is_upgradable>true</is_upgradable>', '<is_upgradable>false</is_upgradable>'))
            mm = re.search(r'<file_name>(.*?)</file_name>', b)
            if mm:
                b = b.replace(mm.group(0), '<file_name>NONE</file_name>', 1)
        out.append(t[pos:it["m"].start()]); out.append(b); pos = it["m"].end()
    out.append(t[pos:])
    return "".join(out)


def flash_xml(path, scatter_name, tag):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<flash-mode>\n'
        '    <version>1.0</version>\n'
        '    <project>evb6890v1_600lxx_cpe_emmc</project>\n'
        '    <dagent>DA_BR.bin</dagent>\n'
        '    <scatter>../%s</scatter>\n'
        '    <contact>LG6121H local rescue</contact>\n'
        '    <build_time>2026-12-05</build_time>\n'
        '    <build_version>LG6121H_%s_v1.0</build_version>\n'
        '</flash-mode>\n' % (scatter_name, tag))


def build_pkg(dst, keep, scatter_name, tag, readme):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, "download_agent"))
    t, items = load_items()
    io.open(os.path.join(dst, scatter_name), "w", encoding="utf-8",
            newline="\n").write(make_scatter(t, items, set(keep)))
    total = 0
    for it in items:
        if it["name"] in keep:
            s = os.path.join(SRC, it["name"] + ".img")
            shutil.copy2(s, os.path.join(dst, it["name"] + ".img"))
            total += os.path.getsize(s)
    shutil.copy2(DA, os.path.join(dst, "download_agent", "DA_BR.bin"))
    shutil.copy2(XSD, os.path.join(dst, "download_agent", "flash.xsd"))
    shutil.copy2(XSD, os.path.join(dst, "flash.xsd"))
    flash_xml(os.path.join(dst, "download_agent", "flash.xml"), scatter_name, tag)
    io.open(os.path.join(dst, "README.md"), "w", encoding="utf-8", newline="\n").write(readme)
    return total, len(keep)


def sums_for(dst):
    lines = []
    for base, _, fs in os.walk(dst):
        for fn in sorted(fs):
            if fn == "SHA256SUMS.txt":
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, dst).replace("\\", "/")
            lines.append("%s  %s" % (sha(p), rel))
    io.open(os.path.join(dst, "SHA256SUMS.txt"), "w", encoding="utf-8",
            newline="\n").write("\n".join(lines) + "\n")
    return len(lines)


def zip_dir(srcdir, zpath):
    if os.path.exists(zpath):
        os.remove(zpath)
    base = os.path.dirname(srcdir)
    name = os.path.basename(srcdir)
    n = 0
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for b, _, fs in os.walk(srcdir):
            for fn in sorted(fs):
                p = os.path.join(b, fn)
                z.write(p, os.path.join(name, os.path.relpath(p, srcdir)))
                n += 1
    return n, os.path.getsize(zpath)


def partition_table(items, keep):
    rows = ["| # | 分区 | 起始地址 | 大小 | 本包 |", "|---|---|---|---|---|"]
    i = 0
    for it in items:
        if it["size"] == 0:
            continue
        i += 1
        rows.append("| %d | `%s` | `0x%08X` | %s | %s |"
                    % (i, it["name"], it["addr"], human(it["size"]),
                       "✅" if it["name"] in keep else "—"))
    return "\n".join(rows)


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


if __name__ == "__main__":
    if os.path.isdir(RP):
        shutil.rmtree(RP)
    os.makedirs(RP)

    # ---------- 两个可刷包 ----------
    full_dir = os.path.join(RP, "dist", "LG6121H-rescue-full")
    min_dir = os.path.join(RP, "dist", "LG6121H-rescue-min")
    ft, fc = build_pkg(full_dir, RESCUE32, "MT6890_LG6121H_scatter_full.xml",
                       "FULL", FULL_README)
    mt, mc = build_pkg(min_dir, MIN3, "MT6890_LG6121H_scatter_min.xml",
                       "MIN", MIN_README)
    print("full : %2d 分区 %6.1f MB" % (fc, ft / 1048576.0))
    print("min  : %2d 分区 %6.1f MB" % (mc, mt / 1048576.0))

    nf = sums_for(full_dir)
    nm = sums_for(min_dir)
    print("sums : full %d 条, min %d 条" % (nf, nm))

    # ---------- zip ----------
    zf = os.path.join(RP, "dist", "LG6121H-rescue-full-v1.0.zip")
    zm = os.path.join(RP, "dist", "LG6121H-rescue-min-v1.0.zip")
    cf, sf = zip_dir(full_dir, zf)
    cm, sm = zip_dir(min_dir, zm)
    print("zip  : full %d 文件 %.1f MB" % (cf, sf / 1048576.0))
    print("zip  : min  %d 文件 %.1f MB" % (cm, sm / 1048576.0))

    # ---------- 仓库骨架 ----------
    for d in ("docs", "scatter", "download_agent", "tools"):
        os.makedirs(os.path.join(RP, d))
    t, items = load_items()
    io.open(os.path.join(RP, "scatter", "MT6890_LG6121H_scatter_full.xml"), "w",
            encoding="utf-8", newline="\n").write(make_scatter(t, items, set(RESCUE32)))
    io.open(os.path.join(RP, "scatter", "MT6890_LG6121H_scatter_min.xml"), "w",
            encoding="utf-8", newline="\n").write(make_scatter(t, items, set(MIN3)))
    shutil.copy2(DA, os.path.join(RP, "download_agent", "DA_BR.bin"))
    shutil.copy2(XSD, os.path.join(RP, "download_agent", "flash.xsd"))
    flash_xml(os.path.join(RP, "download_agent", "flash_full.xml"),
              "MT6890_LG6121H_scatter_full.xml", "FULL")
    flash_xml(os.path.join(RP, "download_agent", "flash_min.xml"),
              "MT6890_LG6121H_scatter_min.xml", "MIN")
    io.open(os.path.join(RP, "download_agent", "README.md"), "w",
            encoding="utf-8", newline="\n").write(DA_README)
    shutil.copy2(os.path.join(DOCS, "LG6121H-救砖复盘.md"),
                 os.path.join(RP, "docs", "recovery-notes.md"))
    if os.path.exists(os.path.join(DOCS, "LG6121H-DA-验证记录.md")):
        shutil.copy2(os.path.join(DOCS, "LG6121H-DA-验证记录.md"),
                     os.path.join(RP, "docs", "da-verification.md"))
    io.open(os.path.join(RP, "docs", "partition-table.md"), "w",
            encoding="utf-8", newline="\n").write(
        "# LG6121H 分区表\n\n"
        "从设备 `/proc/partitions` 与 scatter 双向核对得出，51 个 GPT 分区 + "
        "eMMC boot0/boot1 两个硬件分区。\n\n"
        "「本包」列：✅ 表示在 full 包的可下载集合里。\n\n"
        + partition_table(items, set(RESCUE32)) + "\n")

    print("repo : docs/scatter/download_agent/tools 已建")
    print("DONE -> %s" % RP)
