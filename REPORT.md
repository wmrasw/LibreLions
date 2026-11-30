# 美加狮 MADLIONS NANO68 — 离线驱动逆向报告（历史记录）

> **历史逆向记录**：初版 2026-11-22；最后修订 2026-11-29（对应当前项目 LibreLions v1.0.0：Nuitka 打包版语言切换自动重启修复（v1.116.2 frozen 识别；v1.116.3 QProcess→Popen；v1.0.0 _restart_executable 解析真实 exe）+ 第二实例原生 MessageBoxW 提示，Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包已验证（未签名）；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.0 tag）；CI 当前通过，CD 仅 v* tag 构建并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新仍未做；当前 HEAD 以仓库为准）。本文保留逆向过程、协议与历史结论；**当前实现状态、页面/命令入口与版本事实以 PROJECT.md、README.md 为准**，本报告不再维护逐版本更新摘要。
> 对象：接在本机上的实体键盘（USB 373B:1064，固件 1.10，build "Apr  7 2025,18:22:58"）
> 方法：官方 WebHID 驱动 bundle 反混淆（archive/webdriver/webdriver/）+ 实机读写抓包 + 官方界面逐项对照。后续写入测试均先整盘备份、结束后回滚并校验；校准流程曾在真机验证（校准数据固件不可读）。
> **设备安全**：2026-11-27 经用户授权执行过一次恢复出厂，当前设备配置为出厂默认；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68；UI 全绿/保存成功/背光恢复；cal status --seconds 30 采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；关闭 GUI 后 selftest 0 QML warning；指纹当时为 8091c5c8…b50b7c；用户随后删除后续真机测试残留 MT A/B（已核对出厂基线 MT 块均为全 0，非用户配置），删除后 MT/DKS/TGL 全 0、无 orphan，当前基线 `backups/BASELINE-CURRENT-20261129.json`、指纹 5f43e0c7…9db65；旧 8091 基线含该残留 MT，仅作历史/对照。）；校准数据仍不可读取/备份/枚举，14 键采样非逐键证明，Pro/Plus/双设备未验证。完整备份/基线见 HANDOFF §3，**未经用户同意不要 restore 旧备份**。
> 勘误说明：早期版本中的地址端序结论、校验和范围、宏对齐规则均已被推翻，正文为最终修正结论；第 4.5 节保留历史勘误记录。

## 1. 设备识别（实测）

| 项目 | 值 |
|---|---|
| USB VID:PID | 373B:1064 |
| 产品串 (iProduct) | Nano 68 |
| 厂商串 (iManufacturer) | Shenzhen Yizhita Technology Co., Ltd.（深圳壹智塔 / Yizhita） |
| 序列号 | 2024-04-25 |
| USB 版本 | 0110，复合设备，3 个接口（MI_00 / MI_01 / MI_02） |
| 固件版本 | 1.10 |
| 固件构建串 | "Apr  7 2025,18:22:58"（由 GetInfo 命令 0x03 读出） |
| Bootloader PID | 0x202B（官方升级模式，本方案不涉及） |

HID 集合（实测枚举）：

| 接口 | usage page:usage | 方向长度 | 用途 |
|---|---|---|---|
| MI_00 | 0x01:0x06 | in 9 / out 2 | 标准 boot 键盘（BIOS/开机可用） |
| MI_01 | 0x01:0x00 | in 65 / out 65 | 配置通道（64 字节 payload，report ID 0） |
| MI_02 Col01 | 0x01:0x06 | in 16 | NKRO 键盘 |
| MI_02 Col02 | 0x01:0x02 | in 6 | 鼠标 |
| MI_02 Col03 | 0x0C:0x01 | in 3 | 多媒体 |
| MI_02 Col04 | 0x01:0x80 | in 3 | 系统键 |
| MI_02 Col05 | 0x01:0x0C | in 2 | 其他 |

关键点：配置通道不是 QMK/VIA 惯用的 0xFF60:0x61 厂商集合，而是报告为 "Generic Desktop / Undefined"（0x01:0x00）的 64 字节双向集合。因此通用工具（VIA/Vial/OpenRGB/OpenMAD 等）按 usage page 过滤时找不到它。

## 2. 官方驱动

- 网页驱动：<https://hub.f.gg/>（标题 "FIERCE GAMING GEAR"），另有 hub.fgg.com.cn、v2-hub.fgg.com.cn 等入口。
- 纯前端 WebHID 应用（Vite/Vue 打包），设备初始化、字段编解码、命令表都在本地 JS 中。
- 反混淆 bundle 后确认，官方设备注册表确有：
  {vendorId:0x373b, productId:0x1064, usage:0x0, usagePage:0x1, custom:{name:"Nano 68", firmwareMark:"Nano68"}}
- 配置类为 _Nano68Profile extends Digital，存档名 arbiter-nano68-profile；属于新的 "Arbiter" 控制器代系，与旧款 MAD60/MAD68 的 "DuckBread" 代系并列。
- 同系列还有 Nano 68 Ultra / Pro / Plus 等 SKU（bundle 中见 0x106B / 0x1100 / 0x110C / 0x10FF 等），协议同族。
- 当前白名单：base 0x1064 为已验证量产型号；Pro（0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143）与 Plus（0x1101）仅为**实验性白名单**，无真机验证、写入前必须备份；Ultra / LL 不在白名单（详见 README / PROJECT）。
- bundle 中每个配置块都有明确的按档偏移常量（见第 8.1 节），官方网页端侧边栏的"配置文件"是 Web 侧管理后把整份配置写入设备。

## 3. 现有开源项目对比

