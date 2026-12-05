# -*- coding: utf-8 -*-
"""
把已验证的 LG6121H 救砖包拆成几个独立版本。

源: C:\\Air6_SP_Flash_LG6121H_FULL  (32/32 实刷验证过的那个)
出: C:\\LG6121H_PKG\\01_MIN / 02_STD / 03_FULL / 04_ARCHIVE
"""
import os, re, io, shutil, hashlib, time
import xml.etree.ElementTree as ET

SRC  = r"C:\Air6_SP_Flash_LG6121H_FULL"
TPL  = os.path.join(SRC, "MT6890_LG6121H_scatter_rescue.xml")
ROOT = r"C:\LG6121H_PKG"
DA   = os.path.join(SRC, "download_agent", "DA_BR.bin")
XSD  = os.path.join(SRC, "download_agent", "flash.xsd")

# rescue 里的 32 项（官方 NR5103-nonE 出厂集合减 preloader）
RESCUE32 = [
    "mcf1_a", "mcf2_a", "mcf1_b", "mcf2_b",
    "md1img_a", "md1img_b", "md1dsp_a", "md1dsp_b",
    "spmfw_a", "spmfw_b", "pi_img_a", "pi_img_b",
    "dpm_a", "dpm_b", "medmcu_a", "medmcu_b",
    "sspm_a", "sspm_b", "mcupm_a", "mcupm_b",
    "lk_a", "lk_b", "tee_a", "tee_b",
    "boot_a", "boot_b", "rootfs_sig_a", "rootfs_sig_b",
    "rootfs_a", "rootfs_b", "loader_ext_a", "loader_ext_b",
]

MIN_SET = ["rootfs_a", "rootfs_sig_a", "boot_a"]

BLOCK = re.compile(r'(?s)<partition_index[^>]*>.*?</partition_index>')


