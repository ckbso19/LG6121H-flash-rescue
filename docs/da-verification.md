# LG6121H — DA 可用性验证记录

本机 BROM 自报：`hw=0x0992 / sub=0x8a00 / hwver=0xca01 / swver=0x1`，
`DA payload addr = 0x201000`，SRAM 可写窗口 `0x40000 = 262144` 字节。
所以任何候选 DA 必须同时过**三道门**，缺一不可。

---

## 门 1：结构门（容器能被解析、条目能被选中）

判据：`mtkclient` 的 `DAconfig` 能打开文件，`dasetup` 里存在 `0x992` 键，
且 `setup()` 真的把它选出来（不是返回 `None`）。

```python
cfg = MtkConfig(loglevel=..., gui=None)
cfg.chipconfig.dacode = 0x0992
cfg.chipconfig.hwver  = 0xCA01
cfg.chipconfig.swver  = 0x0001
dc = DAconfig(stub, loader=path, loglevel=...)
dc.setup()
ld = dc.da_loader          # 必须是对象，不能是 None
```

实测结果：

| DA | 字节数 | 版本串 | 条目 | `setup()` | 判定 |
|---|---|---|---|---|---|
| q40.001 | 402332 | `MTK_DA_v6_2023-12-20 13:07:58` | `['0x992']` | `hw=0992 sub=8a00 hver=ca00 sw=0000` | **PASS** |
| resign | 394908 | `MTK_DA_v6_2020-12-29 12:09:55` | `['0x992']` | 同上 | **PASS** |
| nr5103 | 381660 | `MTK_DA_v6_2023-06-28 04:13:19` | `['0x992']` | 同上 | PASS（但见门 2） |
| V6 | 13529076 | `MTK_DA_v6_2021-11-03 19:04:09_viperbjk` | 9 条含 `0x992` | 同上 | PASS（但见门 2） |
| mt6590 容器 | 7612280 | — | 26 条，**无 0x992** | `None` | **FAIL** |

> mt6590 那行说明一件重要的事：`0x0598` 之所以能跑，是我把它的载荷重新登记成了
> `0x992`（`f\MTK_DA_992_EMMC.bin`）。原生文件里根本没有 `0x992` 条目。

---

## 门 2：存储门（这个 DA 到底编了哪种存储分支）

这是唯一定生死的判据，也是之前判断错的地方。做法：切出 region[1]（stage1）
与 region[2]（stage2）的原始字节，数编译期字符串。

| 特征串 | 含义 |
|---|---|
| `MTK_EMMC_SUPPORT defined.` | 编进了 eMMC 分支 |
| `MTK_COMBO_NAND_SUPPORT defined.` | 编进了 NAND 分支 |
| `Load is NAND project, But device is not SNAND nor PNAND.` | 只编了 NAND，非 NAND 设备直接拒绝 |
| `device_emmc init` / `emmc_init start.` | eMMC 初始化入口 |
| `nand chip init fail.` / `nandx init error` | NAND 初始化入口 |
| `Flash new PGPT` / `Flash new SGPT` | 会写 GPT 分区表 |
| `EMMC-USER` / `EMMC-BOOT1` / `EMMC_RPMB` | eMMC 硬件分区模型 |

实测：

```
DA             XML-START XML-END  eMMC  NAND  NANDonly  eMMCinit  NANDinit  PGPT  NANDWHOLE
q40.001            2        2       1     0       0        2         0       2       1
resign             2        2       1     0       0        2         0       2       1
nr5103(NAND)       2        2       0     1       2        0         1       2       1
V6_0x992           2        2       0     1       2        0         1       2       1
```

字符串差集（q40 独有 vs nr5103 独有）：

**q40.001 独有**
```
MTK_EMMC_SUPPORT defined.
emmc_init start.
device_emmc init
EMMC INFO boot1[%llx] user[%llx]
[%s]: msdc%d start mmc_init_card()
[MSDC%d] Erase address out of range! / Set erase start addrees ... / mmc swtich failed.part<%d>
MSDC0 HCLK_MUX / MODE5 / MODE6 / IES / SMT / TDSEL0_0 / RDSEL0 / DRV0 / PUPD0 / R0 / R1
Erase EMMC failed at 0x%llx length 0x%llx
RPMB key is successfully programmed!!
%s, mmc_rpmb_part_ops failed!! (%x)
Flash new PGPT / Flash new SGPT
```

**nr5103 独有**
```
MTK_COMBO_NAND_SUPPORT defined.
Load is NAND project, But device is not SNAND nor PNAND.
nand chip init fail. / nand base init fail! / nandx init error (%d)!
interface_nandx_init / mark_nand_bad / alloc nand_slc fail / alloc nand_spi fail
nand_bbt: error reading BBT page, ret:-%x
NAND acctiming: 0x%x, strobe_sel:0x%x
***device_nand init pass.***
```