| 项目 | 平台/形态 | 支持的键盘 | 支持 NANO68？ |
|---|---|---|---|
| acciaw/OpenMAD | Windows 原生 (Python) | DuckBread 系：MAD60/68 HE、FIRE68、Z60/Z68、MAG68… | 否（32 字节 VIA + 0x96 通道，无 0x1064） |
| MemoryHazy313/madlions-configurator | Windows 桌面 | MADLIONS 60% HE | 否 |
| shybruh/FightingControlCenter-FCC | Tauri 桌面 | 多品牌 | 否（无 Arbiter 协议） |
| pity-zxcv/device-hub | Windows GPUI 原生 | HTS/SU66/TP55 等 | 否 |
| Diddlik/hallforge | .NET 跨平台 | AKKO MOD007B 等 | 否 |
| sinny999s/mad68-studio | 桌面 | MAD68 HE | 否 |
| kinnnine/MadRaionzu | NW.js 离线存档 | 官方 web 驱动 v1（MAD/FIRE/TITAN） | 否（v1 不含 NANO68） |
| Vey-vy/Madlions-Desktop | Electron 外壳 | 只是加载在线 hub.fgg.com.cn | 本质仍是在线网页，不是离线驱动 |
| suhailhijry/madlions-sdk | C++ 头文件 | 旧款霍尔键盘读数 | 否 |
| joseyp/madlions-hid | Linux udev/诊断 | MAD68 HE (0x105C) | 否（udev 规则可参考） |
| Phoenix6640/MAD60HE-SignalRGB-Support | SignalRGB 插件 | MAD60HE | 否 |

结论：目前没有任何公开项目支持 373B:1064 / NANO68。它们全部针对旧 "DuckBread" 控制器（32 字节、0xFF60:0x61、0x96 厂商子命令），而 NANO68 是新 "Arbiter" 控制器（64 字节、0x01:0x00、0x55/0xAA 帧头 + 校验和 + 小端地址）。

## 4. Arbiter 协议（最终修正版）

### 4.1 传输层

- 配置通道：HID 集合 usage page 0x01 / usage 0x00（接口 MI_01）。
- HID 报文字节数固定为 65：第 1 字节是 report ID 0x00，之后是 64 字节协议 payload。HID 层读到的 buf[0] 恒为 0x00。
- 打开设备后先发 FastCommunicationStart（0x01）进入高速通信，读写结束发 FastCommunicationStop（0x02）。
- 读/写长块时按帧分片：单帧 payload 最多 56 字节（0x38）；键位矩阵等块官方按 55 字节（0x37）分片。
- 多字节整数一律小端。

### 4.2 帧格式

请求（host -> keyboard）：

~~~text
[0]      0x55                     帧头 magic
[1]      命令号
[2]      key / 索引
[3]      checksum
[4]      len
[5]      addr 低字节
[6]      addr 高字节
[7]      保留，0
[8:64]   payload（最多 56 字节）
~~~

应答（keyboard -> host）：

~~~text
[0]      0xAA                     回复标识
[1]      命令号回显
[2]      key 回显
[3]      checksum
[4]      len
[5]      addr 低字节
[6]      addr 高字节
[7]      保留，0
[8:64]   data
~~~

- 校验和：checksum = sum(frame[4:64]) & 0xFF。即从 [4] 到 [63] 共 60 字节求和取低 8 位，包含长度字节、地址字节和 payload；[3] 本身不参与。请求与应答都使用同一规则。
- 地址：[5] 是低字节，[6] 是高字节，请求与应答一致。例如请求帧 55 a0 00 0c 08 00 04 00 表示 len=8、addr=0x0400。
- 应答数据从 [8] 开始，长度为 [4]；读取时还要校验地址回显和长度回显。

校验和实证：真实 GetInfo 应答为

~~~text
aa 03 00 84 16 00 00 00 10 01 41 70 72 20 20 37 20 32 30 32 35 2c ...
~~~

sum(payload[4:64]) & 0xFF = 0x84，等于 [3]；若按早期错误范围 [3:63] 计算则得到 0x08，明显不符。

### 4.3 命令表

| 命令 | 值 | 含义 |
|---|---|---|
| FastCommunicationStart | 0x01 | 进入高速通信（连上先发） |
| FastCommunicationStop | 0x02 | 退出 |
| GetInfo | 0x03 | 设备信息（版本/构建串） |
| GetBase | 0x04 | 配置档索引 / 数量 |
| GetFunc / SetFunc | 0x05 / 0x06 | 全局设置块（灯光、Win 锁、防抖、轮询率…） |
| GetDefaultKeyMatrix | 0x07 | 默认键位矩阵 |
| GetUseKeyMatrix / SetUseKeyMatrix | 0x08 / 0x09 | 当前键位矩阵 |
| GetLedDefine / SetLedDefine | 0x0A / 0x0B | 逐键灯效（自定义 RGB） |
| GetMacro / SetMacro | 0x0C / 0x0D | 宏 |
| GetKeyTriggerTravel / SetKeyTriggerTravel | 0xA0 / 0xA1 | 每键行程 / RT / 死区 |
| GetDskInfo / SetDskInfo | 0xA2 / 0xA3 | 动态键程（DKS） |
| GetMtKeyInfo / SetMtKeyInfo | 0xA4 / 0xA5 | Mod-Tap（MT） |
| GetTglKeyInfo / SetTglKeyInfo | 0xA6 / 0xA7 | Toggle（TGL） |
| StartCalibration / EndCalibration | 0xA8 / 0xA9 | 校准开始/结束（流程曾真机验证；校准数据固件不可读） |
| GetCalibration | 0xAA | 读校准状态（固件未实现，返回未知） |
| FactoryDataReset | 0xEE | 恢复出厂（危险命令；当前工具提供显式入口） |
| GetAppDefine / SetAppDefine | 0xF1 / 0xF2 | 应用层配置块 |

### 4.4 实测帧样本