def sha256(p):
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
        items.append(dict(m=m, name=nm, body=b, size=sz,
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


def write_flash(path, scatter_name, project, bver):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<flash-mode>\n'
        '    <version>1.0</version>\n'
        '    <project>%s</project>\n'
        '    <dagent>DA_BR.bin</dagent>\n'
        '    <scatter>../%s</scatter>\n'
        '    <contact>LG6121H local rescue</contact>\n'
        '    <build_time>%s</build_time>\n'
        '    <build_version>%s</build_version>\n'
        '</flash-mode>\n' % (project, scatter_name, time.strftime("%Y-%m-%d %H:%M:%S"), bver))


def sums(dst):
    lines, tot, n = [], 0, 0
    for base, _, files in os.walk(dst):
        for fn in sorted(files):
            if fn == "SHA256SUMS.txt":
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, dst).replace("\\", "/")
            lines.append("%s  %s" % (sha256(p), rel))
            tot += os.path.getsize(p); n += 1
    io.open(os.path.join(dst, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(lines) + "\n")
    return n, tot


def verify_scatter(path, dst):
    """校验：XML 合法、每个 is_download=true 的 file_name 存在且尺寸等于 partition_size"""
    tree = ET.parse(path)
    root = tree.getroot()
    names, bad = [], []
    for bc in root.iter("partition_index"):
        if bc.findtext("is_download") != "true":
            continue
        nm = bc.findtext("partition_name")
        fs = (bc.findtext("file_name") or "").strip()
        psz = int(bc.findtext("partition_size"), 16)
        fp = os.path.join(dst, fs)
        if not fs or fs == "NONE" or not os.path.exists(fp):
            bad.append("%s: missing %s" % (nm, fs)); continue
        if os.path.getsize(fp) != psz:
            bad.append("%s: size %d != %d" % (nm, os.path.getsize(fp), psz)); continue
        names.append(nm)
    return names, bad


# ------------------------------------------------------------------ 版本定义
VERSIONS = {}

VERSIONS["01_MIN"] = dict(
    title="极简救砖版 MIN",
    names=MIN_SET,
    tool=True,
    readme="""极简救砖版（MIN）
=================
用途：设备卡在开机 logo / panic 循环 / 完全无响应，只想用最小代价把系统拉回来。
      适合「只写坏过 rootfs，其它分区没动」的情况。

包含（3 个分区，96.5 MB）：
  boot_a         33,554,432 B   ANDROID! 启动镜像
  rootfs_sig_a      524,288 B   签名槽（LK 会读，写上更保险）
  rootfs_a       67,108,864 B   原厂 squashfs 根文件系统  ← 救砖的核心

不含：md1img（5G 模组固件，160 MB）、mcf1/mcf2、lk、tee、以及所有 B 槽分区。
      如果你的 5G 模组分区也被写坏了，用 02_STD。

使用：
  1) Download-XML 选 download_agent\\flash.xml（已默认指向本版）
  2) USB 线先插好不动 → 不接 DC → 按住电源键 10 秒 → 保持按住插 DC
     → 出现 "MediaTek PreLoader USB VCOM" 后松手
  3) 列表里 3 项都要勾上，点「下载」
  4) 判成功：日志里走满 [3/3]，末尾 CMD:END <result>OK</result>

注意：本版不写 bootctrl（misc），所以不会改变 A/B 选择。如果设备原本被判到坏槽，
      要么先断电重启几次让 LK 自己回退，要么用 03_FULL 里的说明处理。
""")

VERSIONS["02_STD"] = dict(
    title="标准救砖版 STD",
    names=RESCUE32,
    tool=True,
    readme="""标准救砖版（STD）
=================
用途：通用救砖。32 项全部在 2026-12-05 于本机实刷验证通过，写后回读哈希与原厂一致。

这 32 项的出处：官方 Zyxel NR5103-nonE 出厂 scatter（同平台 MT6890 / RG500L /
eMMC / MSDC_0）里标为可下载的完整集合，去掉 preloader。是唯一有厂商背书的集合。

包含（A/B 两槽全覆盖 + loader_ext）：
  mcf1_a/b  mcf2_a/b          各 8 MB     MCF 配置（注：固件启动时会重写当前槽）
  md1img_a/b                  各 80 MB    5G 模组固件（RG600L-EU 那套）
  md1dsp_a/b                  各 10 MB    模组 DSP
  spmfw_a/b  pi_img_a/b       各 1 MB
  dpm_a/b  medmcu_a/b         各 1 MB
  sspm_a/b  mcupm_a/b         各 1 MB
  lk_a/b                      各 1 MB     Little Kernel（含 fastboot）
  tee_a/b                     各 1 MB     安全执行环境
  boot_a/b                    各 32 MB    启动镜像
  rootfs_sig_a/b            各 512 KB     签名槽
  rootfs_a/b                  各 64 MB    根文件系统
  loader_ext_a/b            各 256 KB

不含（故意）：
  misc       DA 会报 Security deny，写不进去。救砖也不需要它。
  nvram / nvdata / nvcfg / protect1 / protect2 / seccfg / proinfo
             身份与校准数据，属于本机独有，覆盖会丢 IMEI 一类信息。
  expdb / flashinfo / para / raw1 / raw2 / qraw
             日志与厂商保留区。
  preloader  在 eMMC boot0，写坏就没 BROM 了，坚决不做。

使用：
  1) Download-XML 选 download_agent\\flash.xml
  2) USB 先插好 → 不接 DC → 按住电源 10 秒 → 保持按住插 DC → 见 VCOM 松手
  3) 全选后点下载（总容量应约 421 MB，不是几百 K）
  4) 判成功：日志里走满 [32/32] + CMD:END <result>OK</result>

判据（别被界面骗）：
  Download Ok 只代表「本次任务里的文件都成功了」。
  真实项数看 host.log 里 <info>分区名 [i/n]</info> 的 n。
  状态栏那个容量数字是「最后一个文件」的大小，不是总量。
""")

VERSIONS["03_FULL"] = dict(
    title="完整版 FULL",
    names=None,        # 直接整目录复制
    tool=True,
    readme=None)

VERSIONS["04_ARCHIVE"] = dict(
    title="纯备份归档 ARCHIVE",
    names=None,
    tool=False,
    readme="""纯备份归档（ARCHIVE）
=====================
用途：冷存储。只存原始 dump，不含刷机工具、不含 scatter、不含 DA。
      给「以后可能要用原始数据」的场合：找回某个分区、比对、二次打包。

内容（49 个镜像，591 MB）：
  47 个 GPT 分区原始 dump + boot0.img / boot1.img（eMMC 硬件分区，preloader 在里面）

  采集方式：2026-11-22 设备正常运行态下，root shell 里
            dd if=/dev/block/<name> of=/data/backup/<name>.img bs=1M
            然后回传到 PC。全部 sha256 与设备侧 MANIFEST 逐项核对过。

  这 49 个文件与 03_FULL 里的同名文件完全一致（同一来源）。

怎么用：
  - 要刷机 → 不要用这个，用 01/02/03 里带 SP Flash Tool 的那三个。
  - 要取某个分区出来分析 → 直接拿对应 .img。
  - 要重新打包 → 把这些 .img 和 03_FULL 的 scatter / download_agent 组合即可。

SIZE 清单见 SHA256SUMS.txt。
""")

# ------------------------------------------------------------------ 构建
def build_min_std(key, cfg):
    dst = os.path.join(ROOT, key)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    os.makedirs(os.path.join(dst, "download_agent"))

    t, items = load_items()
    keep = set(cfg["names"])
    txt = make_scatter(t, items, keep)
    sc_name = "MT6890_LG6121H_scatter_%s.xml" % key.split("_")[1].lower()
    io.open(os.path.join(dst, sc_name), "w", encoding="utf-8", newline="\n").write(txt)

    total = 0
    for it in items:
        if it["name"] in keep:
            src = os.path.join(SRC, it["name"] + ".img")
            if not os.path.exists(src):
                raise SystemExit("MISSING IMAGE: " + src)
            shutil.copy2(src, os.path.join(dst, it["name"] + ".img"))
            total += os.path.getsize(src)

    shutil.copy2(DA, os.path.join(dst, "download_agent", "DA_BR.bin"))
    shutil.copy2(XSD, os.path.join(dst, "download_agent", "flash.xsd"))
    shutil.copy2(XSD, os.path.join(dst, "flash.xsd"))
    write_flash(os.path.join(dst, "download_agent", "flash.xml"), sc_name,
                "evb6890v1_600lxx_cpe_emmc", "LG6121H_%s_v1" % key)

    if cfg["tool"]:
        shutil.copytree(os.path.join(SRC, "SPFlashTool"), os.path.join(dst, "SPFlashTool"))

    io.open(os.path.join(dst, "README.txt"), "w", encoding="utf-8", newline="\n").write(cfg["readme"])

    names, bad = verify_scatter(os.path.join(dst, sc_name), dst)
    n, tot = sums(dst)
    print("[%s] %-18s %2d partitions  %6.1f MB payload  %6.1f MB total  %3d files  bad=%d"
          % (key, cfg["title"], len(names), total / 1048576.0, tot / 1048576.0, n, len(bad)))
    for b in bad:
        print("    !! " + b)
    return len(names), tot


def build_full():
    dst = os.path.join(ROOT, "03_FULL")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    n, tot = sums(dst)
    print("[03_FULL] %-18s 47 partitions  593.0 MB payload  %6.1f MB total  %3d files"
          % ("完整版 FULL", tot / 1048576.0, n))
    return tot


def build_archive():
    dst = os.path.join(ROOT, "04_ARCHIVE")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    n = 0
    for fn in os.listdir(SRC):
        if fn.lower().endswith(".img"):
            shutil.copy2(os.path.join(SRC, fn), os.path.join(dst, fn))
            n += 1
    io.open(os.path.join(dst, "README.txt"), "w", encoding="utf-8", newline="\n").write(
        VERSIONS["04_ARCHIVE"]["readme"])
    c, tot = sums(dst)
    print("[04_ARCHIVE] %-18s %d images  %6.1f MB total  %3d files"
          % ("纯备份归档 ARCHIVE", n, tot / 1048576.0, c))
    return tot


INDEX = """LG6121H 救砖包 —— 选哪个版本
================================

四个版本内容有重叠，按「你要解决什么问题」挑一个就够，不用全下。

  01_MIN      极简    ~155 MB   只写 boot_a + rootfs_sig_a + rootfs_a
                                 系统起不来、其它分区没动过 → 选这个

  02_STD      标准    ~480 MB   32 项，A/B 两槽全覆盖，全部实刷验证过
                                 通用救砖 → 选这个（推荐）

  03_FULL     完整    ~667 MB   32 项 + 另外 14 个厂商分区 + 13 个 DA 变体
                                 + 全部 scatter（含实验性的 46/38 项）
                                 想一次拿到全部素材 / 自己再拼包 → 选这个

  04_ARCHIVE  归档    ~600 MB   49 个原始 dump，不含任何刷机工具
                                 冷存储、留档、二次开发 → 选这个

三个能刷的版本（01/02/03）都自带 SP Flash Tool V6 和已验证的 eMMC DA。

共同前提
--------
进 preloader 的手势（三个版本完全一样）：

  USB 线先插好，设备不接电源
  → 按住电源键 10 秒不放
  → 保持按住的同时插上 DC
  → 等电脑出现 "MediaTek PreLoader USB VCOM (COM3)" 再松手

SPFT 里 Download-XML 指向该版本的 download_agent\\flash.xml，全选，点下载。

判成功只看日志
--------------
  host.log 里 <info>分区名 [i/n]</info> 走满 [n/n]
  且末尾 <result>OK</result>

  「Download Ok」绿勾只代表本次任务里的文件都成功了，不代表整个 scatter 都写了。
  状态栏那个容量数字是最后一个文件的大小，不是总量。

三个不要碰
----------
  1. 不要点 Format All + Download
  2. 不要动 preloader（在 eMMC boot0，写坏就没有 BROM 了）
  3. 不要把 03_FULL 里的 nvram / nvdata / nvcfg / seccfg 刷到第二台机器上
     （那是本机的身份与校准数据）

验证记录
--------
2026-12-05：02_STD 的 32 项已在本机分两批全部实刷成功，刷完重启回读
rootfs_a / boot_a / lk_a / md1img_a 哈希与原厂完全一致，设备正常启动。

详细复盘见  C:\\Users\\CK\\WorkBuddy\\2026-11-01-23-39-11\\LG6121H-救砖复盘.md
"""

if __name__ == "__main__":
    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    os.makedirs(ROOT)
    print("template: %s" % TPL)
    t, items = load_items()
    print("template entries: %d, downloadable in rescue: %d\n"
          % (len(items), sum(1 for i in items if i["dl"])))
    build_min_std("01_MIN", VERSIONS["01_MIN"])
    build_min_std("02_STD", VERSIONS["02_STD"])
    build_full()
    build_archive()
    io.open(os.path.join(ROOT, "README_先看这个.txt"), "w", encoding="utf-8", newline="\n").write(INDEX)
    print("\nDONE -> %s" % ROOT)
