DA 说明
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