GetInfo（请求 + 真实应答）：

~~~text
请求: 55 03 00 00 00 00 00 00 00 ...
应答: aa 03 00 84 16 00 00 00 10 01 41 70 72 20 20 37 20 32 30 32 35 2c ...
      data[0]=0x10 data[1]=0x01 -> 版本 "1.10"；data[2:] = "Apr  7 2025,18:22:58"
~~~

GetFunc（addr=0、len=0x38）：

~~~text
请求: 55 05 00 38 38 00 00 00 ...
应答: aa 05 00 f4 38 00 00 00 50 00 aa bb 01 00 00 02 0d 3c 02 00 00 04 72 2e d1 ...
      解码：func[8]=13(涟漪), func[9]=60(亮度), func[10]=2(速度 raw), func[14:17]=72 2e d1
~~~

GetKeyTriggerTravel（addr=0、len=8，键 0）：

~~~text
请求: 55 a0 00 08 08 00 00 00 ...
应答: aa a0 00 f5 08 00 00 00 a4 02 95 00 1d 3c 1d 3c ...
      条目解码：轴体 4、触发行程 1.50mm、按下 RT 0.30mm、抬起 RT 0.30mm
~~~

### 4.5 历史勘误（旧结论已废弃）

早期报告（初版第 4 节）曾画出地址高字节在前的帧图，并把校验和写成 sum(bytes[3..63])。这两条均已被实机和官方代码推翻，旧图不再使用：

1. 地址端序：官方代码对偏移 5 调用 setUint16(addr, true)，bundle 中 true 即 little-endian；实机按 addr=0x0400 写入后请求帧为 55 a0 00 0c 08 00 04 00，[5]=0x00、[6]=0x04。早期按高字节在前写入导致读地址整体错乱，是当时大部分异常现象的来源。
2. 校验和范围：正确范围是 [4:64]（含长度、地址和 payload，共 60 字节），不是 [3:63]。真实 GetInfo 应答 [3]=0x84，按 [4:64] 计算正好 0x84。

## 5. 可行性结论（历史判断）

协议已完全打通：读方向、写方向、块寻址、字段编码均已验证；"自己做一个离线驱动"这一可行性判断后来已成为实现结果。

- 当前实现由 `n68.py`（CLI/协议核心）与 `app/`（PySide6 + QML 图形界面）组成；功能范围、页面与命令以 README.md / PROJECT.md 为准。
- 安全设计沿用：写命令默认 dry-run、写后回读校验、restore-all 自动 pre-restore 备份与逐块校验；恢复出厂有显式入口（执行前备份，危险且不可撤销）；固件刷写（bootloader PID 0x202B）不提供。

## 6. 备选方案

- A. 自研原生离线驱动（已采用）：Python + ctypes 原生 HID，无浏览器、无网络、无管理员权限。
- B. 离线网页壳：把 hub.f.gg 的官方 SPA 打包成本地应用，功能与官方一致但不可定制、体积大。
- C. 分叉现有项目：把 Arbiter 传输层塞进 OpenMAD / FCC，界面现成但集成量大于 A。
- D. 只交协议文档，不做工具。

## 7. 逆向阶段产生的分析材料

- `archive/webdriver/webdriver/`：官方 WebHID bundle 原始文件、反混淆脚本与字符串表。
- `archive/tools/`：逆向阶段的探针、抓包/解码与验证脚本（一次性工具，不参与当前运行）。
- `archive/legacy/`：旧 tkinter GUI 与历史截图。
- `backups/`、`captures/`：各阶段设备状态备份与抓包（本地材料，不入库）。
- 当前代码入口是 `n68.py` 与 `app/`；使用文档见 README，架构/现状见 PROJECT。

## 8. 数据块、每键条目与多配置档

### 8.1 GetBase 与按档寻址

官方 bundle 里的 GetDeviceBase 类（命令 0x04）把应答 payload 的 [8] 读作 configIndex、[9] 读作 configNum。各数据块地址 = configIndex × 每档偏移 + 块内偏移：

| 数据块 | 每档偏移 | 说明 |
|---|---|---|
| func 全局设置 | 0x40 | FunctionVariableAreaOffset |
| travel 每键行程 | 0x400 | KeyTriggerTravelOffset |
| keymap 键位矩阵 | 0x800 | KeyActionsOffset；层内偏移 0x200、每层 0x180 有效 |
| 逐键 RGB | 0x200 | CustomLightingOffset |
| DKS | 0x300 | DynamicStrokeOffset |
| TGL | 0x80 | ToggleSwitchOffset |
| 宏 | 0x800 | MacroListOffset |
| MT | 0x100 | DoubleClickOffset（bundle 常量；块内 32×6=0xC0 被使用） |

实测本机固件不支持设备侧多配置档（GetBase 空、config1 区域全 0）；官方网页侧边栏的"配置文件"是浏览器端存储 + 整份配置写回，不依赖设备内切换命令。多档等价于本地 dump / restore-all 文件。

### 8.2 每键行程条目（8 字节）

travel 块 0x400 字节 = 128 × 8 字节，小端：

| 字节 | 含义 |
|---|---|
| [0] | 低 5 位 = 当前轴体类型；高 3 位 = 出厂轴体类型 |
| [1] | 低 4 位 = 触发类型；高 4 位 = SOCD 优先级 |
| [2:4] | uint16 LE，低 9 位 = 触发行程 raw；毫米 = (raw+1)/100 |
| [4:6] | uint16 LE：低 9 位 = 按下 RT raw；bit9-15 = 按下死区（毫米 = raw/100，无 +1） |
| [6:8] | uint16 LE：低 9 位 = 抬起 RT raw；bit9-15 = 抬起死区（毫米 = raw/100，无 +1） |

