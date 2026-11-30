# LibreLions — NANO68 本地驱动（第三方，离线）

美加狮 MADLIONS NANO68（USB `373B:1064`）的非官方本地配置工具：命令行 `n68.py` + 图形界面 `app/`（PySide6 + HuskarUI/QML，Ant Design 风格）。本地运行、不需要联网、不需要管理员权限。

- **非官方声明**：本项目为第三方开源工具，与美加狮（Madlions）无任何关联，未获厂商授权、赞助或背书；产品名称、型号与商标仅用于说明兼容性。
- **协议来源**：由官方网页驱动（WebHID）的 bundle 逆向，并用实体键盘逐项验证；完整逆向记录、帧样本与历史勘误见 [REPORT.md](REPORT.md)。
- **当前版本**：v1.116.4（2026-11-29）。
- **实测设备**：本项目只验证过一台 NANO68 基础型号——固件 1.10，构建串 `Apr  7 2025,18:22:58`。
- **文档导航**：[PROJECT.md](PROJECT.md)（工程与架构）· [HANDOFF.md](HANDOFF.md)（交接与当前设备状态）· [AUDIT.md](AUDIT.md)（审计）· [ROADMAP.md](ROADMAP.md)（路线）· [REPORT.md](REPORT.md)（逆向记录）· [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)（多设备/HAL，实验性）。

> 本文件只描述当前代码状态。旧文档中已废弃的说法（如地址字节序、灯效编号、宏对齐、多配置档实现等）一律以当前代码与本文件为准。

## 许可证

- 代码：Apache License 2.0，见 [LICENSE](LICENSE)。
- 文档：CC BY 4.0，见 `docs/LICENSE-CC-BY-4.0.txt`。
- 第三方组件：见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `licenses/`。PySide6 / Qt for Python 为 LGPL-3.0（PySide6 自身提供 LGPL-3.0 / GPL-2.0 / GPL-3.0 三种开源许可选项，本项目选择 **LGPL-3.0** 并按动态链接使用；Qt 库同样按 LGPL-3.0 使用）；PyHuskarUI 为 Apache-2.0；HuskarUI 为 MIT；loguru 为 MIT；colorama 为 BSD-3-Clause；win32-setctime 为 MIT；Python 标准库为 PSF License。
- 应用内「软件设置 → 关于 LibreLions → 开源许可声明」离线展示上述许可证全文；二进制分发要求见 §12。
- `assets/nano68-product.png` 为项目所有者提供的 ChatGPT 生成产品示意图，作为首页设备卡片图随项目/打包产物分发；无厂商官方版权或背书（说明见 `assets/README.md`）；旧本地 `nano68-official.webp` 已归档、不再使用、不随包分发。

## 1. 环境与准备

- **系统**：Windows 10/11（当前仅支持 Windows：使用 Win32 HID、Windows 命名互斥锁与 `%LOCALAPPDATA%`）。
- **Python**：3.10+。
- **CLI**：`n68.py` 只用 Python 标准库，无需安装依赖。
- **GUI**：PySide6 6.11+（Qt for Python）+ PyHuskarUI/QML。首次运行双击 `install.bat` 安装依赖（或执行 `pip install -r requirements.txt`）；启动双击 `start.bat`，或执行 `python run_app.py`。
- **连接**：键盘用原装 USB 线直连，尽量不经 Hub；同一时间只允许一个驱动进程操作键盘（见 §2）。
- **日志**：loguru 写到 `%LOCALAPPDATA%\LibreLions\logs\librelions.log`（1MB 轮转、保留 3 份；只保存在本机，不上传）。
- **界面语言**：简体中文（默认）/ English。设置页切换语言会保存 `uiLanguage` 并**立即自动重启到主页**（不保留当前页；自动拉起失败时保留当前进程并提示手动重启）。Nuitka 打包版切换语言自动重启修复分两步：v1.116.2 加 `_is_frozen_runtime()` 识别 sys.frozen / `__compiled__`；v1.116.3 修复 Nuitka 打包分支 `QProcess.startDetached` 返回 False，改用 `subprocess.Popen([sys.executable], cwd=exe 目录, creationflags=DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP, stdin/stdout/stderr=DEVNULL)` 并记录 pid/program/cwd；源码运行仍走 QProcess。v1.116.3 的 `subprocess.Popen([sys.executable])` 在 Nuitka 下仍可能 FileNotFoundError WinError 2（sys.executable 不一定是用户双击的 LibreLions.exe）；v1.116.4 新增 `_restart_executable()`：Windows 优先 `GetModuleFileNameW(None)` 取当前真实 exe，回退 `QCoreApplication.applicationFilePath()` → `sys.argv[0]` → `sys.executable`；Popen 使用真实 exe，workdir=其目录，启动日志记录 restart executable 与 restart target program/cwd。第二实例原生 MessageBoxW 提示保留。CLI 仍为中文；backend 日志、非主 UI 兜底文案与动态数量文案仍为中文/简化形式。
- **自测与截图**（当前全部通过；均为自定义 check，不是 pytest）：
  - `python tests/run_tests.py`：**450** 项离线检查（无需设备；覆盖多设备/HAL/锁/UID/选择、功能抽象、CanonicalState/QML canonical-only、静态守卫、CanonicalState lazy macros、model-aware 能力来源、QML Remap/Advanced 重进 reset、async bridge contract（select/refresh/applyLightAsync/setKeyAsync/resetKeyAsync/writeMacroAsync/bind*Async/setPerkeyManyAsync/fillPerkeyAsync/travel 7 个 *Async/backupAsync/restoreAsync）、async device switch clears busy before completion signal、async failure busy 回归（5 个写接口非法参数→worker 失败/busy 释放）、7 文档版本/链接守卫；QML 行为覆盖仍有限）。
  - `python tests/i18n_check.py`：**17** 项 i18n 检查（语言隔离、翻译完整性、qsTr 覆盖、同语言 no-op、切换保留配色）。
  - `python tests/visual_check.py`：**44** 张截图 / **14** 组亮暗对的结构 smoke（尺寸、非空白、亮暗差异；不是像素级 golden）。
  - `python -m app --selftest`：单真机自检（重生成 `docs/ui-main.png`；0 QML warning）。
  - `python -m app --shots` / `python -m app --shots-dark`：批量生成 14 页浅色 / 暗色截图（0 QML warning）。
  - `python tools/build_i18n.py`：提取并编译翻译（`--extract` / `--compile`）。
  - `python tools/real_device_guard.py`：只读真机状态守卫（打开设备→只读 dump→校验 baseline/指纹、MT/DKS/TGL used、orphan、monitor/calibrating；默认要求高级槽位全 0、不写设备；`--baseline`/`--expect-fingerprint`/`--allow-advanced-slots`；当前 PASS）。
- 截图位于 `docs/ui-*.png`（共 44 张，含 14 组亮暗对与状态/证据图）。

## 2. 安全模型（先读这一节）

1. **默认 dry-run**：所有写命令只打印将要写入的内容，不碰设备；必须显式加 `--apply` 才真正写入。`restore` / `restore-all` 同样遵守。
2. **写入后回读校验**：打印 `RESULT: OK` 或 `RESULT: MISMATCH`；出现 MISMATCH 时不要假定写入成功。
3. **写前备份**：任何写入前先做完整备份：

   ```bash
   python n68.py dump --out backup.json
   ```