结论：**q40.001 与 resign 是纯 eMMC 构建；nr5103 与 V6 那条是纯 NAND 构建。**
本机 51 个分区全是 GPT 项、`/proc/mtd` 为空、`mmcblk0` 3.375 GiB —— 只能吃前两份。

> 注：之前我把「NR5103 的 README 写 uses eMMC storage」当成 DA 也是 eMMC，这是错的。
> README 讲的是那块**主板**的存储介质；DA 文件本身是 NAND 编译分支。两件事。

---

## 门 3：空间门（stage1 装不装得进 SRAM 窗口）

判据：`room = 0x40000 - (region[1].m_start_addr & 0xFFFFF)`，要求
`region[1].m_len <= room`，否则 DA1 执行时会踩到窗口外，后果就是我们见过的那种
「跳转 ok、然后整个控制端点死掉」。

| DA | stage1 | 起始地址 | 余量 | 判定 |
|---|---|---|---|---|
| q40.001 | 218,944 | `0x00200000` | **剩 43,200** | FITS |
| resign | 213,728 | `0x00200000` | **剩 48,416** | FITS |
| nr5103 | 194,064 | `0x00200000` | 剩 68,080 | FITS |
| V6 `0x992` | 190,640 | `0x00200000` | 剩 71,504 | FITS |
| **`0x6885`**（已试，崩） | **331,688** | `0x00200000` | **超 65,448** | **OVER → 炸** |
| **`0x6853`** | 352,472 | `0x00200000` | 超 86,232 | OVER |
| **`0x6893`** | 348,392 | `0x00200000` | 超 82,152 | OVER |

这一门解释了历史：`0x6885` 不是「协议不对」，是**物理上装不下**。

---

## 门 4（最后一门，还没过）：真机只读实测

前三门都是静态判据，只能证明「结构、存储、空间都对得上」。真正的终点是让设备
自己确认分区表 —— **`printgpt` 只读，不写任何东西**：

```powershell
$env:PYTHONPATH="$PWD\f;$PWD\tools\pylibs;$PWD\tools\mtkclient-main"
python -u f\verify_da.py gate --loader "$PWD\dl\issue88\bnjdg\01_quectel-RG500LEUAMR04A02E32G_40.001\DA_BR.bin"
python -u f\verify_da.py live --loader "$PWD\dl\issue88\bnjdg\01_quectel-RG500LEUAMR04A02E32G_40.001\DA_BR.bin" --wait 900 --fresh
```

`live` 模式做的事，按顺序：

1. 等一个干净的 `0e8d`（`--fresh` 会先等残影消失，避免白烧一次上电）；
2. 打开一次端口，绝不 close/reopen（重开会让 preloader USB 状态机复位）；
3. 4 字节 BROM 同步 `A0 0A 50 05`，或直接 `0xFD` 探命令模式；
4. `preloader.init()` → 打印 `HW code / subcode / hwver / swver / ME_ID`；
5. `daconfig.setup()` → 确认选中的是哪个条目、`damode` 是 XML 还是 XFLASH；
6. `upload_da()` → 走到 `DA Stage 1 successfully loaded` 才算 DA 活了；
7. `get_gpt()` → 把分区表和本机已知的 51 个名字逐个比对，输出
   `*** VERIFIED ***` 或缺哪几个。

判定标准写死在脚本里：`EXPECT` 是那 51 个分区名（misc/para/expdb/…/flashinfo）。
**只有 `missing` 为空才算这份 DA 真能用。**

### 上机注意

- `--fresh` 必须配「USB 先插好 → 不接 DC → 按住电源 10 秒 → 保持按住插 DC」；
- 一份 DA 只试 2 次，失败必须断电，别连着撞 B 槽的失败计数；
- `live` 全程只调 `get_gpt()` 与 `printgpt`，没有任何 `readflash`/`writeflash`；
- 通过之后再谈读分区（那时才需要 `readflash`，仍然只读）。

---

## 顺带记录：BROM 层已经证明的事

`expdb` 里那次插线成功的周期（BOOT 2）：

```
[PMIC]IsUsbCableIn 1
[PLFM] USB cable in
[TOOL] Enumeration(Start)
[TOOL] Enumeration(End): OK 324ms
usbdl_vfy_da:disabled
```

- `Enumeration OK` ⇒ 下载通道物理可用；
- `usbdl_vfy_da:disabled` ⇒ **DA 本体不做签名校验**，任何 DA 都能上；
- `[SBC] sbc_en = 0` ⇒ rootfs 也不强制验签。

所以这三道门过了之后，剩下的只是「DA 能不能跑完」，不涉及任何签名障碍。