- 默认条目 a4 02 95 00 1d 3c 1d 3c：轴体 4、触发行程 1.50mm、按下 RT 0.30mm、按下死区 0.30mm、抬起 RT 0.30mm、抬起死区 0.30mm。
- 触发类型低 4 位（早期逐项对照）：2 = 普通，1 = 连续快速触发。
- SOCD 对的两键会在 [1] 高 4 位写优先级：一键 2、搭档 1。

### 8.3 func 全局设置块（0x38 = 56 字节）

| 偏移 | 字段 | 说明 |
|---|---|---|
| [0:4] | 块头 | 实测 50 00 aa bb，未解码 |
| [4] | 低 4 位 reportRates；高 4 位 tickRate | 轮询率 raw 1=8K / 2=4K / 3=2K / 4=1K；tick 含义未完全解出 |
| [6] | bit0 winLock、bit1 altTabLock、bit2 altF4Lock、bit3 appLock | 功能锁 |
| [7] | bit1 断触优化；bit3 debugMode；高 3 位 antiShakeRating（防抖） | 防抖 raw 0=Low / 1=Middle / 2=High |
| [8] | 主灯模式 | 0-22，255=熄灭 |
| [9] | 亮度 | 0-100 |
| [10] | 速度 raw | 0-4，界面值反向 |
| [11] | direction | 官方 UI 无此选项，含义未知 |
| [12] | 全彩 bit0 | colorMark |
| [13] | monochromaticIndex | 官方 UI 未使用，含义未知；实测设备中可能有非 0 值 |
| [14:17] | 自定义颜色 RGB | 主灯颜色 |
| [24] | 箱灯模式 | 0 波浪 / 1 光谱循环 / 2 常亮 / 3 呼吸 / 4 熄灭 |
| [25] | 箱灯亮度 | 0-100 |
| [26] | 箱灯速度 raw | 0-4，同样反向 |
| [27] | 侧灯全彩 | sidelightColorMark |
| [28] | 侧灯预设颜色索引 | sidelightColorIndex |
| [29:32] | 侧灯 RGB | sidelightColor |

### 8.4 keymap 条目与动作类型

- 每层 0x180 = 384 字节 = 128 键 × 3 字节：[type, code, code1]。
- 4 个编辑层；层内地址 0x200 × layer；每档步长 0x800。
- 普通键：type=0x10，code 为修饰位掩码（bit0 LCtrl … bit7 RWin），code1 为键码。
- 动作类型（官方枚举名，来自 bundle）：

| type | 含义 | type | 含义 |
|---|---|---|---|
| 0x00 | null | 0x70 | 宏 |
| 0x10 | general 普通键 | 0x80 | 键盘滚轮 |
| 0x14 | OKS RT | 0x90 | DKS |
| 0x20 | 鼠标按键 | 0x91 | TGL |
| 0x21 | 滚轮 | 0x92 | MT |
| 0x22 | swing | 0x93 | RS |
| 0x23 | 鼠标 XY | 0x94 | SOCD |
| 0x30 | 多媒体 | 0x95 | OKS |
| 0x40 | 系统键 | 0xF0 | 功能键（FN） |
| 0x50 | 执行程序 | 0xFF | 空 |
| 0x60 | 网页 | | |

## 9. 灯效字段（bundle 审计 + 实机）

### 9.1 主灯模式 func[8]

0 自定义 / 1 光谱循环 / 2 阶梯 / 3 静态 / 4 呼吸 / 5 百花 / 6 波浪 / 7 上下波浪 / 8 喷泉 / 9 银河 / 10 旋转 / 11 潮汐 / 12 海浪 / 13 涟漪 / 14 常亮涟漪 / 15 单点 / 16 宫格 / 17 钢琴 / 18 流光 / 19 落雨 / 20 星光 / 21 烟花 / 22 波带 / 255 熄灭灯效。

不存在 23 号模式；官方界面把 0-22 作为 23 个正常模式，熄灭单独用 255。旧文档把熄灭写成 23 是错的。

### 9.2 主灯参数与行为

- 亮度 func[9]：0-100。
- 速度 func[10]：设备 raw 0-4，官方 UI 的显示值 = 4 - raw；换算百分比 = 100 - 25×raw。因此 raw 2 对应 UI 50%，raw 3 对应 UI 25%。
- direction func[11]：官方 UI 没有这个选项，含义未知，驱动不写。
- monochromaticIndex func[13]：官方 UI 未使用，含义未知，驱动不写。
- 全彩 func[12] bit0：开启时固定颜色不生效，这是官方行为。
- 自定义颜色 func[14:17]：RGB 三字节。
- 逐键 RGB 只在主灯模式为 0（自定义）时生效，其它模式被固件忽略（官方行为）。

### 9.3 箱灯（侧灯）

- func[24] 模式：0 波浪 / 1 光谱循环 / 2 常亮 / 3 呼吸 / 4 熄灭。
- func[25] 亮度 0-100。
- func[26] 速度 raw 0-4，同样反向（显示值 = 4 - raw）。
- func[27] 侧灯全彩开关。
- func[28] 侧灯预设颜色索引。
- func[29:32] 侧灯 RGB。
- 实测：模式=2(常亮)、亮度=40、颜色=#3c7eff 在官方界面与键盘上均生效。

### 9.4 逐键 RGB

- 命令 0x0A / 0x0B；每键 3 字节 RGB；读取 0x180 字节（128 键），每档步长 0x200。
- 只在自定义模式下可见；实机验证：A 红、S 蓝、W/D/方向键白。
- CLI：perkey IDX --color R,G,B --apply；perkey --dump 查看。

## 10. DKS（动态键程）

- 命令 0xA2 / 0xA3；块大小 0x300 = 32 槽位 × 24 字节（0x18）。
- keymap 条目：90 <槽位> 00。
- 每个槽位 24 字节：