4. **restore 只还原行程块**（travel，0x400 = 1024 字节），不碰键位、灯效、高级键和宏；备份文件里的 travel 块长度不是 0x400 时会拒绝执行。
5. **restore-all 全量还原**：默认要求交互输入 `yes`，加 `--yes` / `-y` 可跳过；写入前自动把设备当前状态保存到 `%LOCALAPPDATA%\LibreLions\pre-restore\`（只保留最近 10 份）；写入后重新连接设备并逐块回读校验；func 块**最后写**（修改轮询率会触发 USB 重枚举，写到一半断开属正常，CLI 会自动重试重连）。
6. **恢复出厂设置**：CLI `python n68.py factory-reset`（默认 dry-run，加 `--apply` 才发送 0xEE）与 GUI 配置页「恢复出厂设置」（两步确认、固定红色强调）都会在发送前自动保存完整配置备份。恢复出厂会清空键位、灯效、宏、性能、高级键等全部配置，并**可能清除校准数据**（固件不可读/不可备份），操作不可撤销。
7. **不提供固件刷写**：不进入 bootloader（PID 0x202B），也不提供固件升级。FN 功能码 0x08「长按恢复出厂」只是一个可绑定的功能键（CLI 需 `--force`、GUI 需危险绑定确认），与整机恢复出厂命令不是一回事。
8. **单进程与设备锁**：同一时间只允许一个驱动进程操作键盘。GUI 有单实例锁（重复启动直接拒绝；Windows 下第二实例用原生 MessageBoxW 提示「LibreLions 已经在运行 / 请先关闭现有窗口」，打包版无控制台也可见，源码运行同样生效。）；CLI/GUI 之间还有**按物理设备**区分的 Windows 命名互斥锁（serial 优先，无 serial 用 path hash）：不同键盘可并行，同一把键盘串行。CLI 默认等待 4s 后报「设备正被另一个 LibreLions 进程占用」，GUI 为尽快失败把等待设为 1.0s。官方网页驱动与其它 HID 工具不经过该锁、无法自动检测，仍可能抢占设备，请手动关闭。
9. **校准数据不可读/不可备份**：改轴体后请重新校准（见 §6.10）。

### 当前设备状态（2026-11-27 起，重要）

- 2026-11-27 经用户明确授权执行过一次恢复出厂设置；**设备当前配置为出厂默认**（键位、灯效、宏、性能、高级键均已重置）。2026-11-29 经用户明确同意并辅助完成一次完整校准：UI 所有键变绿、保存成功，保存后背光/实时上报恢复正常；校准后 `cal status --seconds 30` 采样 14 个键（A/D/F/S/Q/W/Z/I/L/O/U/1/ENTER/SCOLON）全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；随后关闭 GUI 跑 `--selftest` 成功、0 QML warning。用户随后发现并手动删除了旧基线中残留的 MT A/B 绑定（旧 `nano68-write-rollback-base.json` 的 MT 块本身非零，属更早真机测试残留、非新设置；已核对 `BASELINE-FACTORY`/`FULL-BACKUP7` 及 `FULL-BACKUP6`/`FACTORY before` 的 MT 块均为全 0，故该 MT A/B 是后续真机测试残留，不是用户配置。）；删除后 MT/DKS/TGL used 全 0、orphanReport 空、keymap advanced types 0、无失败，校准状态不受影响；此前已由用户完成重启/拔插持久性验证（通过），配置在断电/重连后保持。**只读真机状态守卫** `python tools/real_device_guard.py`（119 行）：打开设备→只读 dump→校验 baseline/指纹、MT/DKS/TGL used、orphan、monitor/calibrating；默认要求高级槽位全 0、不写设备，可 `--baseline`/`--expect-fingerprint`/`--allow-advanced-slots`；刚运行 PASS（当前基线 `5f43e0c7…9db65`、MT/DKS/TGL 0、orphan 0、monitor off）。新整机 dump 已保存到本地 `backups/BASELINE-CURRENT-20261129.json`（本地材料、不入库），当前整机指纹为 **5f43e0c7…9db65**；亮度 60、固件 1.10、实时上报关闭。旧 `8091c5c8…b50b7c` 是删除残留 MT 前状态（含残留 MT），仅作历史/对照，不再是当前基线。校准数据不在 dump，指纹变化来自删除残留 MT，不是校准。校准数据仍不可读取/备份/枚举；14 键采样不等于逐键证明所有键，但用户确认所有键完成且保存成功；完整校准只在本机 base NANO68 完成，不代表 Pro/Plus 或双设备。
- 复位前完整备份 `backups/FACTORY-TEST-before-20261127-202317.json`、复位后历史基准 `backups/BASELINE-FACTORY.json`、当前基准 `backups/BASELINE-CURRENT-20261129.json`（本地、不入库）、配置指纹与校准验证方法等完整清单见 **[HANDOFF.md](HANDOFF.md) 的「当前设备状态与安全警告（重要）」一节（§3）**。这些是本机安全材料，已被 `.gitignore` 排除、不入库。
- **未经用户明确同意，不要 restore 上述备份，也不要覆盖当前设备配置。** 是否恢复旧配置、是否需要重新校准由用户决定。

## 3. 快速开始

```bash
python n68.py info                      # 版本、固件构建时间、GetBase 原始应答
python n68.py dump --out backup.json    # 全量备份（改任何东西前先做）
python n68.py keys                      # 逐键：行程 / 按下RT / 抬起RT / 键名
python n68.py set 9 --actuation 2.00 --apply
python n68.py light --brightness 50 --apply
python n68.py restore backup.json --apply            # 只还原行程块
python n68.py restore-all backup.json --apply --yes  # 全量还原（自动备份 + 逐块校验）
```

GUI：首次双击 `install.bat` 安装依赖，之后双击 `start.bat`（或 `python run_app.py`）启动。

## 4. 命令一览

以下命令均通过 **`python n68.py <子命令>`** 调用。IDX 是矩阵序号（用 `keys` 或 `map` 查看）；KEY 支持 `A`、`SPACE`、`LCTRL`、`0x04` 等写法（官方 KC_* 枚举，不区分大小写）；KEY 里的裸数字表示数字键（0-9 → KC_0..KC_9），原始键码请用 0x 前缀；层号为 0-3。

| 命令 | 作用 |
|---|---|
| info | 读固件版本、构建串与 GetBase 原始应答 |
| dump [--out FILE] | 全量只读备份（设置、行程、4 层键位、高级键、逐键灯效、宏、应用块） |
| keys | 逐键显示行程、按下 RT、抬起 RT、键名 |
| set IDX [--actuation mm] [--press-rt mm] [--release-rt mm] [--press-deadzone mm] [--release-deadzone mm] [--apply] | 修改单键行程/RT/死区 |
| perkey IDX --color R,G,B [--apply] / perkey --dump | 逐键 RGB（仅自定义灯效模式生效） |
| flags [--bottom-optimize on/off] [--full-color on/off] [--apply] | 断触优化 / 全彩开关 |
| set-shaft IDX NAME/NUM [--apply] | 修改单键轴体型号 |
| light [--mode N] [--brightness 0-100] [--speed 0-4] [--color R,G,B] [--sidelight-mode N] [--sidelight-brightness 0-100] [--sidelight-speed 0-4] [--sidelight-color R,G,B] [--apply] | 主灯 / 箱灯 |
| perf [--rate 8K/4K/2K/1K] [--debounce Low/Middle/High] [--tick N] [--apply] | 轮询率 / 防抖 / tick 字段 |
| adv | 读 DKS、MT、TGL 块并解码 |
| map [--layer 0-3] | 显示键位表 |
| remap IDX KEY [--layer L] [--apply] | 改键 |
| unbind IDX KEY [--layer L] [--apply] | 还原成普通键，并释放它占用的高级键槽位 |
| bind-fn IDX CODE/NAME [--code1 N] [--force] [--layer L] [--apply] | FN 功能键（默认层 1） |
| bind-media IDX KEY [--layer L] [--apply] | 媒体/浏览器键 |
| bind-mouse IDX BUTTON [--layer L] [--apply] | 鼠标键 |
| bind-mt IDX TAP HOLD [--delay N] [--slot N] [--layer L] [--apply] | 按住/单击（MT） |
| bind-tgl IDX TARGET [--slot N] [--layer L] [--apply] | 切换开关（TGL） |
| bind-socd IDX KEY1 KEY2 [--mode last/key1/key2/neutral] [--layer L] [--apply] | SOCD 对 |
| bind-rs IDX KEY1 KEY2 [--layer L] [--apply] | Rappy Snappy 对 |
| bind-oks IDX KEY1 KEY2 [--layer L] [--apply] | OKS 对 |
| bind-dks IDX A1 A2 A3 A4 [--depths mm,mm,mm,mm] [--masks m,m,m,m] [--layer L] [--apply] | 动态键程（DKS） |
| macro list | 列出 M1-M10 及其步骤 |
| macro write N --steps "down:KEY:ms,up:KEY:ms,..." [--layer L] [--apply] | 写第 N 个宏（N=1..10） |
| bind-macro IDX N [--layer L] [--apply] | 把宏 N 绑到某个键 |
| factory-reset [--apply] | 恢复出厂设置（危险；默认 dry-run，`--apply` 前会自动保存完整配置备份，再发送 0xEE） |
| cal start\|finish\|status [--seconds N] [--apply] | 校准开始/结束/状态（status 汇总当前校准状态） |
| clean-orphans [--apply] | 检测并清理无 keymap 引用的 MT/TGL/DKS 孤儿槽位（默认 dry-run，`--apply` 写 0 并回读校验） |
| restore-all FILE [--apply] [--yes] | 完整还原所有块 |
| restore FILE [--apply] | 只还原行程块 |

参数约定与补充说明：

- 写命令默认 dry-run；`bind-fn` 默认写 FN 层（层 1），其它 bind-* 与 `remap`/`unbind` 默认层 0。
- `bind-socd` / `bind-rs` / `bind-oks` 的第一个 IDX 目前只是兼容占位；实际两个按键由 KEY1、KEY2 在所选层里定位。
- `bind-mt` 的 `--delay` 单位是毫秒（10-1000，默认 10）；宏步骤延迟单位也是毫秒，最后一步会自动带结束标志。
- `bind-fn` 写 0x08（长按恢复出厂）需要 `--force`。
- `clean-orphans` 默认只做检测；加 `--apply` 才把无引用的 MT/TGL/DKS 槽位写 0，写后回读校验并打印 RESULT。
- `light --mode` 接主灯模式 0-22（或 255 熄灭），`--sidelight-mode` 接箱灯模式 0-4。
- `factory-reset` 默认 dry-run；`--apply` 会先读取完整配置并保存 pre-restore 备份，再发送 FactoryDataReset（0xEE，空 payload）。恢复出厂会清空全部配置并可能清除校准，操作不可撤销。

## 5. 常用示例

```bash
python n68.py remap 9 B --apply
python n68.py remap 9 SPACE --layer 1 --apply
python n68.py unbind 9 A --apply

