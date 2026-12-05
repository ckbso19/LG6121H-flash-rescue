# 原始分区镜像清单

`LG6121H-stock-partitions-v1.0.zip` 的内容。全部为 2026-11-22 在设备正常运行态下，
root shell 里 `dd if=/dev/block/<name> of=... bs=1M` 逐分区读出，
每个文件的 sha256 与设备侧 `MANIFEST.txt` 双向核对一致。

共 49 个镜像，解压后 591 MB。

## GPT 分区

| 文件 | 字节 | sha256（前 16 位） | 说明 |
|---|---:|---|---|
| `boot_a.img` | 33,554,432 | `05b2d88b840d69a1…` | Android boot image，`ANDROID!` 头 |
| `boot_b.img` | 33,554,432 | `05b2d88b840d69a1…` | 与 boot_a 逐字节相同 |
| `boot_para.img` | 2,097,152 | `76589a952757758a…` | 启动参数 |
| `boot0.img` | 4,194,304 | `0f5256ef157dfccc…` |  |
| `boot1.img` | 4,194,304 | `0f5256ef157dfccc…` |  |
| `dpm_a.img` | 1,048,576 | `e84039e523ec5d6a…` | DPM 固件 |
| `dpm_b.img` | 1,048,576 | `e84039e523ec5d6a…` |  |
| `expdb.img` | 20,971,520 | `2ea2a9dd3133819b…` | LK 启动日志区，含 ME_ID / eMMC CID |
| `flashinfo.img` | 16,777,216 | `080acf35a507ac98…` | Flash 信息区 |
| `lk_a.img` | 1,048,576 | `416a55711caf6a3c…` | Little Kernel，含 fastboot 与 SBC 校验串 |
| `lk_b.img` | 1,048,576 | `416a55711caf6a3c…` | 与 lk_a 逐字节相同 |
| `loader_ext_a.img` | 262,144 | `168dfc98c76de27d…` | 二级引导扩展 |
| `loader_ext_b.img` | 262,144 | `168dfc98c76de27d…` |  |
| `mcf1_a.img` | 8,388,608 | `073cbd66b0f8e3d9…` | MCF 1（固件自管，启动时会被重写） |
| `mcf1_b.img` | 8,388,608 | `19a6d010e71f6e17…` |  |
| `mcf2_a.img` | 8,388,608 | `928b601c17bdbbaa…` | MCF 2（固件自管，启动时会被重写） |
| `mcf2_b.img` | 8,388,608 | `ce58c7c2446ec41e…` |  |
| `mcupm_a.img` | 1,048,576 | `314b07cc2624d397…` | MCUPM 固件 |
| `mcupm_b.img` | 1,048,576 | `314b07cc2624d397…` |  |
| `md1dsp_a.img` | 10,485,760 | `cd811c1f3dc3c2d7…` | 模组 DSP 固件 |
| `md1dsp_b.img` | 10,485,760 | `cd811c1f3dc3c2d7…` |  |
| `md1img_a.img` | 83,886,080 | `57d92b64eae3426a…` | 5G 模组固件（RG600L-EU） |
| `md1img_b.img` | 83,886,080 | `57d92b64eae3426a…` |  |
| `medmcu_a.img` | 1,048,576 | `eafb42c52f082217…` | MCU 固件 |
| `medmcu_b.img` | 1,048,576 | `eafb42c52f082217…` |  |
| `misc.img` | 524,288 | `b3cf32b2ad705ed5…` | A/B 槽位记录（`\0AB0` magic @0x800） |
| `nvcfg.img` | 33,554,432 | `a2a059329a353749…` | NVRAM 配置 |
| `nvdata.img` | 33,554,432 | `81eae274b98eddfa…` | 模组 NVRAM 数据 |
| `nvram.img` | 33,554,432 | `17795a89ee577f9b…` | 射频校准与身份 |
| `para.img` | 524,288 | `07854d2fef297a06…` | 厂商参数 |
| `pi_img_a.img` | 1,048,576 | `d6b127f2b90a0f89…` | PI 镜像 |
| `pi_img_b.img` | 1,048,576 | `d6b127f2b90a0f89…` |  |
| `proinfo.img` | 3,145,728 | `bbd05cf6097ac9b1…` | 产品信息 |
| `protect1.img` | 8,388,608 | `652cb5d041cbc1fd…` | 受保护区 1 |
| `protect2.img` | 8,388,608 | `4aceafa39ee74062…` | 受保护区 2 |
| `qraw.img` | 3,145,728 | `ea1713daca0e0e0c…` | Quectel 保留 |
| `raw1.img` | 2,097,152 | `5647f05ec1895894…` | 厂商保留 |
| `raw2.img` | 2,097,152 | `5647f05ec1895894…` | 厂商保留 |
| `rootfs_a.img` | 67,108,864 | `ce32c7d1792217f3…` | 原厂 squashfs（xz / 256K 块），`ce32c7d1…` |
| `rootfs_b.img` | 67,108,864 | `ce32c7d1792217f3…` | 与 rootfs_a 逐字节相同 |
| `rootfs_sig_a.img` | 524,288 | `835dc1ba3b72fb71…` | rootfs 签名区，`cert1` 头 |
| `rootfs_sig_b.img` | 524,288 | `835dc1ba3b72fb71…` | 与 rootfs_sig_a 逐字节相同 |
| `seccfg.img` | 524,288 | `2f0cdc70929267d1…` | 安全配置 v4，type 1 |
| `spmfw_a.img` | 1,048,576 | `9659925c12431b66…` | SPM 固件 |
| `spmfw_b.img` | 1,048,576 | `9659925c12431b66…` |  |
| `sspm_a.img` | 1,048,576 | `0d1976ea4d6eee05…` | SSPM 固件 |
| `sspm_b.img` | 1,048,576 | `0d1976ea4d6eee05…` |  |
| `tee_a.img` | 1,048,576 | `1e9091ce02c7a66a…` | TrustZone |
| `tee_b.img` | 1,048,576 | `1e9091ce02c7a66a…` |  |

## eMMC 硬件分区

| 文件 | 字节 | 说明 |
|---|---:|---|
| `boot0.img` | 4,194,304 | preloader 所在区，`EMMC_BOOT` 头，代码自 0xF50 起 |
| `boot1.img` | 4,194,304 | preloader 备份区，内容与 boot0 相同 |

## 不要整包套用

`nvram` `nvdata` `nvcfg` `protect1` `protect2` `seccfg` `proinfo` 是**本机身份与校准数据**，
`expdb` 与 `boot0` 里有本机的 `ME_ID`、eMMC CID 和 preloader 构建。换机器时这几个必须排除。