| 偏移 | 内容 |
|---|---|
| [0:4] | 4 个深度点：按下① / 按下② / 抬起① / 抬起②，单位 0.1mm |
| [4:9] | 动作 1：3 字节动作 + uint16 LE 的 10 位区间掩码（bit0..bit9） |
| [9:14] | 动作 2：同上 |
| [14:19] | 动作 3：同上 |
| [19:24] | 动作 4：同上 |

- 官方默认深度：10 / 35 / 35 / 10 -> 1.00 / 3.50 / 3.50 / 1.00 mm。
- 区间轴：4 个深度点把行程轴等距划分为区间，bit0 / 3 / 6 / 9 分别对应第 1 / 2 / 3 / 4 个深度点，中间 bit 为 1/3 细分。
- 官方标准掩码：0x0003 / 0x0018 / 0x00C0 / 0x0200，每个动作占据从自己那个深度点到下一点之前的区间。
- 掩码全 0 = 没有任何触发区间 = 该键完全失灵。这就是官方 App 新建 DKS 后必须手动拖红条才能使用的原因。
- 实测行为（标准掩码 + 默认深度）：按下 -> 动作 1，按到底 -> 动作 2，抬起一点 -> 动作 3，完全松开 -> 动作 4。

官方标准模板（Q/W/E/R，默认深度）：

~~~text
深度:            0a 23 23 0a
动作1 Q + 掩码:  10 00 14 | 03 00   (0x0003)
动作2 W + 掩码:  10 00 1a | 18 00   (0x0018)
动作3 E + 掩码:  10 00 08 | c0 00   (0x00C0)
动作4 R + 掩码:  10 00 15 | 00 02   (0x0200)
完整 24 字节:    0a 23 23 0a 10 00 14 03 00 10 00 1a 18 00 10 00 08 c0 00 10 00 15 00 02
~~~

- bind-dks 新建槽位时使用上述官方标准掩码和默认深度，生成的 DKS 与官方手动拖好红条后等效。
- 修改已有 DKS 槽位时，驱动保留原槽位的掩码和其余字节，只替换深度和 4 个动作；因此不会破坏 App 里设置过的自定义红条。
- --depths 可自定义 4 个深度（单位 mm，严格校验 0-25.5mm，超范围报错）；--masks 可自定义 4 个 10 位区间掩码。
- 官方 App 页面显示高级键上限 32（已用/上限如 4/32）。

## 11. 轴体（开关型号）

travel 条目 byte0 低 5 位 = 当前轴体类型，高 3 位 = 出厂轴体类型。bundle 审计得到的官方枚举：

| 值 | 型号 | 值 | 型号 |
|---|---|---|---|
| 1 | 磁白轴 | 8 | 禾金磁王轴 |
| 2 | 磁玉轴 | 9 | 磁玉电竞Pro轴 |
| 3 | 万磁轴 | 10 | 万磁Gaming |
| 4 | 封底磁银轴 | 11 | 万磁王轴 |
| 5 | 磁玉轴Pro | 12 | 磁神轴 |
| 6 | 磁皇轴 | 13 | 幻神轴 |
| 7 | 天王轴 | 14 | 极光磁轴 |

- NANO68 机型把枚举 4 显示为"封底磁银轴"、把 6 显示为"磁皇轴"。
- NANO68 界面可选值：2 / 4 / 6 / 7 / 9 / 10 / 11 / 14。
- 修改：set-shaft IDX 型号名或数字 --apply。
- 改轴体后建议重新校准；驱动提供 cal start/finish/status，流程与官方一致（校准数据固件不可读）。

## 12. FN 功能键

编码：keymap 条目 [0xF0, code, code1]。0xFE / 0xFF 的 code1 = 目标层号（0-3）。

| code | 功能 | code | 功能 |
|---|---|---|---|
| 0x02 | 锁定 Win 键 | 0x2E | 灯效模式+ |
| 0x03 | 交换 WASD | 0x2F | 灯效模式- |
| 0x04 | 切换 Win 模式 | 0x30 | 灯效模式循环 |
| 0x05 | 切换 Mac 模式 | 0x32 | 亮度+ |
| 0x06 | Win/Mac 切换 | 0x33 | 亮度- |
| 0x08 | 长按恢复出厂 | 0x35 | 关背光 |
| 0x10 | 侧灯亮度+ | 0x36 | 灯效速度+ |
| 0x11 | 侧灯亮度- | 0x37 | 灯效速度- |
| 0x12 | 侧灯速度+ | 0x3C | 色相+ |
| 0x13 | 侧灯速度- | 0x3D | 色相- |
| 0x14 | 侧灯模式+ | 0xA0 | 切换 6 键无冲 |
| 0x15 | 侧灯模式- | 0xA1 | 特殊组合键（EDGE60） |
| 0x16 | 侧灯颜色+ | 0xFE | 切层（点按） |
| 0x17 | 侧灯颜色- | 0xFF | FN 层（按住） |

- 0x08 = 长按恢复出厂，CLI 必须加 --force 才允许写。
- 0xFE / 0xFF 通过 --code1 指定目标层。
- bind-fn 支持直接写中文名（如 亮度+、灯效模式循环、切层、FN层(按住)、锁Win、无冲、恢复出厂 等），也支持十进制数字（如 8）；命令不解析十六进制写法；默认层 1。

## 13. 鼠标键与媒体键

### 13.1 鼠标键

keymap 条目为 [0x20, code, button]：

| 按键 | code | button |
|---|---|---|
| 左键 left | 0x01 | 0 |
| 右键 right | 0x02 | 2 |
| 中键 middle | 0x04 | 1 |
| 后退 back | 0x08 | 3 |
| 前进 forward | 0x10 | 4 |