python n68.py bind-fn 30 亮度+ --layer 1 --apply
python n68.py bind-fn 60 灯效模式循环 --layer 1 --apply
python n68.py bind-fn 61 恢复出厂 --layer 1 --force --apply    # 危险：长按恢复出厂

python n68.py bind-media 9 音量+ --apply
python n68.py bind-mouse 10 left --apply
python n68.py bind-mt 9 ENTER LCTRL --apply
python n68.py bind-tgl 4 A --apply
python n68.py bind-socd 0 A D --apply
python n68.py bind-rs 0 A D --apply
python n68.py bind-oks 0 A D --apply

python n68.py bind-dks 9 Q W E R --apply
python n68.py bind-dks 9 Q W E R --depths 1.0,2.0,2.5,3.0 --apply

python n68.py macro list
python n68.py macro write 1 --steps "down:A:49,up:A:1150,down:B:61,up:B:978" --apply
python n68.py bind-macro 9 1 --apply

# 危险：恢复出厂设置（会清空全部配置并可能清除校准；执行前自动备份）
python n68.py factory-reset --apply

python n68.py light --mode 3 --brightness 50 --speed 2 --color 255,0,0 --apply
python n68.py light --sidelight-mode 2 --sidelight-brightness 40 --sidelight-color 60,126,255 --apply
python n68.py flags --bottom-optimize on --full-color off --apply
python n68.py perf --rate 4K --debounce Middle --apply
python n68.py set-shaft 9 磁玉轴 --apply
python n68.py perkey 9 --color 255,0,0 --apply
```

## 6. 功能与参数要点

### 6.1 行程 / RT / 死区

- 每个键在 travel 块里占 8 字节，单位 0.01mm。
- 官方默认：触发行程 1.50mm，按下/抬起 RT 0.30mm，按下/抬起死区 0.30mm。
- triggerType：0 = RT 关闭；1 = RT 开启；2 = RT 开启 + 连续快速触发。
- 死区按官方命名：按下（触发）= pressTheDeadZone（折线/胶囊下方色带）；抬起（重置）= releaseTheDeadZone（上方色带）。
- 胶囊上的释放点 = 触发行程 − 抬起 RT（快速释放/快速重置灵敏度），所以触发/释放差值由「抬起 RT」决定，不是死区；RT 关闭时释放点等于触发行程。死区是独立的防抖/防误重置区域，不参与这个差值。
- 断触优化（触底始终触发）是全局开关（func[7] bit1），与单键 travel 条目无关。
- CLI 校验范围：行程 0.05-3.40mm，RT 0.02-2.00mm，死区 0-1.00mm；`set` 只修改显式传入的字段，其余字节保持原值，写入后自动读回。
- GUI 行程页支持键盘图多选后批量写行程/RT/死区、单键换轴、全局断触优化与实时行程预览。

### 6.2 灯效

主灯模式（func[8]）：

| 值 | 模式 | 值 | 模式 | 值 | 模式 |
|---|---|---|---|---|---|
| 0 | 自定义 | 8 | 喷泉 | 16 | 宫格 |
| 1 | 光谱循环 | 9 | 银河 | 17 | 钢琴 |
| 2 | 阶梯 | 10 | 旋转 | 18 | 流光 |
| 3 | 静态 | 11 | 潮汐 | 19 | 落雨 |
| 4 | 呼吸 | 12 | 海浪 | 20 | 星光 |
| 5 | 百花 | 13 | 涟漪 | 21 | 烟花 |
| 6 | 波浪 | 14 | 常亮涟漪 | 22 | 波带 |
| 7 | 上下波浪 | 15 | 单点 | 255 | 熄灭灯效 |

- 有效主灯模式只有 0-22；熄灭写入 255。界面把「熄灭灯效」作为独立选项并自动换算为 255。
- 主灯字段：模式 func[8]、亮度 func[9]（0-100）、速度 func[10]（raw 0-4；GUI 5 档吸附，显示百分比 = raw/4×100）、全彩 func[12] bit0、自定义颜色 func[14:17]。direction（func[11]）与 monochromaticIndex（func[13]）在本机型无可见效果，驱动只读不写。
- 逐键 RGB 只在主灯模式 0（自定义）时生效；全彩开启时固定颜色不生效，这是官方行为。
- 光谱循环（1）与百花（5）强制全彩；阶梯（2）与静态（3）没有速度参数。
- 箱灯（func[24]）：0 波浪 / 1 光谱循环 / 2 常亮 / 3 呼吸 / 4 熄灭灯效；亮度 func[25]、速度 raw func[26]、全彩 func[27]、预设颜色索引 func[28]、RGB func[29:32]。CLI 暴露箱灯模式/亮度/速度/颜色，箱灯全彩开关在 GUI 提供。
- GUI 灯效页：主灯与箱灯的模式、亮度、速度、颜色、全彩；亮度高于 60% 有稳定性提示；「应用灯效」「从设备重新读取」；每次进入会丢弃未保存编辑并回到设备当前状态（不主动重新读取设备）；有未写入修改时离开页面会弹「配置未保存」对话框。子页「自定义键灯」逐键 RGB，可多选、全部填充/关闭，写入后可选择同步切换到「自定义」模式。
- 逐键灯色保存在独立数据块（0x180 = 384 字节）；写入后固件会立即显示自定义灯色，但模式字段可能仍是旧值（可用上述开关同步）。

### 6.3 性能与全局开关

| 轮询率 | raw | 防抖 | raw |
|---|---|---|---|
| 8K | 1 | Low | 0 |
| 4K | 2 | Middle | 1 |
| 2K | 3 | High | 2 |
| 1K | 4 | | |

- 修改轮询率会触发 USB 重枚举（设备短暂断开再重连），这是正常现象；CLI 会提示并自动重试读回，GUI 会把应用性能设置放到后台线程并在重连期间保持遮罩/阶段文案更新，不冻结界面。
- `--tick` 写 func[4] 高 4 位（0-15），含义尚未完全解出，不建议随意改动。
- 全局开关：`flags --bottom-optimize on|off` → func[7] bit1（断触优化）；`flags --full-color on|off` → func[12] bit0（全彩开关）。
- GUI 行程页子页「性能」提供轮询率/防抖设置与「应用性能设置」。

### 6.4 DKS（动态键程）

- 每个 DKS 槽位 24 字节（0x18），最多 32 个槽位；keymap 条目为 `90 <槽位> 00`。
- 结构：4 个深度点（按下①/按下②/抬起①/抬起②） + 4 个动作，每个动作带 10 位区间掩码。
- 官方标准掩码：0x0003 / 0x0018 / 0x00C0 / 0x0200（每个动作占据从自己那个深度点到下一点之前的区间）；官方默认深度 1.0 / 3.5 / 3.5 / 1.0mm。
- **掩码全 0 = 没有任何触发区间 = 该键失灵**。官方 App 新建 DKS 后必须手动拖红条，原因就在这里。
- bind-dks 新建槽位时使用官方标准掩码与默认深度，与官方手动配置等效；修改已有 DKS 槽位会保留原掩码与额外字节，只替换深度和 4 个动作。`--depths` 可自定义 4 个深度（0-25.5mm），`--masks` 可自定义 4 个 10 位掩码（0-0x3FF）。
- GUI 高级键页按官方 4 区间布局支持拖选，动作 1-4 可只填部分（未填的动作不触发）；未填动作或区间时提示且不保存。

### 6.5 轴体

| 值 | 型号 | 值 | 型号 |
|---|---|---|---|
| 1 | 磁白轴 | 8 | 禾金磁王轴 |
| 2 | 磁玉轴 | 9 | 磁玉电竞Pro轴 |
| 3 | 万磁轴 | 10 | 万磁Gaming |
| 4 | 封底磁银轴 | 11 | 万磁王轴 |
| 5 | 磁玉轴Pro | 12 | 磁神轴 |
| 6 | 磁皇轴 | 13 | 幻神轴 |
| 7 | 天王轴 | 14 | 极光磁轴 |

- NANO68 界面可选值：2 / 4 / 6 / 7 / 9 / 10 / 11 / 14；`set-shaft` 也可直接写数字（底层接受 0-31 的编码）。
- 轴体只写 travel 条目 byte0 低 5 位，高 3 位是出厂轴体。总行程按轴体表显示（磁白 4.0mm、磁玉 3.3mm、封底磁银 3.7mm，多数型号 3.4mm），不再固定显示 4.000mm。
- 改轴体后建议重新校准。

### 6.6 FN 功能键

编码：keymap 条目 `F0 <code> <code1>`（type=0xF0）。0xFE / 0xFF 的 code1 = 目标层号（0-3）。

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

- `bind-fn` 的 code 参数可直接写中文名（如 亮度+、灯效模式循环、切层、FN层(按住)、锁Win、无冲、恢复出厂 等），也可写十进制数字（如 8）；命令不解析十六进制写法。
- 0x08（长按恢复出厂）必须额外加 `--force` 才会写入（GUI 有危险绑定确认）。
- `bind-fn` 默认写层 1，写别的层用 `--layer`。

### 6.7 媒体键与鼠标键

- 媒体/浏览器键编码：keymap 条目 `30 <usage 低字节> <usage 高字节>`（usage 为 16 位小端）。官方 20 个 usage：亮度+、亮度-、播放器、停止播放、播放/暂停、上一首、下一首、静音、音量-、音量+、邮件、主页、搜索、刷新、收藏夹、网页停止、网页前进、网页后退、计算器、我的电脑。中文名和英文名都可直接作为 `bind-media` 的参数。
- 鼠标键编码：keymap 条目 `20 <code> <button>`——左键 `(0x01, 0)`、右键 `(0x02, 2)`、中键 `(0x04, 1)`、后退 `(0x08, 3)`、前进 `(0x10, 4)`。注意第二个字节是按键位掩码、第三个字节是按钮序号（旧文档把它写成 `[0x20, bit, 0]` 的说法已废弃）。

```bash
python n68.py bind-media 9 音量+ --apply
python n68.py bind-mouse 10 后退 --apply
```

### 6.8 宏

- 宏槽位 M1-M10（共 10 个）；宏区 0x400 字节，步骤数据区约 0x3C0 字节。
- 每步固定 4 字节：`[延迟 ms, uint16 LE][flags][keycode]`。flags：bit7 = 最后一步结束标志，bit6 = 按下/抬起，bit0-4 = type（普通键 type=2，修饰键 type=1）。因此按下 = 0x42、抬起 = 0x02、最后一步抬起 = 0x82；修饰键对应 0x41 / 0x01 / 0x81。步骤数量超过上限时保存会报错。
- 空宏保存保护：保存或清空一个本来就是空的宏时不再重写整个宏区（避免把官方/工厂的空槽排版改成驱动自己的紧凑排版）；只有真正编辑非空宏、或清空非空宏时才写设备；restore-all 仍按原始字节写回，官方排版可完整保留。
- GUI 宏页：M1-M10 步骤编辑（按下/抬起、按键、延迟，支持增删/上下移动/保存/清空），「录制宏」会临时打开 debugMode、关闭背光，把按键按下/抬起与实际间隔按顺序追加为步骤（停止前请松开所有按键）；每次进入宏页重置为 M1 并静默重读设备；有未保存修改时离开页面或切换宏槽会弹「配置未保存」对话框。
- 宏需要到高级键页绑定到某个按键才生效；keymap 绑定条目为 `70 <宏序号 0-9> 00`。

```bash
python n68.py macro list
python n68.py macro write 1 --steps "down:A:49,up:A:1150,down:B:61,up:B:978" --apply
python n68.py bind-macro 9 1 --apply
```

### 6.9 高级键（SOCD / RS / OKS / TGL / MT）

这些按键由「keymap 条目 + 高级键数据块」共同组成，每类最多 32 个槽位。

| 类型 | keymap 条目 | 数据块 |
|---|---|---|
| SOCD | `94 <MT槽位> <搭档键序号>` | 两个 MT 槽位各存交叉动作；travel byte1 高 4 位写优先级 |
| RS | `93 <MT槽位> <搭档键序号>` | 与 SOCD 相同的双 MT 槽位交叉动作，无优先级字段 |
| OKS | `95 <MT槽位> <搭档键序号>` | 同上 |
| TGL | `91 <槽位> 00` | TGL 块中 3 字节动作 |
| MT | `92 <槽位> <按住时间>` | MT 块中 6 字节：单击动作 3 字节 + 长按动作 3 字节；按住时间 raw = ms/10 |

- 动作统一为 3 字节：type=0x10 时是 `[0x10, 修饰位, 键码]`。
- MT 按住时间范围 10-1000ms（raw 1-100）；`bind-mt` / `bind-tgl` 默认找第一个空槽位，可用 `--slot` 指定；SOCD/RS/OKS 需要两个空 MT 槽位。
- SOCD 行为模式（travel byte1 高 4 位 socdPriority）：0 = 最后输入优先、1 = 按键1优先、2 = 按键2优先、3 = 抵消；`bind-socd --mode last|key1|key2|neutral`。RS/OKS 没有模式 UI。
- `unbind` 会释放对应高级键槽位并清理搭档键状态；绑定失败会自动回滚旧 keymap/槽位/travel（回读校验）。
- 孤儿槽位：无 keymap 引用但数据非 0 的 MT/TGL/DKS 槽位（旧写入路径遗留）。`clean-orphans` 可检测/清理；GUI 高级键页在检测到孤儿槽位时显示 warning 与「清理」入口。
- GUI 高级键页：键盘图选键 + 搭档键黄色边框 + 类型编辑（MT/DKS/TGL/RS/OKS/SOCD/宏）；会提示槽位占用，应用新绑定会先解除旧高级键；FN 功能在当前键上以只读文案显示。

### 6.10 校准

- 官方流程：开始校准（0xA8）→ 每个键按到底并保持约 1 秒、重复 2-3 次 → 保存校准（0xA9）。
- CLI：`python n68.py cal start|finish|status`；`start` / `finish` 需要 `--apply`，`status` 默认采样 6 秒（`--seconds` 可调）。
- GUI 校准页：开启实时上报开关后键盘图实时显示按压深度（可能降低性能，校准完成后请关闭）；「开始校准」「保存校准」与官方流程一致。
- 校准数据固件不可读取（0xAA 返回未知）也不可备份；误校准只能重新校准。改轴体后请重新校准；恢复出厂可能清除校准且不可从备份恢复。
- 验证校准：`python n68.py cal status --seconds 10`，期间按几个键；出现 `calibrated(cnt=0xFF)` 说明该键仍有校准数据，cnt 不是 0xFF 才需要重新校准。仅「没有报告」不等于校准丢失（debug 报告只在按键时产生）。

## 7. 协议摘要

### 7.1 帧格式

- 配置通道：HID 集合 usage page 0x01 / usage 0x00（接口 MI_01）；USB 上每次传输 65 字节 = report id 0x00 + 64 字节 payload。
- 请求帧（64 字节）：[0]=0x55，[1]=命令号，[2]=key/索引，[3]=校验和，[4]=长度，[5]=地址低字节，[6]=地址高字节，[7]=保留 0，[8:64]=payload（最多 56 字节）。
- 应答帧：[0]=0xAA，[1]=命令号回显，[2]=key 回显，[3]=校验和，[4]=长度，[5:7]=地址回显，[7]=0，[8:8+len]=数据。
- **地址是小端**：低字节在 [5]、高字节在 [6]（请求与应答都是）。
- **校验和 = sum(frame[4:64]) & 0xFF**：从 [4] 到 [63] 共 60 字节（含长度、地址与 payload），校验和字节 [3] 自身不参与；请求和应答按同一规则计算。
- 读/写多字节块都按 ≤56 字节分帧（官方 56 = 0x38）。

### 7.2 常用命令

| 命令 | 作用 | 命令 | 作用 |
|---|---|---|---|
| 0x01 / 0x02 | 高速通信开始 / 结束 | 0xA0 / 0xA1 | 行程块读 / 写 |
| 0x03 | GetInfo | 0xA2 / 0xA3 | DKS 块读 / 写 |
| 0x04 | GetBase | 0xA4 / 0xA5 | MT 块读 / 写 |
| 0x05 / 0x06 | GetFunc / SetFunc | 0xA6 / 0xA7 | TGL 块读 / 写 |
| 0x07 / 0x08 | 默认 / 当前键位矩阵 | 0xA8 / 0xA9 | 校准开始 / 结束 |
| 0x09 | SetUseKeyMatrix | 0xAA | 校准读取（固件 1.10 不支持） |
| 0x0A / 0x0B | 逐键灯效读 / 写 | 0xEE | 恢复出厂设置 |
| 0x0C / 0x0D | 宏块读 / 写 | 0xF1 / 0xF2 | 应用块读 / 写 |

- **0xA0 有两种用途**：命令 0xA0/0xA1 是行程块读/写；设备主动推送的实时调试帧也以 0xA0 开头（payload[0]=0xA0，没有 0xAA 应答头/命令回显），供校准与实时行程使用。

### 7.3 数据块与 keymap 条目

- 块大小：func 0x38、app 0x38、travel 0x400、每层 keymap 0x180（共 4 层）、light 0x180、macro 0x40-0x400、DKS 0x300、MT 0xC0、TGL 0x60。
- keymap 条目固定 3 字节：`[type, code, code1]`。type=0x10 普通键（code 为修饰位、code1 为键码）；0x20 鼠标键；0x30 媒体/浏览器键；0x70 宏；0x90 DKS；0x91 TGL；0x92 MT；0x93 RS；0x94 SOCD；0x95 OKS；0xF0 功能键；0xFF 空。
- 更完整的帧样本、命令表与历史勘误见 [REPORT.md](REPORT.md)。

## 8. 图形界面（PySide6 + QML）

### 8.1 技术栈与入口

- PySide6 6.11+（Qt for Python，LGPLv3）+ QML + PyHuskarUI 0.7（Ant Design 风格，Apache-2.0）；源码在 `app/`（`app/backend.py` 桥接 n68.py，`app/qml/` 为页面与组件）。
- 结构：设备首页 + 10 个配置页 + 设置层。10 个配置页为侧栏 7 个页面（改键、灯效、行程、高级键、宏、校准、配置）、灯效子页「自定义键灯」、行程子页「性能」与键盘测试页；设置层含界面设置、关于 LibreLions 与开源许可声明。设置层与键盘测试页为全屏覆盖层，不占侧栏。

### 8.2 设备首页

- 设备卡片展示名称、型号、固件、序列、连接状态；active 高亮并带「当前设备」角标；断连卡变暗不可点；支持刷新设备、自定义设备名、可选本地官方产品图。
- 0 台设备：空状态并每 5s 自动等待接入；1 台：480×410 居中大卡；多台：响应式 Flow（宽 2 列 / 窄 1 列 + 纵向滚动）。
- 右下角：「键盘测试」入口在设置齿轮左侧；齿轮打开设置层。
- Pro/Plus 卡片左上角常驻「实验性」角标；进入配置前弹警告（可勾选「不再提示」，按型号记忆；角标始终显示）。基础 NANO68 若固件与已验证版本 1.10 不同，进入前提示「只验证过固件 1.10」（按设备+固件版本记住）；Pro/Plus 无已验证版本，不触发该提示。

### 8.3 侧栏页面

- **改键**：68 键键盘图 + 4 层切换；右侧分类页签「键盘按键 / 系统 / 宏 / 灯效 / 扩展」选择键值；「应用改键」写入当前层；「恢复默认键值」带确认；绑定「长按恢复出厂」需危险绑定确认。
- **灯效**：见 §6.2；子页「自定义键灯」。
- **行程**：见 §6.1；多选批量编辑、实时预览、换轴；子页「性能」见 §6.3。
- **高级键**：见 §6.9。
- **宏**：见 §6.8。
- **校准**：见 §6.10。
- **配置**：本地配置管理、板载配置匹配提示、恢复出厂设置卡片（见 §9、§2）。

### 8.4 设置层

- **界面设置**：主题（浅色 / 深色 / 跟随系统）、配色（默认紫 / 跟随系统 / 自定义；自定义取色器在关闭时才提交颜色）；切换时显示「应用中…」遮罩。
- **语言**：简体中文（默认）/ English；切换后自动重启到主页。
- **关于 LibreLions**：当前版本与提交哈希、项目许可证 Apache-2.0、GitHub 仓库、查看日志、开源许可声明窗口（左侧第三方项目列表、右侧完整许可证文本，可滚动/复制）、清空本地数据（两步危险确认，删除 `%LOCALAPPDATA%\LibreLions` 下的配置档、设备名、配色、语言、提示记录、日志与缓存，**不修改键盘配置**，完成后自动重启）。
- 全新启动默认：首次启动主题跟随系统、配色默认紫、语言按系统区域（zh_CN 为中文，其余英文；读取失败回退中文），已有保存值优先。

### 8.5 键盘测试页

- 从主页右下角「键盘测试」进入；全屏覆盖层，不占侧栏；点左上角「首页」面包屑或标题栏首页按钮关闭（Esc 不退出，作为可测试按键被捕获）。
- 只捕获本机窗口的按键事件，不与键盘通信、不产生设备 I/O；键盘图为固定物理布局，**未连接设备也可使用**（可测键 67，@FN 显示为 FN）。
- 按下键帽缩小并高亮、松开回弹；显示三态与统计：当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键、APM（3 秒窗口）。可一键清空；每次重新进入会清空上次统计。
- 提示：部分按键可能由硬件处理而无法捕获；更改过绑定的按键可能无法正常捕获；测试时窗口需要在前台。窗口失焦会清空按下状态以防卡键。

### 8.6 通用交互

- 所有设备读写显示全窗忙碌遮罩（覆盖标题栏并拦截点击）；长操作（应用性能、恢复出厂）在后台线程执行，遮罩与阶段文案持续更新，期间界面不冻结；**async read 切片**：设备切换 `selectDeviceAsync`、手动刷新 `refreshAsync` 复用单 QThread worker 做只读状态读取，完成后由主线程 apply 并发 `deviceSwitchFinished`/`refreshFinished`（旧后端回退同步接口）；**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。**lighting + remap 异步写切片**：`applyLightAsync`、`setKeyAsync`/`resetKeyAsync` 复用同一 worker；LightingPage「应用灯效」优先异步、完成清 dirty（未保存离开 savePending 仍同步 applyLight）；RemapPage 应用改键/危险确认/恢复默认键值优先 async（旧后端 fallback 同步）；MacroPage「保存宏」优先 `writeMacroAsync`，成功后以 canonical.macros 更新步骤基线（未保存离开 savePending 仍同步）；AdvancedPage 五类绑定优先 `*Async`（旧后端 fallback，二次确认流程不变）；PerKeyPage `applyKey` 优先 `setPerkeyManyAsync`；`fillAll`/`clearAll`（确认后）优先 `fillPerkeyAsync`（旧后端 fallback）；KeysPage 批量写入/全部应用/轴体/断触优化优先 `*Async`（旧后端 fallback）；**完整备份/还原入口调整（v1.116.0→v1.116.1）**：v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因与本地配置重复已删除（fullBackupCard、备份/还原按钮、fullBackupDialog/fullRestoreDialog/fullRestoreConfirmDialog、QML 的 backupAsync/restoreAsync 调用）；本地配置已覆盖新建/保存当前/导入/导出/应用，应用配置底层即 `restore(path)`，导入/导出/应用覆盖完整 dump；后端 `backupAsync(path)`/`restoreAsync(path)` + `backupRequested`/`restoreRequested` 保留给测试/未来，但无 QML 入口；同步 backup/restore 保留；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换。（单次约 0.3-1s）
- 灯效页与宏页有未保存保护：离开页面、切换子页或切换宏槽前弹「配置未保存」对话框（留在此页 / 放弃并离开 / 保存并离开），保存失败会留在原页并保留未保存状态。
- 弹窗统一风格（info / warning / danger 语义图标与统一按钮顺序）；危险操作（恢复出厂、删除配置、恢复默认键值、绑定长按恢复出厂等）均需确认。
- 亮/暗主题两套配色；强调色支持默认紫、跟随系统或自定义。

## 9. 本地配置、备份与恢复

- **GUI 本地配置**（只保存在本机、不写入键盘板载存储）：`%LOCALAPPDATA%\LibreLions\profiles\<设备ID>\*.json`。配置页支持：保存当前配置（全量快照、命名）、应用（全量还原：写入前自动保存 pre-restore 快照、写入后逐块回读校验、失败自动回滚）、重命名、删除、导出 JSON、导入 JSON。
- **板载配置**：配置页显示当前键盘配置与本地配置的匹配状态；与所有本地配置不同时提示「未备份」。
- 全量备份/还原的两种方式：
  1. GUI 配置页的本地配置（「保存当前配置」/「应用」）；
  2. CLI `dump` / `restore-all`（含交互确认、pre-restore 与逐块校验，见 §2）。
- `restore` 仅还原 travel 块。
- 备份 JSON 包含：device（VID/PID，CLI dump 还含 path）、info（若采集到版本/构建）、func、app、travel、4 层 keymap、DKS、MT、TGL、light、macro、timestamp；CLI dump 另含 base 原始应答；dump schema 版本化。
- `%LOCALAPPDATA%\LibreLions\` 下还有：`pre-restore\`（自动快照，保留 10 份）、`ui-settings.json`（主题/强调色/语言/首次启动与提示确认等）、`logs\`（日志）。
- 全量备份/还原：**本地配置**已覆盖新建/保存当前/导入/导出/应用（应用配置底层 `restore(path)`，含 pre-restore/写后校验），导入/导出/应用覆盖完整 dump；CLI 的 dump/restore-all 仍可用；v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因重复已删除，后端 `backupAsync`/`restoreAsync` 保留给测试/未来但无 QML 入口。
- 关于页「清空本地数据」只清本机 LibreLions 数据，不动键盘配置。
- **设备侧多配置档**：固件 1.10 的 NANO68 没有设备侧多配置档（GetBase 不返回档位，configIndex=1 读回全 0）。官方网页端的「配置文件」是浏览器端存储、切换时整份写回设备；本地多档等价于 dump / restore-all 或 GUI 本地配置。

## 10. 设备支持与多设备（实验性）

### 10.1 NANO68 基础型号

- 基础 NANO68：VID `373B` / PID `1064`，固件 1.10、构建串 `Apr  7 2025,18:22:58` 已真机验证。
- 当前仅验证过这一台设备；仅支持 Windows。

### 10.2 NANO68 Pro / Plus（实验性白名单）

- 白名单（协议证据来自官方 WebHID bundle：NANO68 / Pro / Plus / Ultra 共用官方 Fire controller 实现，仅 PID、型号、轴体与主题不同）：
  - 基础 NANO68：`0x1064`（非实验）；
  - NANO68 Pro：`0x106B` / `0x106D` / `0x10FF` / `0x1100` / `0x110C` / `0x113A` / `0x1143`（实验性）；
  - NANO68 Plus：`0x1101`（实验性）；
  - 未发布/未验证的 Ultra / LL 不在白名单。
- Pro/Plus **保持可写**（功能完整开放），但**无真机验证**；写入前必须备份，风险自负。部分功能可能无法正常工作，卡片提示可勾选「不再提示」（按型号记忆）。
- Pro/Plus 默认设备名按型号显示（MADLIONS Nano 68 Pro / Plus）。

### 10.3 多设备 / HAL（实验性）

- 状态：单台真机 + fake/patched 多设备离线测试验证；**没有第二把实体键盘**，真机双设备并发/热插拔时序尚未验证。设计细节见 [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)。
- GUI 仍是单 active 门面：所有配置页面只操作当前 active 设备；在首页点卡片切换设备（`selectDevice` 成功才进入配置页）。
- 选择语义：**不自动选择、不自动 failover**——active 被拔掉（约 2 次轮询；同 serial 重枚举可重新绑定除外）只清空 active 并回首页，用户自己点卡片；启动/刷新/回首页在无 active 时不自动选、不读任意键盘；切换失败时旧 active 仍在则回滚、不在则清空，绝不切到别的设备。
- 身份：serial 非空时 uid = `serial:<serial>`（换 USB 口/重枚举不变），否则 `no-serial:<path hash>`（换口会变）；重复 serial 用路径限定 effective uid 隔离 profile/名称并带 identityWarning，但冲突出现/消失时身份会变化、历史共用数据无法拆分时保留（仅 warning）。
- 设备锁：按物理设备分锁（serial 优先、无 serial 用 path hash），不同键盘可并行、同一把键盘串行；`N68_DEVICE_LOCK_NAME` 可强制所有设备共用一把锁（测试/兼容）。
- capabilities 是 **model-aware 静态声明**（base=`verified-base`、Pro/Plus=`bundle-evidence-experimental`，按 HID path PID 从独立 profile 解析；8 键粗契约不变，`capabilitiesSource` additive），**不是设备上报**；能力键已驱动 QML 导航/区域门控（NANO68 全部可见；缺失细分键回退粗粒度；旧后端/未连接时保持显示）。
- 第二型号全功能未做：新型号可被发现、选择并打开 session，也有 NANO68 provider 可参考，但第二型号的完整功能仍需实现自己的 provider。

## 11. 已知限制

- 仅 Windows；固件以 1.10 验证，其它固件版本的字段可能有差异。
- 普通 HID 短**写**仍在 GUI 主线程同步执行（单次约 0.3-1s）；长操作（应用性能、恢复出厂）与 **select/refresh 异步读切片**已后台线程化；配置保存/应用/还原仍同步（带遮罩）；启动 initial refresh 仍同步。
- CLI 的整机备份/还原（dump / restore-all）在 GUI 通过**本地配置**完成：新建/保存当前/导入/导出/应用；应用配置底层 `restore(path)`，与完整还原同一条 dump/restore 路径（含 pre-restore/写后校验）。v1.116.0 的 ConfigPage「完整备份与还原」卡片已在 v1.116.1 删除（重复入口）；后端 `backupAsync`/`restoreAsync` 保留给测试/未来。
- 跨进程设备锁只覆盖 LibreLions CLI/GUI；官方网页驱动与其它 HID 工具不参与，仍可能抢占设备。
- 多设备/HAL 为实验性：无第二把真机；GUI 单 active、不自动选/不 failover；重复 serial 身份会随冲突出现/消失而变化；无 serial 设备换 USB 口会换 uid/锁；断连卡按扫描次数 TTL 清理（不是墙钟）；设备丢失检测约 2 次轮询（≤5s，只清空不自动切）。
- capabilities 为静态声明而非设备上报；第二型号全功能未做。
- i18n 只做 zh_CN / en_US；切换语言会自动重启（回到主页、不保留当前页）；CLI 仍为中文；backend 日志与非主 UI 文案仍为中文；动态数量文案使用 `key(s)` / `slot(s)` 简化；英文截图未入 docs（截图保持中文默认）。
- 无设备侧多配置档；不提供固件升级与固件刷写。
- 校准数据固件不可读/不可备份；恢复出厂可能再次清除校准；2026-11-29 已完成一次完整校准（本机 base NANO68，采样 14 键全部 calibrated），校准数据仍不可读取/备份。
- 无第二把真机、无 Pro/Plus 真机；Pro/Plus 写入风险自负（先备份）；Ultra/LL 未白名单。
- 已用 Nuitka 构建 standalone + portable zip（本机验证）；正式发布流程（Inno 安装包/CI/代码签名/自动更新）仍暂缓；日志只保存在本机、不上传（无遥测）。
- 视觉检查是结构 smoke（尺寸/非空白/亮暗差异），不是像素级 golden；QML 行为覆盖有限。
- 键盘测试页只捕获窗口前台的本机按键；部分按键可能由硬件处理或改键后无法捕获。
- 后台线程与设备锁的自动化覆盖主要基于 fake harness，尚未做真实设备端到端并发/断电测试。
- 危险操作均有确认，但恢复出厂不可撤销、校准数据不可恢复。

## 12. 发布与合规说明

- **当前状态**：已用 Nuitka 4.4 + Python 3.14 + PySide6 6.12 构建 standalone + portable zip（本机验证）；Inno 安装包/CI/代码签名/自动更新仍未做，正式发布流程仍暂缓。日志只写本机、不上传（无遥测/网络上报）。
- 本地材料（`archive/`、`backups/`、`captures/`、`*.bin`、`pre-cal-*.json`、`.cal-session.json`、可选官方产品图等）已被 `.gitignore` 排除，不入库。
- 若将来做二进制分发：
  - 使用 Nuitka standalone/portable 目录布局并保持共享库可替换；若改用 PyInstaller 用 `--onedir`，不要用隐藏 Qt 库的单文件（onefile）；
  - 分发包携带 `LICENSE`、`licenses/`、`THIRD_PARTY_NOTICES.md`，并保留应用内「关于 / 开源许可声明」可见；
  - 不添加限制用户修改/替换 Qt/PySide6 库或反向调试这些修改的条款；
  - 动态链接 PySide6/Qt（本项目从 LGPL-3.0 / GPL-2.0 / GPL-3.0 中选择 LGPL-3.0），不使用 GPL-only 的 Qt 模块。
- 许可证速查：代码 Apache-2.0；文档 CC BY 4.0；PySide6/Qt LGPL-3.0；PyHuskarUI Apache-2.0；HuskarUI MIT；loguru MIT；colorama BSD-3-Clause；win32-setctime MIT；Python 标准库 PSF License。构建工具 Nuitka 为 AGPL-3.0 + Nuitka Runtime Library Exception 1.0，Inno Setup 为 Inno Setup License（仅构建/安装用，不随应用运行时展示；编译产物按 Apache-2.0 分发）。完整清单与全文见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `licenses/`。
- 本项目为非官方工具，与 Madlions（美加狮）无关联；不随项目分发官方固件、官方网页驱动代码或官方产品图。

## 13. 当前状态（v1.116.4）

- 版本 **v1.116.4**（2026-11-29）：修复 Nuitka 打包版切换语言自动重启失败（v1.116.2 加 `_is_frozen_runtime()`；v1.116.3 改 Popen；v1.116.4 新增 `_restart_executable()` 用 `GetModuleFileNameW`/applicationFilePath/argv0 解析真实 exe，Popen 用真实 exe + workdir=其目录）；第二实例保持 Windows 原生 MessageBoxW 提示；测试 **450 + i18n 17 + visual 44/14 全 PASS**。已重新构建 Nuitka 4.4/Python 3.14/PySide6 6.12 standalone + portable zip；Inno/CI/签名/自动更新仍未做。
- 架构收尾：CanonicalState 已完整投影 + **lazy `macros` 段**（canonical-only，`to_dict` 输出、`to_qml` 不输出：`[{number, steps:[{down,key,keyName,token,delay}]}]`；backend readMacros/readMacrosQuiet 成功后写入 canonical 并 emit updated，失败清空；writeMacro/clearMacro 用已校验回读刷新，bindMacro 不额外读；MacroPage 优先 canonical.macros，读取时仍触发真实设备读，返回列表仅作旧/延迟兜底；state provider 不读宏）；**10 个配置页 + Main + DeviceLanding 全部 canonical-only**，不再消费旧扁平 dev；`backend.current()` 只保留给 backend 测试/CLI，不是 QML 契约。backend 边界部分收尾：直接 n68 引用 **31 行→14 行（实际调用 27→8）**；身份/卡片元数据/本地 dump/pre-restore 已迁 [Nano68Adapter](app/devices/nano68_adapter.py)/[local_store.py](app/devices/features/nano68/local_store.py)；仍保留无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退等 seam。**async read 切片**：backend 新增 `deviceSwitchFinished`/`refreshFinished` 信号与 `selectDeviceAsync(str)`/`refreshAsync()`，复用 `_HidOpWorker` 单 QThread（worker 只调用 QObject-free `_read_state_data(path)`，主线程 `_apply_read_state`/`_set_active_path`/信号）；**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。DeviceLanding 卡片点击优先 `selectDeviceAsync`（旧后端同步 fallback，完成信号 ok 才进入），Main/Lighting/Performance 刷新按钮优先 `refreshAsync`（旧后端 fallback）；**lighting + remap 异步写切片**：`applyLightAsync`/`applyLightRequested` 与 `setKeyAsync`/`resetKeyAsync`/`remapRequested` 复用同一 worker；`_apply_light_work` 与 `_remap_work` 做校验/apply/回读/snapshot，主线程 `_finish_long_op` 应用并 emit 完成信号（remap 额外 `updated`）；LightingPage「应用灯效」、RemapPage 应用改键/危险确认/恢复默认键值优先异步（旧后端 fallback）；**macro 异步写切片**：`writeMacroAsync` + `macroWriteRequested`，worker `_write_macro_work`（读宏区→合并→写→回读校验→canonical macros），主线程 `_finish_long_op` 更新 canonical macros + `operationFinished`；MacroPage「保存宏」优先异步，成功后以 canonical.macros 更新步骤基线（未保存离开 savePending 仍同步）；**advanced bind 异步写切片**：`bindMTAsync`/`bindDKSAsync`/`bindTGLAsync`/`bindPairAsync`/`bindMacroAsync` + `advancedBindRequested` 复用同一 worker，`_advanced_bind_work` 处理校验/写入/回读 snapshot；主线程 `_finish_long_op` apply snapshot + `updated` + `operationFinished`，消息与原同步一致；同步 bind* 保留并复用同一 work；AdvancedPage `doApplyBinding` 各分支优先 async（旧后端同步 fallback），冲突/危险确认流程不变，`applyingBinding` 防重入、`operationFinished` 复位；同步 `selectDevice()`/`refresh()`/`applyLight()`/`setKey()`/`resetKey()`/`writeMacro()`/bind* 保留；**perkey RGB 异步写切片**：`setPerkeyManyAsync` + `perkeyManyRequested` 复用同一 worker，新增 QObject-free `_perkey_many_work`（校验→provider write_perkey_many→回读→`_read_state_data` snapshot），主线程 `_finish_long_op`；PerKeyPage `applyKey` 优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `setPerkeyMany()` 保留；**fill/clear 批量异步写**：`fillPerkeyAsync` + `fillPerkeyRequested` 复用同一 worker，QObject-free `_fill_perkey_work`（全部键写入/回读/状态快照），`_finish_long_op` op=fillPerkey；PerKeyPage `fillAll`/`clearAll`（确认弹窗后）优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `fillPerkey()` 保留；**travel/perf 批量异步写**：`travelBatchRequested` + QObject-free `_travel_batch_work`；新增 async slots `applyKeyManyAsync`/`applyActuationAllAsync`/`applyRtAllAsync`/`applyDeadzoneAllAsync`/`applyShaftAsync`/`applyShaftManyAsync`/`setBottomOptimizeAsync`（7 个）；同步 7 槽保留并复用同一 work，命令/回读/文案不变；KeysPage 批量写入/全部应用/轴体/断触优化优先 async（旧后端 fallback），`applyingTravel`/`operationFinished` 复位，UI 结构不变；**完整备份/还原入口调整（v1.116.0→v1.116.1）**：v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因与本地配置重复已删除（fullBackupCard、备份/还原按钮、fullBackupDialog/fullRestoreDialog/fullRestoreConfirmDialog、QML 的 backupAsync/restoreAsync 调用）；本地配置已覆盖新建/保存当前/导入/导出/应用，应用配置底层即 `restore(path)`，导入/导出/应用覆盖完整 dump；后端 `backupAsync(path)`/`restoreAsync(path)` + `backupRequested`/`restoreRequested` 保留给测试/未来，但无 QML 入口；同步 backup/restore 保留；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换。能力来源为 **model-aware 静态 profile/source**（base=`verified-base`，Pro/Plus=`bundle-evidence-experimental`），按 HID path PID 解析，`capabilitiesSource` Property + cards/current additive；仍是静态声明，不是设备上报。
- 验证：450 项离线检查 / 17 项 i18n / 44 图 14 亮暗对全部 PASS（本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished））；单真机 `--selftest` 与 `--shots` / `--shots-dark`（14 页）均 0 QML warning。
- 产品化：已用 Nuitka 4.4 + Python 3.14 + PySide6 6.12 构建 standalone + portable zip（本机验证）；Inno 安装包/CI/代码签名/自动更新仍未做，正式发布流程仍暂缓。无设备侧配置档；无固件升级。
- 逆向过程与逐版本细节不在 README 维护；需要时见 [REPORT.md](REPORT.md)、[AUDIT.md](AUDIT.md)、[ROADMAP.md](ROADMAP.md)、[HANDOFF.md](HANDOFF.md)。

## 14. 相关文档

- [PROJECT.md](PROJECT.md) — 项目定位、目录结构、架构与数据流、测试与验证、已知限制
- [HANDOFF.md](HANDOFF.md) — 交接说明、当前设备状态与风险
- [AUDIT.md](AUDIT.md) — 审计记录
- [ROADMAP.md](ROADMAP.md) — 路线与下一步
- [REPORT.md](REPORT.md) — 协议逆向记录与帧样本
- [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md) — 多设备与硬件抽象层（实验性）
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — 第三方组件与许可证
- [LICENSE](LICENSE) — Apache License 2.0 全文