code 是按键位掩码，button 是按钮序号。旧文档曾把编码写成 [0x20, bit, 0]，已废弃。

### 13.2 媒体键

keymap 条目为 [0x30, usage 低字节, usage 高字节]，usage 为 16 位小端。官方 20 个 usage（已核对）：

| 名称 | usage | 名称 | usage |
|---|---|---|---|
| 亮度+ brightness_up | 0x6F | 邮件 mail | 0x18A |
| 亮度- brightness_down | 0x70 | 主页 home | 0x223 |
| 播放器 media_player | 0x183 | 搜索 search | 0x221 |
| 停止播放 stop | 0xB7 | 刷新 refresh | 0x227 |
| 播放/暂停 play_pause | 0xCD | 收藏夹 favorite | 0x22A |
| 上一首 prev | 0xB6 | 网页停止 web_stop | 0x226 |
| 下一首 next | 0xB5 | 网页前进 web_forward | 0x225 |
| 静音 mute | 0xE2 | 网页后退 web_back | 0x224 |
| 音量- vol_down | 0xEA | 计算器 calculator | 0x192 |
| 音量+ vol_up | 0xE9 | 我的电脑 my_computer | 0x194 |

## 14. 宏

- 命令 0x0C / 0x0D；宏区 0x400 字节，按档步长 0x800。
- 0x00-0x13：10 个 uint16 LE，M1-M10 的起始偏移。
- 0x14-0x15：第 11 个 uint16 LE，数据结束指针。
- 0x40 起为步骤数据；每个宏长度 = 4 × 步数，没有额外的对齐或补位。
- 每步固定 4 字节：[delay u16 LE][flags][keycode]。
- flags：bit7 end（最后一步）、bit6 keyStatus（1=按下，0=抬起）、bit0-4 type（普通键 type=2；修饰键 keycode 0xE0-0xE7 时 type=1）。
- 因此：按下 = 0x42、抬起 = 0x02、最后一步抬起 = 0x82；修饰键对应 0x41 / 0x01 / 0x81。
- keymap 绑定条目：[0x70, 宏序号 0-9, 0x00]。
- 官方 UI 的宏步骤只有"按下 / 抬起 / 持续时间"语义，没有 tap 或延迟步骤类型；CLI 只接受 down:KEY:ms 与 up:KEY:ms，可用 down+up 近似 tap。

示例（M1：按下 A 延迟 49ms、抬起 A 延迟 1150ms、按下 B 延迟 61ms、抬起 B 延迟 978ms）：

~~~text
31 00 42 04    延迟 0x0031=49ms, 0x42=按下普通键, 0x04=A
7e 04 02 04    延迟 0x047e=1150ms, 0x02=抬起, 0x04=A
3d 00 42 05    延迟 61ms, 0x42=按下, 0x05=B
d2 03 82 05    延迟 0x03d2=978ms, 0x82=最后一步抬起, 0x05=B
~~~

历史勘误：早期文档曾写"每个宏按 8 字节对齐"，该结论错误。bundle 与实测均表明偏移就是前一个宏的长度累加，没有对齐与补位。

## 15. 高级键（SOCD / RS / OKS / TGL / MT）

数据块与槽位：

| 类型 | 块大小 | 槽位大小 | 槽位数 |
|---|---|---|---|
| DKS | 0x300 | 0x18 | 32 |
| MT | 0xC0 | 6 | 32 |
| TGL | 0x60 | 3 | 32 |

keymap 条目（3 字节）与数据块：

| 类型 | keymap 条目 | 数据块/额外写入 |
|---|---|---|
| SOCD | 94 <MT槽位> <搭档键序号> | 两个 MT 槽位交叉动作；travel[byte1] 高 4 位写优先级 2 / 1 |
| RS | 93 <MT槽位> <搭档键序号> | 两个 MT 槽位交叉动作，无 travel 优先级 |
| OKS | 95 <MT槽位> <搭档键序号> | 同上 |
| TGL | 91 <槽位> 00 | TGL 块中 3 字节动作 |
| MT | 92 <槽位> <按住时间> | MT 块中 6 字节：tap 3 字节 + hold 3 字节 |

- 3 字节动作：type=0x10 时为 [0x10, 修饰位, 键码]。
- SOCD/RS/OKS 是双向绑定：两个键的 keymap 条目互指对方矩阵序号，并占用两个 MT 槽位保存交叉动作（槽位 1 = 动作A+动作D，槽位 2 = 动作D+动作A）。
- 官方绑定时会同时写 travel 的 SOCD 优先级；行为模式就是 travel byte1 高 4 位（socdPriority）：官方代码 _f7e3ab 重映射 LastWin(0/0)、OwnWin(1/2)、BondWin(2/1)、Nature(3/3)；已真机验证（官方界面显示抵消模式）；RS/OKS 无模式 UI。
- unbind 会释放该键占用的 DKS/MT/TGL 槽位，并清理搭档键的交叉状态与 SOCD 优先级。
- 每个类型最多 32 个槽位；官方 App 页面也显示高级键上限 32。

## 16. 实现状态与安全边界（摘要）

### 16.1 实现状态入口

本报告不再维护命令/页面逐项状态表（旧表已过时）。当前 CLI 子命令、GUI 页面、CanonicalState/QML 架构与测试事实以 **README.md / PROJECT.md** 为准：GUI 为 PySide6 + QML（24 个 QML 文件；10 个配置页面 + Main + DeviceLanding canonical-only；CanonicalState 含 lazy macros 段，能力来源为 model-aware 静态 profile/source、非设备上报；async read 切片：selectDeviceAsync/refreshAsync 复用单 QThread 做只读状态读取（完成前 immediate 清 busy 再发完成信号，修复首次进入配置页的残留遮罩；回归 async device switch clears busy before completion signal；高级键首开 orphanReport 只读检查通过 _quiet_io 静默，不触发「正在与设备通讯」遮罩，仍正常读/失败返回）；lighting 异步写切片：applyLightAsync/applyLightRequested 复用同一 worker 做校验/apply/回读；remap 异步写切片：setKeyAsync/resetKeyAsync/remapRequested 复用同一 worker 做校验/写键/回读；macro 异步写切片：writeMacroAsync/macroWriteRequested 复用同一 worker 做读宏区/合并/写/回读；advanced bind 异步写切片：bind*Async/advancedBindRequested 复用同一 worker 做高级键五类绑定/回读；perkey RGB 异步写切片：setPerkeyManyAsync/perkeyManyRequested 复用同一 worker 做逐键 RGB 写/回读；fill/clear 批量异步：fillPerkeyAsync/fillPerkeyRequested 复用同一 worker 做全盘写入/回读；travel/perf 批量异步：travelBatchRequested 复用同一 worker 做行程/性能批量写/回读；完整备份/还原：v1.116.0 的 ConfigPage 卡片已在 v1.116.1 删除（与本地配置重复），本地配置导入/导出/应用覆盖完整 dump（应用即 restore），后端 backupAsync/restoreAsync 保留但无 QML 入口）；打包：已用 Nuitka 4.4/Python 3.14/PySide6 6.12 重新构建 standalone + portable zip（已验证）；v1.116.3 改 Popen，v1.0.0 用 `_restart_executable()`（GetModuleFileNameW/applicationFilePath/argv0）解析真实 exe 后 Popen；Inno Setup 6.7.3 安装包已验证（当前用户/所有用户、静默安装卸载、运行中卸载检测、配置删除询问默认保留、按钮布局；向导简中+English；安装包未签名）；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.0 tag）；CI 当前通过，CD 仅 v* tag 构建并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新未做。离线测试 450 项（v1.0.0 收尾：4 项动态 async 行为测试 + async read busy 回归 + async failure busy 回归（5 个写接口非法参数→worker 失败/busy 释放/无 long-op 残留）；applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished））、i18n 17 项、visual 44 图 / 14 组亮暗对均通过（自定义 check，非 pytest）。

### 16.2 安全设计（当前仍有效）

- 所有写命令默认 dry-run，只有 --apply 才写设备；restore / restore-all / factory-reset 同样如此。
- 所有写命令写入后自动读回校验并打印 RESULT；高级键绑定失败自动回滚。
- restore 只写 travel 块，要求备份中的 travel 块正好 0x400 字节。
- restore-all：交互输入 yes（--yes 跳过）；写入前自动把当前状态保存为 pre-restore-<时间戳>.json；写入后重连并逐块回读；func 最后写（改轮询率会触发 USB 重枚举）。
- dump 是只读操作；GUI 的完整 dump 导入/导出/应用由**本地配置**覆盖（应用即 restore(path)，保留 pre-restore/重连/校验/回滚）；v1.116.0 的 ConfigPage 完整备份/还原卡片已在 v1.116.1 删除（重复入口）；后端 backupAsync/restoreAsync 保留给测试/未来但无 QML 入口；同步 CLI/测试路径仍保留。
- 恢复出厂：CLI/GUI 均有显式入口（默认 dry-run / 两步确认），执行前自动完整备份；会清空全部配置并可能清除校准数据，不可撤销。
- 固件刷写（bootloader PID 0x202B）不提供，也不进入 bootloader。
- HID 读是独占的：同一时间只允许一个持有该键盘的进程；官方网页驱动/其它 HID 工具不经过 LibreLions 的按设备锁，无法自动检测。

### 16.3 当前设备状态（安全）

2026-11-27 经用户授权执行过一次恢复出厂，设备配置为出厂默认；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68；UI 全绿/保存成功/背光恢复；cal status --seconds 30 采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；关闭 GUI 后 selftest 0 QML warning；指纹当时为 8091c5c8…b50b7c；用户随后删除后续真机测试残留 MT A/B（已核对出厂基线 MT 块均为全 0，非用户配置），删除后 MT/DKS/TGL 全 0、无 orphan，当前基线 `backups/BASELINE-CURRENT-20261129.json`、指纹 5f43e0c7…9db65；旧 8091 基线含该残留 MT，仅作历史/对照。）；校准数据仍不可读取/备份/枚举，14 键采样非逐键证明，Pro/Plus/双设备未验证。完整备份与基线见 HANDOFF §3；**未经用户同意不要 restore 旧备份**。GUI 页面清单与实现细节见 PROJECT/README，本报告不再复述。

## 17. 已验证事实与未解项

### 17.1 已验证的端到端事实

- 用本驱动把 Q 键设为 2.00mm，官方网页驱动刷新后显示 2.00。
- 官方驱动设置的 A 键 3.50mm，本驱动读出 3.50（key index 9，keycode 0x04）。
- 亮度 80 -> 30 写入后读回一致。
- 主灯模式逐项对照与官方界面一致；箱灯模式/亮度/颜色在官方界面与键盘上均生效。
- 轴体类型切换后官方界面显示对应型号。
- DKS 使用官方标准掩码 + 默认深度时，实测行为与官方手动配置一致：按下动作1、到底动作2、抬起动作3、完全松开动作4。
- 宏写入后读回与官方步骤语义一致。
- 8K / 4K / 2K / 1K 轮询率已实测；Low / Middle / High 防抖均已实测。
- 校准（0xA8/0xA9）在复位前真机验证通过；固件刷写（bootloader PID 0x202B）全程未触碰。2026-11-27 经用户授权执行过一次恢复出厂（0xEE），当前设备配置为出厂默认；2026-11-29 复位后再次完成一次完整校准（UI 全绿/保存成功/背光恢复；采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；selftest 0 QML warning；指纹当时为 8091c5c8…b50b7c；用户随后删除后续真机测试残留 MT A/B（已核对出厂基线 MT 块均为全 0，非用户配置），删除后 MT/DKS/TGL 全 0、无 orphan，当前基线 `backups/BASELINE-CURRENT-20261129.json`、指纹 5f43e0c7…9db65；旧 8091 基线含该残留 MT，仅作历史/对照。）；校准数据仍不可读/备份/枚举，仅本机 base NANO68，不代表 Pro/Plus/双设备。完整备份/基线见 HANDOFF §3，未经用户同意不要 restore。

### 17.2 未解 / 不确定

- calibraCntMax 单位：bundle 中 Amber=180 与实测行程 376 的换算关系未解（不影响使用）。
- StartCalibration 0xA8 是否有应答：抓包未捕获（官方代码 await，驱动按无应答处理）。
- 校准数据格式：固件不实现 GetCalibration（0xAA 返回未知），无法导出/备份。
- func[4] 高 4 位 tickRate 的物理含义尚未完全确认。

以下早期未解项已收尾：1K/High 已实测；DKS 自定义红条掩码已解出并支持 --masks；direction / monochromaticIndex 在本机型无效果；设备侧多配置档已确认不支持；SOCD 四种模式已解出并真机验证。

## 18. 校准（轴体校准）逆向记录

### 18.1 页面实现定位

- NANO68（PID 0x1064）在设备表中 `meta.component = "fire-keyboard"` → 校准页是 `ConfigPage-W6m-4pvW.js`，控制器 `_Fire`。
- 另一条产品线（bit-keyboard / `ConfigPage-RFOXBY67.js`）才有 VIA 风格 `Calibration2` 轮询缓冲（customId=0x96、子字段 0x18/0x19/0x1b/0x1c/0x1f），**不适用于 NANO68**，不要混淆。

### 18.2 开关与命令（代码证据）

- 开关 onChange：克隆 func 区 → `debugMode = 值`；`brightness = 值 ? 0 : 100` → `controller.setFunctionVariableArea()`。
  - 即一次 `0x06 SetFunc` 整块写，地址 `configIndex*0x40`（本机 configIndex=0 → addr 0，len 0x38）。
  - 卸载页面时 `_0x442778(false,true)`（恢复进入页面时的亮度）+ `stopCalibration()`。
- 开始/结束按钮：`controller.startCalibration()` / `stopCalibration()`；
  - 发送帧：`55 A8 00 00 00 00 00 00...` / `55 A9 00 00 00 00 00 00...`（len=0、addr=0、payload 全 0，checksum=0）。
  - 中间**没有轮询**：该 chunk 内无 setInterval；数据靠全局事件 `debug-reporting`（DebugInfo）。
- `0xA9` 在抓包中收到应答（captures/sniff-cal.log:247990.9）；`0xA8` 无应答记录（App 代码仍 `await transferForResult`），保留为未确认。

### 18.3 实时报告 0xA0（DebugInfo）

- 主包 `HidDevice.handleInputReport`：报告第 0 字节 == `DebugId(0xA0)` → `dispatchEvent("debug-reporting", DebugInfo)`。
- 页面把 `keyInfo.toString()` 映射到矩阵位置，更新 `tripAnimation = {max: shaftTable[shaftType].calibraCntMax, value: mm, calibraCnt}`。
- 渲染（共用键盘组件）：`calibraCnt==0xFF` → 绿色底；棕色条 `height = value/max*100%`。
- 字段布局（实测 + bundle 一致）：[0]=0xA0、[1:4]=keyInfo、[4:6]=ADC u16BE、[6:8]=mm(u16BE,0.01mm)、[8][9]未用、[10]=calibraCnt。
  - 实测：ADC 0~1600，mm 0~376（3.76mm），已校准键 calibraCnt=0xFF。
- `calibraCntMax` 表（bundle）：White 200 / Jade 167 / Magneto 167 / **Amber 180** / JadePro 160 / Leviathan~Aurora 167。与实测 376 单位不一致，未解（记为待确认）。

### 18.4 GetCalibration(0xAA) —— 存在但固件未实现

- bundle：`Calibration.get(addr,len=0x38)` 逐块读取；唯一调用者 `Fire.getCalibration()` 读 0x200 字节（10 块），按 128×float32 LE 解析——但**结果无返回、无 UI 使用**（死代码）。
- 实测：任意 addr/len 请求返回 ASCII `"unknw"`（len=4 直接不应答）→ 固件 1.10 不支持读取校准数据。
- 结论：**校准数据不可导出/备份**；写入只能由设备在 `0xA9` 时内部完成，协议层无写校准命令。

### 18.5 真机校准过程（复位前本机实测）

1. `cal start --apply`：存 `pre-cal-*.json` → debugMode=1、亮度0 → 0xA8
2. 逐键按到底并保持约1秒，重复2~3轮；LED 反馈：红=未到位、黄=到位一次、熄灭=完成；期间输入屏蔽
3. `cal finish --apply`：0xA9（应答）→ debugMode=0、亮度恢复 60
4. `cal status --seconds 90`：61 键有实时数据，全部 `calibraCnt=0xFF`；手感正常，打字正常

### 18.6 未解项

- `calibraCntMax` 的物理单位与实测 mm(376) 的换算关系
- 0xA8 是否有应答（抓包未见）
- 校准数据在固件内的存储布局（0xAA 不可用，无法只读验证）

## 19. 当前版本与实现状态

历史逐版本更新摘要已删除；当前版本、提交与实现状态以 `git log`、README.md、PROJECT.md 为准（本文是历史逆向记录，不再维护 changelog）。
