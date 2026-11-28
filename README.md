# LibreLions — NANO68 本地驱动（第三方，离线）

美加狮 MADLIONS NANO68（USB 373B:1064）的原生离线配置工具，包含命令行 n68.py 与图形界面 app/（PySide6 + HuskarUI/QML，Ant Design 风格）。不依赖官方网页驱动、不需要联网、不需要管理员权限。协议由官方 WebHID 驱动的 bundle 逆向，并用实体键盘逐项验证，完整逆向记录见 [REPORT.md](REPORT.md)。

- 文档版本：v1.115.0（2026-11-28，CanonicalState 完整投影 + QML limits 去硬编码 + 收尾功能）
- 审计与路线：[AUDIT.md](AUDIT.md) / [ROADMAP.md](ROADMAP.md)
- 当前状态与交接：[HANDOFF.md](HANDOFF.md)
- 多设备与 HAL（实验性）：[docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)
- 项目名：LibreLions（代码 Apache-2.0，文档 CC BY 4.0）
- 实测设备：固件版本 1.10，构建串 "Apr  7 2025,18:22:58"
- 旧版文档中关于地址字节序、灯效编号、宏对齐等错误说法已在本版废弃，以当前代码为准。

## 许可证

- 代码：Apache License 2.0，见 [LICENSE](LICENSE)。
- 文档：CC BY 4.0，见 [docs/LICENSE-CC-BY-4.0.txt](docs/LICENSE-CC-BY-4.0.txt)。
- 第三方组件：见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)；PySide6/Qt 为 LGPLv3（动态链接使用，二进制分发需可替换库），PyHuskarUI Apache-2.0，HuskarUI MIT。
- 本项目为非官方工具，与 Madlions（美加狮）无关联。
- 产品名称/型号/商标仅用于说明兼容性，不表示厂商授权或背书。
- assets/nano68-official.webp 为用户本地可选的官方产品图，不随项目许可授权、不随包分发；详见 assets/README.md。删除该文件后界面自动回退到自绘键盘缩略图。


## 1. 环境与准备

- Windows 10/11，Python 3.10+。
- 命令行 n68.py 只用 Python 标准库，无需 pip 安装。
- 图形界面（app/，PySide6 6.11+ + PyHuskarUI/QML）依赖安装：双击 install.bat（或 pip install -r requirements.txt）。启动：双击 start.bat，或 python run_app.py。
- 自测：`python tests/run_tests.py`（**434** 项离线测试，无需设备，含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + 33 项 CanonicalState/QML limits/收尾功能：canonical projection golden 等价、QML limits、固件提示/清空本地数据/提交哈希/首次默认值/输入 blocker/型号默认名）、`python tests/i18n_check.py`（**17** 项 i18n 检查）与 `python tests/visual_check.py`（**44** 图 / **14** 组亮暗对的结构检查，需先有截图）。
- 日志：loguru 写到 `%LOCALAPPDATA%\LibreLions\logs\librelions.log`（1MB 轮转，保留 3 份）。v1.110.2 起退出/重启顺序修正：先关闭根窗口并销毁 QML 引擎（此时 backend/themeBridge/i18n 仍存活），再执行 backend.shutdown；关闭期的 QML 警告降级为 DEBUG，日志文件不再出现成批 `Cannot read property 'xxx' of null` 的 WARNING。
- 界面截图：docs/ui-*.png 共 **44** 张（14 个页面浅色 + 14 个页面暗色 + 状态图 + 实验性卡片/提示、固件提示、关于页提交哈希与清空本地数据等证据 + 2 张多设备 fake 证据；后者来自 fake 多设备 harness、非真机）；`python -m app --shots` / `--shots-dark` 生成，ui-main.png 由 `--selftest` 重生成，`python tests/visual_check.py` 检查 44 图 / 14 组亮暗对（尺寸/非空白/亮暗差异，结构级检查）。
- 键盘图：改键页按 68 键物理布局显示，支持 4 层切换、单键改键与「恢复默认键值」；行程页、自定义键灯页复用同一键盘图，多选后批量调参。底部行真实排列无空洞：SPACE 占 7u（x3），RAlt/@FN/RCtrl 在 x10/11/12，方向键在 x13/14/15，16 列全部覆盖；所有键盘形象（KeysPage/RemapPage/TestPage/DeviceLanding）统一由 `app/layout.json` 驱动。
- 键盘用原装 USB 线直连，尽量不经 Hub。
- **同一时间只允许一个驱动进程**：官方网页驱动、n68.py、app/（图形界面）、其它 HID 工具会互相抢应答（HID 读是独占的），并发运行会表现为超时、读错帧或数据错乱。使用前请关闭官方网页驱动标签页。v1.109.0 起 LibreLions 的 CLI/GUI 之间另有一把 Windows 命名互斥锁（默认等待 4s 后报「设备正被另一个 LibreLions 进程占用」；官方网页驱动不经过该锁，无法自动检测）。
- 任何写入前先做完整备份：

~~~bash
python n68.py dump --out backup.json
~~~

### 界面语言 / English i18n

- 设置页「语言」下拉（简体中文（默认）/ English）由 `app/i18n.py` 的 i18n 桥驱动；**选择当前已生效语言会被直接忽略**（SettingsPage 比较 code===i18n.language 提前返回；I18n.setLanguage 对同语言返回 {changed:false}，不保存文件、不装 translator、不重启、不闪加载）。选择另一语言时只保存 `%LOCALAPPDATA%\LibreLions\ui-settings.json` 的 `uiLanguage`（保留 accentMode/customAccent/themeMode），**不现场 retranslate**，随后**立即自动重启到主页**：释放单实例锁 → `QProcess.startDetached` 拉起新进程（打包版为 exe，工作目录项目根）→ 当前进程退出；新进程读取保存语言并正常启动。这样避免重译时 LSegmented 回调误保存 accentMode（v1.110.3 修复：切换语言不再把「默认紫」变成「自定义」）。自动拉起失败时保留当前进程并 toast「自动重启失败，请手动重新启动 LibreLions。」（已翻译）。注意：重启会回到主页，不保留当前页面。
- 启动时 `app/main.py` 在加载 QML 前按语言安装 QTranslator：zh_CN 直接用中文源字符串（不加载 .qm），en_US 加载 `app/translations/librelions_en_US.qm`；缺 .qm 时只记 warning 并保持中文启动。
- 实现用 Qt 标准 qsTr/QTranslator/lupdate/lrelease：QML 中文字面量全部包 `qsTr()`（约 493 处），backend 用户可见字符串包 `T()`（约 426 处，Qt 上下文 Backend），并给 n68.py 的 23 个动态标签提供 seed 供提取；`tools/build_i18n.py` 支持 `--extract`（lupdate + Python T() 提取）/`--compile`（lrelease）/默认先 extract 再 compile，并保留已有翻译。
- 翻译文件：`app/translations/librelions_en_US.ts`（762 条 message、4264 行、0 unfinished）与编译产物 `librelions_en_US.qm`（91618 字节）。
- 英文布局修复（v1.110.1）：英文模式下 Travel/KeysPage 右栏不再被截断——轴体下拉占一行、应用轴体按钮另起一行占满宽度，断触优化说明加换行，三个批量按钮改 Flow 自动换行（右栏 width=380、无可见子项溢出）；改键页英文分类列表消失的根因是运行时切换语言后 backend.keyOptions 仍缓存中文 group，现语言切换自动重启（新进程重新导入 backend/QML，语言一致），全新 English 启动下 Remap 切 System 分类有 25 个选项、group 翻译与 backend 一致。
- 当前范围限制：只做 zh_CN/en_US；选择当前语言直接忽略（不保存/不重启），切换语言一定自动重启到主页（不保留当前页，不现场 retranslate，配色字段保持不变；自动拉起失败时保留手动提示）；n68 CLI 仍为中文；backend 日志与缺失许可证的兜底文案仍中文（非主 UI）；动态数量文案暂用 `key(s)`/`slot(s)` 简化；英文截图未入 docs（docs/ui-*.png 保持中文默认）。

## 2. 安全模型（先读这一节）

1. **所有写命令默认 dry-run**：只打印将要写入的内容，不碰设备；必须显式加 **--apply** 才真正写入。restore 和 restore-all 同样遵守。
2. 写入后自动读回校验，并打印 "RESULT: OK" 或 "RESULT: MISMATCH"。
3. **restore** 只还原行程块（travel，0x400 = 1024 字节），不碰键位、灯效、高级键和宏。备份文件里的 travel 块长度不是 0x400 时会拒绝执行。
4. **restore-all** 还原完整备份，额外保护：
   - 默认要求交互输入 yes，输入其它内容即取消；加 **--yes**（或 **-y**）可跳过；
   - 写入前自动把设备当前状态保存到 %LOCALAPPDATA%\LibreLions\pre-restore\，只保留最近 10 份；
   - 写入后重新连接设备并逐块回读校验；
   - func 块**最后写**：修改轮询率会触发 USB 重枚举，写到一半断开属正常，CLI 会自动重试重连读回。
5. GUI 的完整还原也有确认对话框，并做逐块回读校验；还原前会自动把当前状态保存为 pre-restore-<时间戳>.json。
6. 固件刷写（bootloader PID 0x202B）不提供，也不进入 bootloader。整机恢复出厂提供**显式入口**：CLI `python n68.py factory-reset`（默认 dry-run，加 `--apply` 才发送 0xEE）与 GUI 配置页「恢复出厂」卡片（固定红色强调 + 两步确认）；两者执行前都会自动保存完整配置备份，但恢复出厂会清空全部配置、可能同时清除校准数据且不可撤销。FN 功能码 0x08「长按恢复出厂」只是可绑定的功能键，绑定需二次确认（GUI 弹确认框，CLI 需 --force），与整机恢复出厂命令不是一回事。
7. 改轴体后官方要求重新校准；本驱动提供 cal 命令与 GUI 校准页（流程与官方一致），但校准数据固件不可读取/备份。

## 3. 快速开始

~~~bash
python n68.py info                      # 版本、固件构建时间、GetBase 原始应答
python n68.py dump --out backup.json    # 全量备份（改任何东西前先做）
python n68.py keys                      # 逐键：行程 / 按下RT / 抬起RT / 键名
python n68.py set 9 --actuation 2.00 --apply
python n68.py light --brightness 50 --apply
python n68.py restore backup.json --apply          # 只还原行程块
python n68.py restore-all backup.json --apply --yes  # 全量还原（含自动备份与逐块校验）
~~~

## 4. 命令一览

以下命令均通过 **python n68.py <子命令>** 调用。IDX 是矩阵序号（用 keys 或 map 查看）；KEY 支持 A、SPACE、LCTRL、0x04 等写法（官方 KC_* 枚举，不区分大小写）；KEY 里的裸数字表示数字键（0-9 → KC_0..KC_9），原始键码请用 0x 前缀（如 0x04）；层号为 0-3。

| 命令 | 作用 |
|---|---|
| info | 读固件版本、构建串与 GetBase 原始应答 |
| dump [--out FILE] | 全量只读备份（设置/行程/4 层键位/高级键/逐键灯效/宏/应用块） |
| keys | 逐键显示行程、按下RT、抬起RT、键名 |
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
| bind-socd IDX KEY1 KEY2 [--layer L] [--apply] | SOCD 对 |
| bind-rs IDX KEY1 KEY2 [--layer L] [--apply] | Rappy Snappy 对 |
| bind-oks IDX KEY1 KEY2 [--layer L] [--apply] | OKS 对 |
| bind-dks IDX A1 A2 A3 A4 [--depths mm,mm,mm,mm] [--layer L] [--apply] | 动态键程（DKS） |
| macro list | 列出 M1-M10 及其步骤 |
| macro write N --steps "down:KEY:ms,up:KEY:ms,..." [--layer L] [--apply] | 写第 N 个宏（N=1..10） |
| bind-macro IDX N [--layer L] [--apply] | 把宏 N 绑到某个键 |
| factory-reset [--apply] | 恢复出厂设置（危险；默认 dry-run，加 --apply 前会自动保存完整配置备份，再发送 0xEE） |
| cal start\|finish\|status [--seconds N] [--apply] | 校准开始/结束/状态（status 汇总当前校准状态） |
| clean-orphans [--apply] | 检测并清理无 keymap 引用的 MT/TGL/DKS 孤儿槽位（默认 dry-run，--apply 写 0 并回读校验） |
| restore-all FILE [--apply] [--yes] | 完整还原所有块 |
| restore FILE [--apply] | 只还原行程块 |

补充说明：

- bind-fn 默认写到 FN 层（层号 1），其它 bind-* 与 remap/unbind 默认层 0。
- bind-socd / bind-rs / bind-oks 的第一个 IDX 参数目前只是兼容占位；实际两个按键由 KEY1、KEY2 在所选层里定位。
- 宏步骤的延迟单位是毫秒；最后一步会自动带"结束"标志，不需要额外写法。
- clean-orphans 默认只做检测；加 --apply 才把无引用的 MT/TGL/DKS 槽位写 0，写后回读校验并打印 RESULT。
- factory-reset 默认 dry-run；--apply 会先读取完整配置并保存 pre-restore 备份，再发送 FactoryDataReset（0xEE，空 payload）。恢复出厂会清空键位/灯效/宏/性能/高级键等全部配置，并**可能清除校准数据**（校准数据固件不可读、不可备份），操作不可撤销。

## 5. 常用示例

~~~bash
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
~~~

## 6. 行程 / RT / 死区

每个键在 travel 块里占 8 字节（小端）：

| 字节 | 含义 |
|---|---|
| [0] | 低 5 位 = 当前轴体类型；高 3 位 = 出厂轴体类型 |
| [1] | 低 4 位 = 触发类型 triggerType；高 4 位 = SOCD 优先级 |
| [2:4] | uint16 LE，低 9 位 = 触发行程 raw；毫米 = (raw+1)/100 |
| [4:6] | uint16 LE：低 9 位 = 按下 RT raw；bit9-15 = 按下（触发）死区 raw（pressTheDeadZone，图下方色带） |
| [6:8] | uint16 LE：低 9 位 = 抬起 RT raw；bit9-15 = 抬起（重置）死区 raw（releaseTheDeadZone，图上方色带） |

- 单位 0.01mm；官方默认触发行程 1.50mm、按下/抬起 RT 0.30mm、死区 0.30mm。
- 死区按官方命名：按下（触发）= pressTheDeadZone，对应折线/胶囊下方色带；抬起（重置）= releaseTheDeadZone，对应上方色带。官方对话框也用「按下（触发）」「抬起（重置）」+ 高/低滑块。

- 默认条目示例：a4 02 95 00 1d 3c 1d 3c -> 1.50mm / 0.30mm / 0.30mm。
- **triggerType 语义（从官方 bundle 核对）**：0 = RT 关闭；1 = RT 开启；2 = RT 开启 + 连续快速触发。官方页面即通过这个字段实现“每键是否 RT / 是否连续 RT”；高 4 位的 SOCD 优先级不受影响。
- 每键 RT 设置写入同一个 travel 条目：RT 开关决定 triggerType 0/1，连续开关决定 1/2；按下 RT / 抬起 RT 仍写入原字段。
- 胶囊上的释放点 = 触发行程 − 抬起 RT（快速释放/快速重置灵敏度），所以触发/释放差值由「抬起 RT」决定，不是死区；RT 关闭时没有快速释放项，释放点等于触发行程。按下/抬起死区是独立的防抖/防误重置区域，不参与这个差值。

- 断触优化（触底始终触发）是全局开关，对应 func[7] bit1，与 travel 条目无关。

- CLI 写入校验范围：行程 0.05-3.40mm，RT 0.02-2.00mm，死区 0-1.00mm；超出会直接报错，不静默截断。
- set 只修改显式传入的字段，其余字节保持原值，写入后自动读回。

## 7. 灯效

### 7.1 主灯模式（func[8]）

| 值 | 模式 | 值 | 模式 |
|---|---|---|---|
| 0 | 自定义 | 12 | 海浪 |
| 1 | 光谱循环 | 13 | 涟漪 |
| 2 | 阶梯 | 14 | 常亮涟漪 |
| 3 | 静态 | 15 | 单点 |
| 4 | 呼吸 | 16 | 宫格 |
| 5 | 百花 | 17 | 钢琴 |
| 6 | 波浪 | 18 | 流光 |
| 7 | 上下波浪 | 19 | 落雨 |
| 8 | 喷泉 | 20 | 星光 |
| 9 | 银河 | 21 | 烟花 |
| 10 | 旋转 | 22 | 波带 |
| 11 | 潮汐 | 255 | 熄灭灯效 |

有效模式只有 0-22；**23 不是有效灯效编号**，熄灭用 255。

### 7.2 主灯字段

| 字段 | 含义 |
|---|---|
| func[8] | 主灯模式（上表） |
| func[9] | 亮度 0-100 |
| func[10] | 速度 raw 0-4；GUI 为 5 档吸附，显示百分比 = raw/4*100（0/25/50/75/100%）。CLI 的 --speed 直接写设备 raw 值 |
| func[11] | direction；本机型无可见效果（v0.19 实测），驱动不暴露 |
| func[12] | 全彩开关（bit0；1=全彩，固定颜色不生效；光谱循环/百花模式强制为 1） |
| func[13] | monochromaticIndex；官方 UI 未使用，含义未知 |
| func[14:17] | 自定义颜色 RGB（仅自定义等使用固定颜色的模式有意义） |

- 逐键 RGB 只在主灯模式为 **0（自定义）** 时生效，其它模式会被固件忽略。
- 全彩开启时固定颜色不生效，这是官方行为。
- 光谱循环（值 1）和百花（值 5）强制全彩，自定义颜色不可用；界面隐藏全彩开关并禁用取色器。
- 阶梯（值 2）和静态（值 3）没有速度参数，界面隐藏速度行。
- CLI 的 light 命令只写主灯模式/亮度/速度/颜色与箱灯模式/亮度/速度/颜色；direction、monochromaticIndex 只读不写。

### 7.3 箱灯（侧灯）

| 字段 | 含义 |
|---|---|
| func[24] | 箱灯模式：0 波浪 / 1 光谱循环 / 2 常亮 / 3 呼吸 / 4 熄灭灯效 |
| func[25] | 箱灯亮度 0-100 |
| func[26] | 箱灯速度 raw 0-4；GUI 显示百分比 = raw/4*100（0/25/50/75/100%），CLI --sidelight-speed 直接写设备 raw 值 |
| func[27] | 侧灯全彩开关 |
| func[28] | 侧灯预设颜色索引 |
| func[29:32] | 侧灯 RGB |

CLI 目前暴露箱灯模式、亮度、速度、颜色；箱灯全彩开关已在 GUI 提供并写入 func[27]，CLI 暂未提供单独开关。

- 箱灯界面按官方选项给出 5 个模式按钮，并按模式显示/隐藏亮度、速度、颜色：波浪/呼吸有速度，常亮无速度，熄灭隐藏全部参数。
- 箱灯光谱循环模式强制开启侧灯全彩（func[27]=1），自定义颜色不可用；界面隐藏箱灯全彩开关。

~~~bash
python n68.py light --mode 13 --brightness 60 --speed 2 --color 114,46,209 --apply
python n68.py light --sidelight-mode 2 --sidelight-brightness 40 --sidelight-color 60,126,255 --apply
python n68.py perkey 9 --color 255,0,0 --apply
python n68.py perkey --dump
~~~

## 8. 性能、防抖与全局开关

轮询率（func[4] 低 4 位）与防抖（func[7] 高 3 位）由 perf 命令读写：

| 轮询率 | raw | 状态 | 防抖 | raw | 状态 |
|---|---|---|---|---|---|
| 8K | 1 | 已实测 | Low | 0 | 已实测 |
| 4K | 2 | 已实测 | Middle | 1 | 已实测 |
| 2K | 3 | 已实测 | High | 2 | 已实测 |
| 1K | 4 | 已实测 | | | |

- **修改轮询率会触发 USB 重枚举**：设备会短暂断开再重连，这是正常现象；CLI 会提示并自动重试读回校验。写 perf 后如果读回 UNKNOWN，重新插拔后执行 python n68.py info 即可确认。
- 防抖 Low / Middle / High 三档均已实测（v0.17、v0.18）。
- --tick 写 func[4] 高 4 位（0-15），具体含义尚未完全解出，不建议随意改动。
- 全局开关：
  - flags --bottom-optimize on|off -> func[7] bit1，断触优化；
  - flags --full-color on|off -> func[12] bit0，全彩开关。

## 9. DKS（动态键程）

DKS 块每个槽位 24 字节（0x18），keymap 条目为 90 <槽位> 00，最多 32 个槽位。

| 偏移 | 内容 |
|---|---|
| [0:4] | 4 个深度点：按下① / 按下② / 抬起① / 抬起②，单位 0.1mm |
| [4:9] | 动作 1：3 字节动作 + uint16 LE 的 10 位区间掩码（bit0-bit9） |
| [9:14] | 动作 2：同上 |
| [14:19] | 动作 3：同上 |
| [19:24] | 动作 4：同上 |

- 官方默认深度：10 / 35 / 35 / 10 -> 1.00 / 3.50 / 3.50 / 1.00 mm。
- 区间轴：4 个深度点等距，bit0 / 3 / 6 / 9 分别对应第 1 / 2 / 3 / 4 个深度点，中间 bit 为 1/3 细分。
- 官方 UI 只暴露 4 个深度区间列，每列固定对应一组掩码位：0x003 / 0x018 / 0x0C0 / 0x200；方向没有硬性要求（固件只认掩码位），GUI 支持双向拖拽并自动归一化。
- 官方标准掩码：0x0003 / 0x0018 / 0x00C0 / 0x0200（每个动作占据从自己那个深度点到下一点之前的区间）。
- **掩码全 0 = 没有任何触发区间 = 该键失灵**。官方 App 新建 DKS 后必须手动拖红条，原因就在这里。
- 实测行为（标准掩码 + 默认深度）：按下 -> 动作 1，按到底 -> 动作 2，抬起一点 -> 动作 3，完全松开 -> 动作 4。
- bind-dks 新建槽位时使用官方标准掩码和默认深度，生成的 DKS 与官方手动配置好的等效；修改已有 DKS 槽位时会保留原有掩码与额外字节，只替换深度和 4 个动作。
- --depths 可自定义 4 个深度（逗号分隔，单位 mm；驱动会校验 0.0-25.5mm，超范围直接报错，不会回绕）。
- --masks 可自定义 4 个 10 位区间掩码（0..0x3FF，逗号分隔），用于编辑非标准红条；不传时使用官方标准掩码。

~~~bash
python n68.py bind-dks 9 Q W E R --apply
python n68.py bind-dks 9 Q W E R --depths 1.0,2.5,3.0,1.0 --apply
python n68.py adv
~~~

## 10. 轴体（开关型号）

travel 条目 byte0 低 5 位 = 当前轴体，高 3 位 = 出厂轴体。官方枚举：

| 值 | 型号 | 值 | 型号 |
|---|---|---|---|
| 1 | 磁白轴 | 8 | 禾金磁王轴 |
| 2 | 磁玉轴 | 9 | 磁玉电竞Pro轴 |
| 3 | 万磁轴 | 10 | 万磁Gaming |
| 4 | 封底磁银轴 | 11 | 万磁王轴 |
| 5 | 磁玉轴Pro | 12 | 磁神轴 |
| 6 | 磁皇轴 | 13 | 幻神轴 |
| 7 | 天王轴 | 14 | 极光磁轴 |

- NANO68 机型把枚举 4 显示为"封底磁银轴"，把 6 显示为"磁皇轴"。
- NANO68 界面可选值：2 / 4 / 6 / 7 / 9 / 10 / 11 / 14。
- 修改轴体：python n68.py set-shaft 9 磁玉轴 --apply（也可直接写数字）。
- 改轴体后建议重新校准；驱动提供 cal start/finish/status 与 GUI 校准页（数据固件不可读）。
- GUI 按键页已支持换轴：选中键 → 轴体下拉（NANO68 可选 2/4/6/7/9/10/11/14）→「应用轴体」，写入后回读校验；底层接受 0-31 的隐藏编码（CLI set-shaft 也可直接写数字）。
- 轴体只写 travel 条目 byte0 低 5 位；官方轴体元数据表给出总行程：磁白 4.0、磁玉 3.3、封底磁银 3.7、磁皇/天王/磁玉电竞Pro/万磁Gaming/万磁王/极光 3.4mm。驱动按该键编码查表显示，不再固定 4.000mm。


## 11. FN 功能键

编码：keymap 条目为 F0 <code> <code1>（type=0xF0）。0xFE / 0xFF 的 code1 = 目标层号（0-3）。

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

- bind-fn 的 code 参数可直接写中文名，如 亮度+、灯效模式循环、切层、FN层(按住)、锁Win、无冲、恢复出厂 等；也可写十进制数字（如 8）。注意命令不解析十六进制写法。
- 0x08（长按恢复出厂）是危险操作，必须额外加 --force 才会写入。
- bind-fn 默认层 1；写别的层用 --layer。

~~~bash
python n68.py bind-fn 30 亮度+ --layer 1 --apply
python n68.py bind-fn 61 恢复出厂 --layer 1 --force --apply
python n68.py bind-fn 62 FN层 --code1 2 --layer 1 --apply
~~~

## 12. 媒体键与鼠标键

### 12.1 媒体键/浏览器键

编码：keymap 条目 30 <usage 低字节> <usage 高字节>，usage 为 16 位小端。官方 20 个 usage 已核对：

| 名称 | usage | 名称 | usage |
|---|---|---|---|
| 亮度+ (brightness_up) | 0x6F | 邮件 (mail) | 0x18A |
| 亮度- (brightness_down) | 0x70 | 主页 (home) | 0x223 |
| 播放器 (media_player) | 0x183 | 搜索 (search) | 0x221 |
| 停止播放 (stop) | 0xB7 | 刷新 (refresh) | 0x227 |
| 播放/暂停 (play_pause) | 0xCD | 收藏夹 (favorite) | 0x22A |
| 上一首 (prev) | 0xB6 | 网页停止 (web_stop) | 0x226 |
| 下一首 (next) | 0xB5 | 网页前进 (web_forward) | 0x225 |
| 静音 (mute) | 0xE2 | 网页后退 (web_back) | 0x224 |
| 音量- (vol_down) | 0xEA | 计算器 (calculator) | 0x192 |
| 音量+ (vol_up) | 0xE9 | 我的电脑 (my_computer) | 0x194 |

中文名和英文名都可直接作为 bind-media 的参数。

### 12.2 鼠标键

编码：keymap 条目 20 <code> <button>。

| 按键 | code | button |
|---|---|---|
| 左键 left | 0x01 | 0 |
| 右键 right | 0x02 | 2 |
| 中键 middle | 0x04 | 1 |
| 后退 back | 0x08 | 3 |
| 前进 forward | 0x10 | 4 |

注意：是 [0x20, code, button] 三字节，第二个字节是按键位掩码、第三个字节是按钮序号；旧文档把它写成 [0x20, bit, 0] 的说法已废弃。

~~~bash
python n68.py bind-media 9 音量+ --apply
python n68.py bind-mouse 10 后退 --apply
~~~

## 13. 宏

~~~bash
python n68.py macro list
python n68.py macro write 1 --steps "down:A:49,up:A:1150,down:B:61,up:B:978" --apply
python n68.py bind-macro 9 1 --apply
~~~

宏区格式（0x400 字节）：

- 0x00-0x13：10 个 uint16 LE，表示 M1-M10 的起始偏移；
- 0x14-0x15：第 11 个 uint16 LE，表示数据结束指针；
- 0x40 起为步骤数据；
- 每步固定 4 字节：[延迟 ms，uint16 LE][flags][keycode]；
- flags：bit7 = 最后一步结束标志，bit6 = keyStatus（1=按下，0=抬起），bit0-4 = type（普通键 type=2；keycode 为 0xE0-0xE7 的修饰键时 type=1）；
- 因此按下 = 0x42、抬起 = 0x02、最后一步抬起 = 0x82；修饰键对应 0x41 / 0x01 / 0x81；
- 每个宏长度 = 4 × 步数，**没有额外的对齐或补位**；数据区总上限 0x3C0（宏区 0x400）。

### GUI 宏录制（v0.45）

1. 宏页选择 M1-M10，点「录制宏」（如果编辑区已有步骤会确认是否清空）。
2. 录制期间临时打开 debugMode、关闭背光；正常敲击键盘，按键的按下/抬起与实际间隔会按顺序追加为步骤。
3. 点「停止录制」（停止前请松开所有按键），步骤留在编辑区可继续增删/改延迟。
4. 点「保存宏」写入设备（回读校验）；再在高级键页把按键绑定到该宏。

说明：录制复用 0xA0 实时报告，按行程阈值 1.0mm 判定按下、0.2mm 判定抬起；修饰键会按 HID 修饰键码记录；Fn/媒体/鼠标类动作无法用单键码表示，录制时忽略。停止录制后自动关闭 debugMode 并恢复原亮度。

### 空宏保存保护（v0.47）

- 保存或清空一个本来就是空的宏时，不再重写整个宏区（返回 skipped=True），避免把官方/工厂的空槽排版改成我们自己的紧凑排版。
- 只有真正编辑非空宏、或清空非空宏时才写设备。
- 全量备份还原仍按原始字节写回，官方排版可完整保留。

keymap 绑定条目为 70 <宏序号 0-9> 00。

官方 UI 的宏步骤只有"按下 / 抬起 / 持续时间"三种语义，没有 tap 或延迟步骤类型；CLI 的 --steps 也只接受 down:KEY:ms 与 up:KEY:ms，可用 down+up 近似 tap。

## 14. 高级键（SOCD / RS / OKS / TGL / MT）

这些按键由"keymap 条目 + 高级键数据块"共同组成，每类最多 32 个槽位。unbind 会释放对应槽位并清理搭档键状态。

| 类型 | keymap 条目 | 数据块 |
|---|---|---|
| SOCD | 94 <MT槽位> <搭档键序号> | 两个 MT 槽位各存交叉动作：槽位1 = 动作A+动作D，槽位2 = 动作D+动作A；另在 travel[byte1] 高 4 位写优先级 2 / 1 |
| RS | 93 <MT槽位> <搭档键序号> | 与 SOCD 相同的双 MT 槽位交叉动作，没有 travel 优先级字段 |
| OKS | 95 <MT槽位> <搭档键序号> | 同上 |
| TGL | 91 <槽位> 00 | TGL 块中 3 字节动作 |
| MT | 92 <槽位> <按住时间> | MT 块中 6 字节：单击动作 3 字节 + 长按动作 3 字节；按住时间 raw = ms / 10（官方范围 10-1000ms，raw 1-100） |

- 动作统一为 3 字节：type=0x10 时是 [0x10, 修饰位, 键码]；SOCD/RS/OKS/TGL/MT 的键位对都在同一层内按 KEY1、KEY2 定位。
- bind-mt 默认自动找第一个空 MT 槽位，--delay 使用毫秒（10-1000，默认 10），写入时除以 10；可用 --slot 指定。bind-tgl 同理。SOCD/RS/OKS 需要两个空 MT 槽位。
- SOCD/RS/OKS 的"行为模式"：已解出——SOCD 模式存在 travel 条目 byte1 高 4 位（socdPriority）：0=最后输入优先、1=绝对按键1优先（搭档 2）、2=绝对按键2优先（搭档 1）、3=抵消；bind-socd --mode last|key1|key2|neutral（已真机验证：官方界面显示抵消模式）。RS/OKS 没有模式 UI。
- bind-socd / bind-rs / bind-oks 命令的首个 IDX 目前只是兼容占位，实际按键由 KEY1、KEY2 决定。

## 15. 协议要点

- 配置通道：HID 集合 usage page 0x01 / usage 0x00（接口 MI_01），USB 上每次传输 65 字节 = report id 0x00 + 64 字节 payload。
- 请求帧（64 字节）与应答帧：

| 偏移 | 请求 | 应答 |
|---|---|---|
| [0] | 0x55 | 0xAA |
| [1] | 命令号 | 命令号回显 |
| [2] | key / 索引 | key 回显 |
| [3] | 校验和 | 校验和 |
| [4] | 长度 | 长度 |
| [5] | 地址低字节 | 地址低字节 |
| [6] | 地址高字节 | 地址高字节 |
| [7] | 保留 0 | 保留 0 |
| [8:64] | payload（最多 56 字节） | 数据 |

- **地址是小端**：低字节在 [5]、高字节在 [6]，请求与应答都是。旧文档把它写成高字节在前的方式是错误的。
- **校验和 = sum(frame[4:64]) & 0xFF**：从 [4] 到 [63] 共 60 字节（含长度、地址和 payload），校验和字节本身 [3] 不参与。请求和应答都按同一规则计算。
- 读多字节块按 ≤56 字节分帧；写块同样按 ≤56 字节分帧（官方 56 字节为 0x38）。
- 常用命令：0x01 高速通信开始、0x02 结束、0x03 GetInfo、0x04 GetBase、0x05/0x06 Get/SetFunc、0x07/0x08 默认/当前键位矩阵、0x09 SetUseKeyMatrix、0x0A/0x0B 逐键灯效、0x0C/0x0D 宏、0xA0/0xA1 行程、0xA2/0xA3 DKS、0xA4/0xA5 MT、0xA6/0xA7 TGL、0xF1/0xF2 应用块。
- **0xA0 有两种用途**：命令 0xA0/0xA1 是行程块读/写；设备主动推送的实时调试帧也以 0xA0 开头（payload[0]=0xA0，无 0xAA 应答头/命令回显），供校准页实时行程使用。
- keymap 条目固定 3 字节：[type, code, code1]。type=0x10 普通键（code 为修饰位、code1 为键码）；0x20 鼠标键（[0x20, 按键位掩码, 按钮序号]，见 §12.2）；0x30 媒体/浏览器键（[0x30, usage 低字节, usage 高字节]，见 §12.1）；0x70 宏；0x90 DKS；0x91 TGL；0x92 MT；0x93 RS；0x94 SOCD；0x95 OKS；0xF0 功能键；0xFF 空。

更完整的帧样本、命令表和历史勘误见 [REPORT.md](REPORT.md)。

## 16. 多配置档

- 固件 1.10 的 NANO68 **没有设备侧多配置档**：GetBase（0x04）不返回档位信息，按 configIndex=1 读取的块全为 0。
- 官方网页端侧边栏的“配置文件”是**浏览器端存储**，切换时把整份配置写回设备，不是设备内切换命令（v0.18/v0.19 实测）。
- 因此本地实现的多档等价于“dump / restore-all 文件”；驱动只操作配置档 0。
- 早期文档“多配置档写入未实现/未解”的结论已废弃。

## 17. 图形界面（PySide6 + QML）

~~~bat
install.bat       :: 首次安装依赖（PySide6-Essentials + PyHuskarUI + loguru + colorama）
start.bat         :: 启动 LibreLions
~~~

技术栈：PySide6 6.11+（Qt for Python，LGPLv3，实测 6.12）+ QML + PyHuskarUI 0.7（Ant Design 风格，Apache-2.0）；界面源码在 app/ 下（app/backend.py 桥接 n68.py，app/qml/ 为页面，pages 11 个页面文件 + components 11 个组件），i18n 相关：app/i18n.py（T() 与 QML i18n 桥）、app/translations/（librelions_en_US.ts/.qm）、tools/build_i18n.py（提取/编译）。当前结构：

- **设备选择页（首页，v1.07 起；v1.111.0 多设备）**：设备卡片与连接状态、刷新设备、进入配置；支持可选本地官方产品图与自定义设备名；无设备时显示空状态并每 5s 自动等待接入，配置页断连会提示并返回首页。空状态（未找到兼容键盘）内容整体上移 24px（`verticalCenterOffset: -24`）。多设备：由 `backend.devices` 驱动 —— 0 台空状态、1 台保持 480×410 居中大卡、多台响应式 Flow（宽 2 列 / 窄 1 列 + 纵向滚动）；`DeviceCard` 展示名称/型号/固件/序列/连接态，active 高亮 +「当前设备」角标，断连卡变暗不可点；点击非 active 卡先 `selectDevice(id)`，成功才进入配置页；页头按真实 connectedCount 显示连接数（全断显示「未连接设备」）。右下角齿轮打开设置层。
- **改键**：68 键键盘图（4 层切换、单键选择）+ 右侧「键盘按键/系统/宏/灯效/扩展」分类键值网格 +「恢复默认键值」（带确认框，只恢复当前键默认值）。
- **灯效**：主页面主灯模式/亮度/速度（5 档吸附并显示百分比）/全彩/自定义颜色/箱灯；子页「自定义键灯」逐键 RGB（可多选）。每次进入灯效页重置为设备当前状态（丢弃未保存编辑，且不主动 refresh）；有未写入修改时离开页面（含切子页）会弹「配置未保存」对话框。窗口最小、内容可滚动时，重新进入页面会自动滚回顶部（`onVisibleChanged` 在 syncFromDev/清 dirty 后置 `pageFlick.contentY = 0`）。
- **行程**：主页面行程/RT/死区编辑 + 每键 RT 开关/连续 RT/换轴 + 全局断触优化 + 实时预览；子页「性能」轮询率/防抖。「应用性能设置」走 `applyPerfAsync` 后台线程（切换轮询率等待 USB 重枚举期间界面不冻结，忙碌遮罩/阶段文案持续更新，`operationFinished` 收尾）。
- **高级键**：键盘图上选键，图形化编辑 MT / DKS / TGL / RS / OKS / SOCD / 宏绑定。DKS 区间 1-4 格保留浅灰底（`colorFillQuaternary`）但无常驻边框（`border.width=0`）；选中/拖选时显示主色块 + 白色数字，拖选逻辑不变。
- **宏**：M1-M10 步骤编辑（按下/抬起、按键、延迟，支持增删/上下移动/保存/清空与键盘录制）。每次进入宏页先把选中槽位重置为 M1（返回宏页不再停留在上次选中的 M2-M10），再静默重读设备（`readMacrosQuiet()`，不闪全屏加载遮罩）并重置选中宏步骤；显式「重新读取」仍走普通读取并显示加载提示；有未保存修改时离开页面或切换 M1-M10 会弹「配置未保存」对话框。v1.106：最小窗口下向下拖拽步骤卡片不再消失（拖拽命中层固定在列表视口左侧，不随 delegate 回收）；拖拽结束后自动定位到插入位置（`positionViewAtIndex(..., ListView.Center)`）；「清空列表」只清空当前编辑列表并标脏、不写设备（toast「已清空编辑列表（未写入设备），点「保存宏」后生效」），保存宏时才真正写设备。
- **校准**：官方流程校准页（实时上报开关、开始/保存、键盘图实时按压深度）。
- **配置**：本地配置管理（命名保存/应用/重命名/删除/导入导出）、板载配置匹配与「板载配置·未备份」提示、整份备份/还原（还原前自动保存 pre-restore 快照，restore 前做 VID/PID 校验并失败自动回滚）。底部「恢复出厂」卡片（透明背景 + colorBorder 细边框、正常标题色；按钮为小号（sizeHint small）全称「恢复出厂设置」）：仅设备连接时可用；强调色固定红色 #E5484D（hover #F06A6A / active #C93C42，白字，不跟随主题强调色）；点击为两步确认——第一步「恢复出厂设置」说明（红色「继续」/「取消」），第二步「二次确认」提示「清空之后，校准数据不可从备份中应用，是否真的要恢复出厂？」（红色「确认恢复」「取消」），只有第二步确认才调用 `backend.factoryResetAsync()`（后台线程执行「备份→发送 0xEE→等待设备恢复→回读」，`operationFinished` 收尾；先自动备份再发送 0xEE）。
- **设置（全屏层，不占侧栏）**：界面设置（主题/配色改为两个 LSegmented 分段选择器：主题 3 段浅色/深色/跟随系统、配色 3 段默认紫/跟随系统/自定义（均 block 等宽铺满；轨道 colorFillSecondary 灰色、选中胶囊 colorPrimary 白色文字）；「默认紫」把主色设为 #722ED1 并持久化 `accentMode="default"`，跟随系统=system、自定义=custom；右侧颜色选择器仅自定义模式可用且改为「关闭后提交」——拖动只更新面板，关闭取色器才调用 `themeBridge.setCustomAccent` 一次；切换主题/配色时显示全窗「应用中…」无转圈遮罩（先让遮罩绘制 30ms，再执行主题重算，40ms 后关闭；仅该遮罩无转圈，常规设备忙碌与初始加载仍带转圈）；语言下拉由 i18n 桥驱动：简体中文（默认）/ English，`clearEnabled:false`；选当前语言直接忽略，选另一语言只保存 `uiLanguage` 并**立即自动重启到主页**（释放单实例锁 + 新进程；不现场 retranslate、配色字段保持不变；失败时 toast 提示手动重启））与关于；每次打开都回到「界面设置」。关于页版权卡显示「项目许可证：Apache License 2.0」，并新增「开源许可声明」按钮：打开独立 LModal（info tone，约 940 宽，左侧 9 个第三方项目、右侧只读等宽许可证全文，可滚动，单按钮「关闭」），读取仓库许可证文件、离线可用。关于卡另有醒目许可声明：PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项（另可 Qt 商业许可），本项目选择 LGPL-3.0 并按动态链接使用；Qt 库按 LGPL-3.0 使用，共享库独立可替换。许可窗口的 Qt/PySide6 条目正文前有「合规提示（PySide6 三选一许可；本项目选择 LGPL-3.0 动态链接）」块：列出三种许可选项与本项目选择，并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文（含著作权人说明、可替换库说明、qt.io/code.qt.io 链接）。许可窗口右侧文本区支持右键菜单（PyHuskarUI `HusContextMenu`，小号样式）：「复制 / 全选」，无选中时「复制」置灰、已全选时只显示「复制」，复制写入剪贴板、全选可用，菜单夹取在文本区内；左侧框选/滚动/Esc 关闭不受影响。Qt/PySide6 版权措辞为「版权归各自的著作权人所有，详见其源码文件头部声明」。许可文本区选中文字：亮色模式为白色 #ffffff（叠在品牌主色 60% 选区上提高可读性），暗色模式保持主题默认选中文字色 #f3f3f3（非纯白）；边框始终为对应主题灰色（亮 #26000000 / 暗 #26f3f3f3，即 `HusTheme.Primary.colorBorder`），hover/focus/选中文本时不再变主题主色；选区底色、右键菜单、左键框选、滚动、Esc 均不变。切换左侧条目时销毁并重建右侧文本查看器（新实例天然 contentY=0、无滚动/渲染残留，彻底避免滚动后切换条目的白屏；同一条目重复点击保留用户滚动，不同条目即使文本相同也重建；重开窗口首项同样重建）。重建期间文本区显示无边框/无背景的小号「加载中…」占位（18px 主色旋转图标 + 12px colorTextTertiary 文字），至少显示 80ms；新查看器 opacity 0→1 160ms OutCubic 淡入（关闭动画时直接显示），旧实例先销毁避免双影；快速连续切换用代次校验丢弃旧 Timer；占位+淡入总过渡约 0.24–0.34s。
- **下拉框清除规则（v1.102）**：全项目 16 个 HusSelect 按「空状态是否合法」分类——8 个保留 ×（可清空/未选是合法状态：高级键 MT 单击/按住目标、DKS 动作 0-3、TGL 切换目标、宏步骤按键），8 个 `clearEnabled:false`（只显示向下箭头：高级键类型、SOCD 模式、宏编号 M1-M10、轴体型号、宏步骤方向、轮询率、防抖等级、语言）；另修复 AdvancedPage 用户点选/清除后 currentIndex 绑定断开不跟随页面状态的问题（`syncFormSelects()` 命令式回写）。v1.103 起 8 个可清除下拉改用 LSelect：右侧增加透明清除命中层（整行高度、宽约 30px/按控件宽度自适应，仅当有值且悬停时生效），点击等同原清除（currentIndex=-1 + clickClear），× 图标不易点的问题得到缓解。
- **键盘测试（全屏覆盖层，不占侧栏，v1.83 起；v1.86 入口/提示细节调整）**：主页右下角、设置齿轮左侧 12px（同一行）的「键盘测试」pill 按钮进入，pill 样式不变（1120×720 不重叠）；主标题「键盘测试」+ 副标题「按下键盘上的按键进行测试。」整体右移 14px（与面包屑视觉对齐）。每次重新进入测试页会清空上次测试内容（当前按下 / 最大同时 / 累计次数 / 已测试键 / 最近按键 / APM 全部归零，复用 clearAll；隐藏时仍只清按下防卡键，焦点变化不会误清空）；键盘图为固定物理布局（`backend.testLayout()` 只读读取 app/layout.json，不依赖设备 keymap / labels），未连接设备也能正常显示与测试（可测键固定 67，@FN 显示为「FN」）；只捕获本机窗口的按键事件，不产生任何设备 I/O、不与键盘通信：按下键帽缩小（scale 0.93）并高亮、松开回弹，键位三态（按下 / 已释放 / 未测试）；「统计」面板显示当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键与 APM（3 秒，最近 3 秒按下次数 × 20），可一键清空；黄色提示三行：部分按键可能由硬件处理而无法被捕获 / 更改过绑定的按键可能无法被正常捕获 / 测试时需窗口在前台（本页只读本地按键，不与键盘通信）。页面无右上角「返回首页」按钮，点左上角「首页」面包屑或标题栏首页按钮关闭；Esc 不退出，作为可测试按键被捕获并计入统计；与设置层互斥。
- **未保存保护（v1.89，灯效/宏）**：离开前拦截并记录本来要去的目标（侧栏页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位切换），三按钮「留在此页」「放弃并离开」「保存并离开」（保存为主色）；保存并离开调用页面 savePending（灯效 applyLight / 宏 writeMacro），成功才跳转，失败留在当前页并保留未保存状态；点当前页/同宏槽位、设备断开回首页不弹窗；显式「重新读取/刷新」按钮仍是直接重置语义。
- **弹窗（v1.91 起；v1.92 补充「先关闭再执行」）**：全软件弹窗统一使用 `components/LModal.qml` 外壳（继承 HusModal）：语义 tone 决定标题图标（none / info / warning / danger），副标题统一走 `description`，底部按钮统一为 [取消] [次操作] [确认(主色)]，按钮均 `focusPolicy: Qt.NoFocus`；输入型弹窗无图标、body 只放输入控件；确认后先无动画关闭弹窗（`LModal.closeForWork()`），再在事件循环下一拍执行设备写入/跳转，避免与全局忙碌遮罩同屏。
- **忙碌遮罩（v1.93 起；v1.105 修正转圈范围）**：BusyOverlay 改为 Overlay 层 Popup，覆盖整个窗口（含自绘标题栏），忙碌期间拦截标题栏/窗口按钮的 QML 点击；初始加载同样覆盖整窗，颜色/旋转图标/文案不变。转圈规则：只有主题/配色「应用中…」遮罩不带转圈（`showSpinner = !applyingAppearance || initialLoading`），设备读取/写入等常规忙碌与初始加载都保留转圈。已知限制：HusWindow 原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口（QML Overlay 拦不到原生命中），按钮点击已被拦截。

本地配置档在 `%LOCALAPPDATA%\LibreLions\profiles\<设备 ID>\`，主题/强调色在 `ui-settings.json`（themeMode/accentMode/customAccent，默认深色）；pre-restore 快照与日志也在 `%LOCALAPPDATA%\LibreLions\` 下。界面截图见 docs/ui-*.png（37 张，含 14 组浅/暗配对与 ui-main 等状态图）。

已知限制：长操作（性能应用 / 恢复出厂）已改为后台 QThread 执行；普通读取/写入（非长操作）仍在 GUI 主线程同步执行（单次约 0.3-1s），backup/restore 仍同步（GUI 暂无入口）。

### 多设备与硬件抽象层（HAL，实验性，v1.111.0）

> 状态：**实验性**。单台真机 + fake/patched 多设备离线测试已验证；本机没有第二把实体键盘，真机双设备并发/热插拔时序尚未验证。设计细节与接口见 [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)。

- 多设备首页：`backend.devices` / `deviceCount` / `activeDeviceId` / `selectDevice` / `refreshDevices`；DeviceLanding 由设备列表驱动（0 台空状态 / 1 台 480×410 居中大卡 / 多台响应式 Flow 2 列→1 列 + 滚动），新增 `DeviceCard.qml`；点击非 active 卡仅当 `selectDevice` 成功才进入配置页，active 高亮 +「当前设备」角标，断连卡变暗不可点；页头按真实 connectedCount 显示连接数（全断「未连接设备」）。
- 每设备独立配置/profile：切换 active 时 backend 重新读取该设备状态；profile 目录与设备名仍按真实 `_device_uid`（`serial:sha1(path)`）区分；现有页面/面包屑只使用 active backend，不需要额外设备参数。
- HAL/适配器（`app/devices/`）：`descriptor.py`（DeviceDescriptor/DeviceCapabilities）、`base.py`（KeyboardAdapter：matches/enumerate/probe/open）、`nano68_adapter.py`（NANO68 量产实现）、`registry.py`（注册表/enumerate/probe/adapter_for）、`fake_adapter.py`（离线 fake，仅测试）；backend `_device_session` 走 `registry.adapter_for(path).open(path)`，n68.py 只在 session 内部处理 HID 协议。**当前统一的是 discovery/identity/session 边界**：NANO68 的 remap/lighting/travel/advanced/macro/calibration 等功能语义已在 v1.113.0 迁入 `features/nano68/` providers（backend 只编排）；capabilities 自 v1.112 起驱动 QML 门控（旧后端全显示、缺失细分回退粗根）。新增型号目前可被发现/选择/打开 session，并已有 NANO68 provider 可参考，但第二型号全功能未完成、**仍不能说「适配器即插即用全功能支持」**，需要为该型号实现 providers。
- 可靠性（评审后已修）：`selectDevice` 读状态失败回滚旧 active；active 拔出后 2 次 poll 触发 failover 到其它 present 设备（无其它则清空）；USB path 重枚举用 serial（其次 uid）重新绑定，applyPerf 回读/restore 等待跟随新 path；同路径换机在 absent→present 时清 identity 重 probe；非 active 长期不在卡按扫描 TTL 清理。设备锁已改为**按物理设备**（v1.111.1）：per-device named mutex（serial 优先，无 serial 用 path hash），不同键盘可并行、同一把键盘串行；`N68_DEVICE_LOCK_NAME` 可强制所有设备共用一把锁（测试/兼容），`device_lock()` 默认产品级锁仅保留为 legacy/test helper。**UID 稳定化（v1.111.2）**：serial 非空时 uid = `serial:<serial>`（换 USB 口/重枚举不变）；serial 为空时用 `no-serial:<sha1(lower(path))[:12]>`（预期 path 依赖）；首次识别 active 设备时自动迁移旧格式数据——旧 profile 目录在新不存在时 `os.replace` 原子移动、`devices.json` 旧 uid 名称在新无名称时改名；新旧冲突保留新、旧目录/键不删，失败仅记日志不影响连接，重启后无旧目录即 no-op。**选择语义（v1.111.3）**：不再自动 failover/自动选设备——active 被拔掉（2 次 poll，同 serial 重枚举可 rebind 除外）只清空 active 并回首页，用户自己点卡片；`refresh`/`refreshDevices`/启动/回首页在无 active 时不自动选、不读任意键盘；`selectDevice` 失败时 previous 仍在则恢复 previous、previous 也不在则清空（绝不切到别的），QML 留在主页并 toast。**重复 serial（v1.111.3）**：HID serial 只是 USB 描述符字符串，不保证唯一（真机 observed `2024-04-25` 像批次/日期）；多设备 present 检测到同 serial 时该设备使用路径限定 effective uid `serial:<serial>#p:<sha1(path)[:8]>`，卡片 uid/名称/profile 目录互相隔离并带 `identity_ambiguous` / `identityWarning`，每个重复 serial 只 warning 一次；冲突出现/消失时 active 的 serial-only profile/名称往返迁移，历史共用目录无法拆分时保留并 warning。
- 验证方式：tests/run_tests.py 的 66 项多设备/HAL 测试全部用 fake adapter/patched registry（不是真机双设备）；单真机 `--selftest` 通过（0 QML warning/0 ERROR）。多设备截图 ui-devices-multi*.png 来自 fake harness，docs 共 44 张。

### 功能抽象 Phase 1（NANO68 9 域 provider 已迁移，v1.113.0）

> 状态：**Phase 1（NANO68 功能实现已迁入 providers）**。backend 只保留编排/策略；第二型号全功能、真实双设备仍未完成（CanonicalState 已于 v1.115 完整投影，见下方架构补全节）。

- providers：新增 `app/devices/features/nano68/`（约 2476 行）——`Nano68Features`（DeviceFeatures 注册表 + session/raw-HID 工厂）+ 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，均为 stateless，session 由 backend 传入）；catalogs（mode/side/shaft/key-option/label/layout）从 backend 迁出；`Nano68Adapter.features(path)` 返回真实 facade，FakeAdapter 支持 features/raw_hid。
- backend 4837→4270 行：`_read_state_data`/applyLight/perkey/applyPerf/setKey/travel/shaft/advanced bind/macros/calibration/backup/restore/factory 的协议/字节实现迁走；保留 busy/异步/路径重绑/回读校验/事务回滚重试/本地 profile/阈值/消息编排，旧私有 helper 保留同名 shim（委托 provider/catalogs）。
- 仍保留的 n68 接触点（诚实）：无 adapter 时 `Nano68/Hid` legacy fallback、`_device_hid` legacy、n68.decode_action/RATE_NAMES 文案、load_dump/save_pre_restore/dump_to_dict/config_fingerprint 本地数据工具、set_io_observer；高级键/restore 极端失败回滚与路径重绑编排仍在 backend；CanonicalState 仍骨架、未全量替代 dev flat map。
- QML/i18n：DeviceCard 显示 identityWarning（重复 HID serial 路径限定身份提示），DeviceLanding 传入；能力守卫消息改为 `T("当前型号不支持该功能")` 并有英文翻译；新增「未连接请先选键盘」「多台设备共用 HID serial」等 3 条翻译（TS 4311 行/770 条、qm 92533 字节）。
- 测试 384（原 283 + 101：provider/路由/契约/golden 黄金向量）。i18n 17、visual 39 不变；单真机 selftest 0 QML warning；qmllint 0 syntax。
- 规模：backend 4270 行、features/nano68 2476 行（catalogs 467、providers 1844、features+init 165）、tests/run_tests.py 5219 行/384 项、app/devices 共 4064 行；n68 3051、main 323、QML 10440（Main 954 + 11 页面 6992 + 12 组件 2474 + qmldir 20）、TS 4311/770、QM 92533、docs/ui 39。
- 剩余/风险：无第二型号/第二真机；真机双设备/热插拔时序未验证；CanonicalState 全量投影未做；backend 旧 shim/路径回滚编排仍在；QML 仍有型号常量硬编码；能力守卫只对非 NANO68 fake 子集可见；锁/GUI 单 active/重复 serial 冲突身份等限制延续 v1.111.x。
- 已知限制：无第二把真机（fake/patched 验证，真机双设备时序未验证）；锁按 serial/path 分设备后不同键盘可并行、同键盘串行，但 GUI 仍是单 active 门面；无 serial 设备重枚举会换锁（`N68_DEVICE_LOCK_NAME` 可强制单锁）；`device_lock()` 默认产品锁仅 legacy/test helper；serial 设备 UID 稳定并自动迁移旧 profile/名称，但重复 serial 无法完美区分——冲突出现/消失时 effective uid 会变化、历史共用数据无法拆分时保留（仅 warning）；无 serial 设备仍按 path（换口会变）、升级前已换过口可能反推不到旧 uid、旧/新目录冲突时旧不删不合并；NANO68 9 域 provider 已迁移（Phase 1），CanonicalState 已完整投影（Phase 2），但 backend 仍保留 legacy n68 fallback/旧 shim/路径回滚编排；nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；其余 SettingsPage 等（DeviceLanding/Main shell 已迁移）仍扁平、flat fallback 保留）；Pro/Plus 仅实验性白名单且保持可写（无真机验证，写入前备份；Ultra/LL 未白名单）；CanonicalState 已完整投影，nested 视图已迁移 10 页（其余页面仍消费扁平 dev）；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动，剩余型号常量集中在 backend legacy 与 identity/family；capabilities 已驱动 QML 门控，来源仍是适配器/代码静态声明而非设备上报；断连卡 TTL 按扫描次数而非墙钟；设备丢失检测约 2 次 poll（≤5s，只清空不自动切）。

### NANO68 家族与实验性设备（v1.114.0）

> 状态：**Pro/Plus 只是实验性白名单**。协议证据来自本地官方 WebHID bundle（NANO68/Pro/Plus/Ultra 共用官方 Fire controller / Nano68Profile / firmwareMark Nano68，仅 product ID/轴体/主题不同），**没有真机验证**；使用前请先备份，写入风险自负。

- 白名单：base **0x1064**（非实验）；Pro **0x106B / 0x106D / 0x10FF / 0x1100 / 0x110C / 0x113A / 0x1143**（实验性，model `NANO68 Pro`）；Plus **0x1101**（实验性，model `NANO68 Plus`）；未发布/未验证的 Ultra（0x11A1 等）/ LL **不在白名单**。
- n68.py：新增 `NANO68_FAMILY` / `FAMILY_PIDS` / `family_info()` / `is_family_pid()` / `is_experimental()` / `experimental_key()` / `product_id_for_path()`；`device_paths` 接受 family PID；dump 的 PID 跟随实际 path；`Nano68Adapter.matches/handles_path/_descriptor` 按 PID 返回 Pro/Plus 型号；backend restore 校验接受 family PID、读状态保留 family model。
- **写入行为**：Pro/Plus 保持**可写**（不是只读）——9 域 feature facade 完整开放；没有真机验证，写入前请先备份，写入风险自负。
- 卡片与提示：DeviceCard 左上角常驻「实验性」角标（避开右上角 active/×）；进入配置前弹 LModal 警告，动态文案「%1 尚未经过充分测试，部分功能可能无法正常工作，请知悉。」+ HusCheckBox「不再提示」；勾选并确认后写 `%LOCALAPPDATA%\LibreLions\ui-settings.json` 的 `experimentalAcknowledged`（按 model key 分别记录 NANO68 Pro / NANO68 Plus）；不勾选则每次进卡片都提示；角标始终显示（不受 ack 影响）。
- 翻译：新增「实验性 / Experimental」「实验性设备」「警告文案」「不再提示」「该设备」「继续」「取消」等（TS 4363 行/780 条、qm 93597 字节）。
- 测试 400（384 + 16：family whitelist、adapter matches、descriptor model、card experimental fields、ack 持久化按 model、dump PID）。i18n 17；单真机 selftest 0 QML warning；qmllint 0 syntax。
- 规模：n68.py 3138 行、backend 4340 行（85 @Slot / 25 Signal / 11 Property）、ui_settings 103 行、nano68_adapter 133 行、tests 5290 行/400 项、QML 10621（Main 954 + 11 页面 6994 + 12 组件 2653 + qmldir 20）、TS 4363/780、QM 93597、docs/ui 39。
- **诚实限制**：Pro/Plus 无真机验证（官方同 controller 仅为协议证据），写入前备份；Ultra 未发布不白名单；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；双设备真机/热插拔时序未验证；CanonicalState 已完整投影，nested 已迁移 10 页 + shell（其余页面 flat fallback 保留）；Pro/Plus 的轴体/主题差异未逐项验证。

### 架构补全：CanonicalState 与 QML limits（v1.115.0）

> 状态：**CanonicalState 已完整投影**（NANO68 状态读取先构建 canonical，再 to_qml() 生成旧扁平 dev map），QML 的主要 limits/catalogs 已去硬编码；**nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）**（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 直接消费 `backend.canonicalState`；canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量），**MacroPage/ConfigPage 本轮接入（范围有限）**：Macro 取 `canonical.status.ok`/`canonical.limits.macroSlots`（dev 回退），宏数据仍独立走 `backend.readMacros`（canonical 无 macros 段）；Config 取 `canonical.status.ok`/`canonical.capabilities`（dev 回退），profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；**仍未迁移**：SettingsPage 等（DeviceLanding/Main shell 已迁移），flat dev 兼容层保留；backend 仍有 legacy n68 接触点。

- CanonicalState：app/devices/features/api.py 的骨架落地为完整投影，字段 schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra；limits 含 keys=68（layout）、matrixKeys=128（校准矩阵索引空间，与 keys 不同、不要混用）、macroSlots=10；limits.lighting 还含灯效语义数组 mainForcedFullColor [1,5]、mainNoSpeed [2,3]、sideSpectrum [1]、sideUsesSpeed [0,1,3]、sideUsesColor [0,2,3]；to_qml() 生成与旧 info_map **键集/值/顺序完全一致**的扁平 dev map（QML dev 键完全兼容），to_dict() 提供嵌套视图；state provider 构建 canonical 后 info = to_qml()，snapshot 额外返回 canonical；backend 新增 `@Property('QVariantMap', notify=updated) canonicalState` 保存最新 nested `CanonicalState.to_dict()`（`_apply_read_state` 设置，清 active/无状态为空）；Main 给 10 个页面 + shell（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config）传 `canonical: backend.canonicalState`，各页新增 canonical 属性：canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量（LightingPage 优先 `canonical.lighting` 的 mode/brightness/speed/color/fullColor/侧灯与 catalogs/limits；其他页优先对应 canonical.layout/board/limits/slots 等），旧/空 canonical 回退扁平 dev；**MacroPage/ConfigPage 本轮接入（范围有限）**：Macro 取 `canonical.status.ok`/`canonical.limits.macroSlots`（dev 回退），宏数据仍独立走 `backend.readMacros`（canonical 无 macros 段）；Config 取 `canonical.status.ok`/`canonical.capabilities`（dev 回退），profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；**仍未迁移**：SettingsPage 等（DeviceLanding/Main shell 已迁移），flat dev 兼容层保留；backend 的 n68.RATE_NAMES/n68.decode_action 展示辅助已迁到 features/nano68/catalogs.rate_name/decode_action，backend 直接 n68 引用 34→31（剩余主要是 identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback，已记录未清理）；golden 等价测试覆盖读序/device/cal_keymap/config_fp/layout labels/adv/keys 过滤/perkey/slots/board/limits。
- QML limits 去硬编码：RemapPage/AdvancedPage 的 layerNames/层数取 dev.layerNames/dev.limits.layers；LightingPage 的模式/侧灯列表取 dev.modes/dev.sideNames，offIndex/sideOffIndex 与亮度/速度范围取 dev.limits.lighting；Advanced 槽位 total 取 dev.slots；Keys/PerKey/Calibration/TestPage 的 boardW/H 取 dev；MacroPage 宏槽数取 dev.limits.macroSlots（缺省回退 10）、CalibrationPage 深度/状态数组取 dev.limits.matrixKeys（缺省回退 128）；LightingPage 的 mainForcedFullColor/mainNoSpeed/sideSpectrum/sideUsesSpeed/sideUsesColor 取 dev.limits.lighting（缺省回退 NANO68 常量），灯效数量/off/范围仍数据驱动；10 个页面（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config）已迁移 nested canonical（canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量）；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍未迁移、flat fallback 保留。NANO68 缺数据时回退旧常量。像素回归 14 页最大差异 **0.036%**（与未改页噪声同级）。
- 其余收尾功能（v1.115.0）：固件版本提示参数化（firmware_tested；基础 NANO68=1.10 一次性提示，Pro/Plus 为空不启用，不新增角标）；关于页「清空本地数据」两步危险确认（删除 %LOCALAPPDATA% 下的 LibreLions 目录：配置档/设备名/日志/缓存/配色/语言/实验性与固件 ack，不碰键盘配置；下次启动、日志打开前执行，失败保留标记重试）；关于页版本同行灰色小字提交哈希（git short hash；无 git 显示 —，LIBRELIONS_COMMIT 可覆盖）；首次全新启动默认主题跟随系统、配色默认紫、语言按 QLocale（zh_CN/en_US，其余 en_US，获取失败 zh_CN，已有保存值优先）；设置页打开时全屏输入 blocker + DeviceLanding enabled=false（修复底层卡片 hover/点击穿透）；Pro/Plus 默认名 model-aware（MADLIONS Nano 68 Pro/Plus）；Pro/Plus 保持**可写**（9 域 feature facade 完整开放），无真机验证、写入前备份。
- 测试 434（400 + 34：canonical/QML limits/收尾功能 + QML 发布收尾自检）；i18n 17；visual **44 图/14 对**（含实验性/固件/关于页证据截图）；单真机 selftest 0 QML warning；改动 QML qmllint 0 error。
- 规模：n68.py 3156 行、main.py 329 行、backend 4439 行（89 @Slot/25 Signal/11 Property）、ui_settings 121 行、i18n 431 行、features/api 708 行、state provider 304 行、catalogs 483 行、features/nano68 2544 行（providers 1896）、app/devices 4265 行、tests 5824 行/434 项、QML 11583（Main 991 + 11 页面 7824（LightingPage 678）+ 12 组件 2748 + qmldir 20）、TS 4439/794、QM 96387、docs/ui 44。
- **诚实剩余**：无第二真机/Pro/Plus 真机；双设备时序未验证；**CanonicalState nested 已迁移 10 页**（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍消费扁平 dev 兼容层、flat fallback 保留）；backend 仍有 legacy n68 fallback/_device_hid/本地 dump/restore 策略/raw Hid fallback 等接触点（identity/family 也在 backend）；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动，剩余型号常量集中在 backend legacy 与 identity/family；capabilities 静态声明非设备上报；无打包/CI/签名/自动更新（暂缓）；日志导出用打开文件夹、不上传；官方网页驱动不参与设备锁。

## 18. 安全提示与已知限制

### 18.1 安全提示

- 不要并发运行两个驱动进程（包括官方网页驱动）操作**同一把键盘**；HID 读会被抢，可能出现超时或读到错误数据。LibreLions CLI/GUI 之间已用**按物理设备**的跨进程命名互斥锁（serial 优先、无 serial 用 path；默认 4s 超时并给出明确提示）：不同键盘可并行，同一把键盘串行；官方网页驱动/其它 HID 工具不经过该锁，无法自动检测。
- 写入前先 dump 完整备份；恢复后建议再跑一次 dump 对比。
- 修改轮询率会触发 USB 重枚举，写入过程中设备短暂消失是正常现象。
- 校准：CLI 提供 cal start/finish/status，GUI 提供校准页；校准数据固件不可读取/备份，误校准只能重新校准。恢复出厂设置提供显式入口（CLI factory-reset / GUI 恢复出厂卡两步确认，执行前自动备份），但仍会清空配置并可能清除校准；固件刷写不提供。

### 18.2 已知限制

- 不提供配置档切换：本机型固件不支持设备侧多档，只能用本地备份文件模拟。
- direction（func[11]）与 monochromaticIndex（func[13]）在本机型无可见效果（v0.19 实测），保留字段但 UI 不提供。
- 逐键 RGB 只在自定义灯效模式下生效。
- DKS 区间用 4 个深度区间拖选（对应官方 UI）；深度按「开下 / 下底 / 开上 / 上顶」标注，动作区支持只填 1-4 个（未填的动作不触发），未填动作或区间时提示且不保存。
- 后台线程只覆盖长操作（applyPerf / factoryReset）；普通读取/写入仍在 GUI 主线程同步执行（单次约 0.3-1s），backup/restore 仍同步（GUI 暂无入口）。GUI 进程把设备锁超时设为 1.0s（避免主线程无遮罩冻结 4s；CLI 默认仍 4s）。
- 跨进程设备锁只覆盖 LibreLions CLI/GUI；官方网页驱动/其它 HID 工具不参与，仍可能抢占设备。
- async 的自动化覆盖仍限于 fake harness；设备锁有 3 项离线回归（同线程重入、跨进程争用超时、子进程退出后获取），尚未做真实设备端到端。
- 视觉检查为结构级 smoke（尺寸/非空白/亮暗差异），不做像素级 golden 比对。
- 多设备/HAL 为实验性：仅单真机 + fake/patched 验证，真机双设备时序未验证；锁已按 serial/path 分设备（不同键盘可并行、同键盘串行），但 GUI 仍是单 active 门面；无 serial 设备重枚举会换锁；不自动 failover/选设备（active 拔出或选择失败→回首页卡片，用户自己点）；重复 serial 设备用路径限定 effective uid 隔离 profile/名称，但冲突出现/消失时身份会变化、历史共用目录无法拆分时保留；无 serial 按 path、升级前已换口可能反推不到旧 uid、新旧目录冲突时旧不删不合并；NANO68 9 域 provider 已迁移（Phase 1）、CanonicalState 已完整投影（Phase 2），但 backend 仍保留 legacy fallback/旧 shim/路径回滚编排；nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）（SettingsPage 等（DeviceLanding/Main shell 已迁移）待迁移、flat fallback 保留）；第二型号全功能未做；capabilities 已驱动 QML 门控。
- i18n 只做 zh_CN/en_US；语言切换立即自动重启（回到主页，不保留当前页；自动拉起失败时保留手动重启提示）；n68 CLI 仍中文；backend 日志与缺失许可证兜底文案仍中文（非主 UI）；动态数量文案暂用 `key(s)`/`slot(s)` 简化；英文截图未入 docs（截图保持中文默认）。
- 未打包发布（用户明确暂不考虑发布打包；若将来发布需 PyInstaller --onedir，分发包携带 `LICENSE`、`licenses/`、`THIRD_PARTY_NOTICES.md`，并保留应用内 LGPL 声明（关于页/「开源许可声明」窗口可见），满足 LGPL 可替换库要求）。

### 18.3 未解 / 不确定清单

- direction（func[11]）/ monochromaticIndex（func[13]）：本机型无可见效果，含义不再深究。
- calibraCntMax 单位：bundle 中 Amber=180 与实测行程 376 的换算关系未解（不影响使用）。
- EndCalibration 0xA9 有应答；StartCalibration 0xA8 未捕获应答（官方代码 await，驱动按“无应答”处理）。
- 校准数据格式：固件不实现 GetCalibration（0xAA 返回未知），无法导出/备份校准数据。
- 恢复出厂设置（0xEE）会清空全部配置并可能清除校准数据；校准不可读/不可备份，复位后校准状态未验证（`cal status` 需要按键采样才会产生 debug reports），配置只能依赖复位前保存的备份还原键位/灯效/宏等。GUI 为两步确认，第二步会明确提示「校准数据不可从备份中应用」。

## 19. 版本记录

| 版本 | 主要内容 |
|---|---|
| v0.1 | 只读探测：协议打通，info / keys / dump |
| v0.2 | 行程/RT 写入与 restore，改键与高级键初版 |
| v0.3 | DKS / MT / TGL / SOCD 键位块结构初探 |
| v0.4 | 宏读写与 bind-macro |
| v0.5 | 媒体键、鼠标键、逐键灯效 |
| v0.6 | 轴体类型读写（set-shaft） |
| v0.7 | 全局字段逐项对照（断触优化、全彩、速度、灯效模式） |
| v0.8 | 完整备份 / restore-all |
| v0.9 | 主灯与箱灯模式表整理 |
| v0.10 | 按下/抬起死区设置 |
| v0.11 | FN 功能键（0xF0） |
| v0.12 | tkinter 图形界面 |
| v0.13 | 箱灯字段实机验证 |
| v0.14 | DKS 深度与红条初探 |
| v0.15 | DKS 完全解出（10 位区间掩码、官方标准掩码、实测行为） |
| v0.16 | 安全加固（写命令默认 dry-run、restore-all 确认/自动 pre-restore、func 最后写）；按官方 bundle 审计重写轴体枚举、FN 码表、DKS、宏与多配置档说明；文档全量修订并与代码对齐 |

自 v0.17 起改为下方逐条版本记录；v1.13 未单独记录（编号跳号）。

## v0.17 真机实测结论（2026-11-23 晚）

| 功能 | 结果 |
|---|---|
| 修饰键 remap（Home → LShift） | ✅ 按住 Home + 字母输出大写（修饰键 `10 <modbit> 00` 编码正确） |
| TGL 切换开关（- → 切换 Q） | ✅ 按一次持续输出，再按一次停止（锁存语义） |
| 轮询率 1K | ✅ 官方性能页显示 1K，写入触发 USB 重枚举后自动重连读回成功 |
| 防抖 High | ✅ 官方性能页显示 High |
| RS（A ↔ S 配对） | ✅ 行为正常：更深的键生效，松开后另一键激活 |
| OKS（Q ↔ E 配对） | ✅ 官方界面配置成功（结构/显示正确） |

至此除「校准/恢复出厂/固件」外，官方界面的全部功能均已在真机验证。
（后续 v0.18–v0.22 已收尾：DKS 自定义掩码、direction/预设色号、设备多配置档、SOCD 模式均确认/解出；校准已实现但数据固件不可读。v1.108 起已提供显式恢复出厂设置命令/入口，固件刷写仍不提供。）

## v0.18 未解项收尾结论（2026-11-23 深夜）

### ✅ 已解决
- **多配置档**：实测 NANO68 固件 1.10 的 GetBase 返回空、config 1 区域全 0 → 本机固件不支持设备侧多配置档；官方网页端的“配置文件”是 Web 侧存储整份配置，等价于本驱动的 dump/restore-all。
- **direction / monochromaticIndex**（func[11]/func[13]）：写入 3/7 后键盘灯光无任何变化 → 确认这两个字段在 NANO68 上不起作用（官方 UI 无控件）。
- **DKS 自定义红条掩码**：实测语义——10 位掩码 = 该动作生效的行程分段（从按下到抬起的连续 10 段轴）。0x3FF（全段）按下即触发；0x003（左侧段）在按压早/中段重复触发；0x300（右侧段）在抬起时触发；0x000 不触发。官方标准掩码 0x3/0x18/0xC0/0x200 即“每个动作各占一段”。bind-dks 仍生成标准掩码。
- **宏录制流程**：网页端录制只在 JS 内存累积步骤，点“保存”时拼出完整宏区一次性写入固件（0x0D），非实时写入；M1-M10 槽位编码统一（M2 写入实测正常，其他宏不受影响）。

### 🟡 仍属未知（不影响使用）
- 校准数据格式：命令已定位（0xA8 开始 / 0xA9 结束 / 0xAA 读取，bundle 类 Calibration(addr,len)），但 0xAA 实测返回 "unknw"（固件 1.10 可能不提供读取）；按约定不做校准写入。
- 1K 轮询率已实测可用（真机确认），High 防抖已实测；无其它遗留。

### 当前键盘状态
- 宏全部清空（用户要求）、DKS 清空、direction=0、mono=4，其余与 backups/FULL-BACKUP5.json 一致。

## v0.19 最后两个字段定性（2026-11-23）

### direction / monochromaticIndex —— 确认本机型不使用
- 实测：把 direction 从 0→3、monochromaticIndex 从 4→7，键盘灯光无任何变化。
- 进一步：切到光谱循环模式后，monochromaticIndex 0 → 9 对比，颜色同样无变化。
- 网页端该模式甚至不读取/不显示设备里存的颜色（UI 显示 #ffffff，设备实际 #722ed1）。
- 结论：这两个字段是协议预留（供其它机型/固件用），NANO68 固件不实现；驱动保留读写但不建议使用。

### 多配置档 —— 本机型只在网页端保存
- 设备 GetBase 返回空、config 1 区域全 0 → 键盘固件只保存**当前一套配置**。
- 官方网页端的多套“配置文件”存在浏览器侧（IndexedDB），切换配置档时把整份配置写入键盘（切换时出现 Write in SETKEYACTIONS 提示）。
- 因此本驱动的 dump/restore-all 与官方“配置文件”功能等价：整套备份到本地文件，需要时整份写回。

### 未解项最终状态
- 校准数据格式：固件不实现 GetCalibration（0xAA 返回 unknw），无法导出/备份；校准流程本身已实现并真机验证。
- calibraCntMax 单位（bundle 180 vs 实测 376）与 0xA8 应答情况仍未确认，不影响使用。
- 其余全部解出并在真机验证。

### v0.19 补充：10 个「默认颜色」色块的真实作用（实测）
- 这 10 个色块是**自定义颜色的快捷选择**，点选后写入 `func[14:17]`（RGB）。
- 仅在会使用自定义颜色的模式（自定义/静态/呼吸/涟漪…）生效；光谱循环等不用颜色的模式点色块不写设备（抓包确认无写入）。
- 与 `monochromaticIndex`（预设色号）无关；后者实测对灯光无任何影响，仍是本机型不使用字段。
- 实测记录：涟漪模式下点第 4 个色块（#ff7d00），设备颜色读回 [255,125,0]。

## 校准（轴体校准）—— 逆向与实测完整记录

### 校准是做什么的

磁轴键盘每个键的霍尔传感器输出（ADC）和实际行程（mm）之间需要一条映射曲线。
校准 = 让固件测量每个键的**满行程 ADC 范围**，从而把 ADC 换算成准确的 mm。
固件升级后、换轴体后（官方会提示）都建议校准一次，否则可能触发不准/手感异常。

### 官方操作流程（实测确认）

1. 官方驱动 → 性能 → 校准 → 打开「轴体校准」开关
   - 开关 = 功能参数区 `func[7]` 的 bit3（debugMode）
   - 打开时官方会顺手把亮度写 0（关背光，减少干扰）；关闭时恢复
2. 点「开始校准」→ 发送 `0xA8`（StartCalibration，无参数）
   - 校准期间**键盘不输出输入**（防误触），背光保持关闭
3. 按提示**逐个按键**：每个键按到底并保持约 1 秒，重复 2~3 轮（官方建议）
   - 按键 LED 反馈：灯灭=未按到位；**红灯**=第一次没按好；**黄灯**=已按到底一次；再按一次（熄灭）=该键完成
4. 点「结束校准」→ 发送 `0xA9`（EndCalibration，无参数）
   - 设备自行计算并存储校准结果；App 收到应答
5. 关闭校准开关：debugMode 关、亮度恢复

### GUI 校准页（v0.39，按官方流程实现）

1. 打开「轴体校准」开关：debugMode（func[7] bit3）打开、背光写 0，键盘图变绿表示在实时监听。
2. 点「开始校准」：发送 0xA8，出现红色温馨提示，按钮变为「保存校准」。
3. 逐个按键到底并保持约 1 秒，重复 2-3 次；状态机：灰=未按 → 第一次按到底变黄 → 第二次按到底变绿；没按到底松手变红（进度不增加）。绿色会保持到关闭校准。开启实时上报后按下按键就会显示底部白条（未开始校准时按键保持灰色、只显示条）；按得较深时保持上一次进度不消失，只有卡在近零（≤0.2mm）且约 1.2 秒没有新数据时才自动清掉白条。
4. 点「保存校准」：发送 0xA9，设备自行计算并保存；自动关闭 debugMode 并恢复原亮度。
5. 关闭实时上报开关可随时退出监听；若在校准中离开页面，会先保存校准再停止监听。

实现要点：实时行程来自设备主动推送的 0xA0 报告（按键变化时上报），后端用 30ms 定时器读取并解析 keycode / ADC / 行程(0.01mm) / calibraCnt，通过 calLive 信号更新 QML 键盘图；退出或保存时恢复 func 快照中的 debugMode 与亮度。

### 本驱动命令

```bash
python n68.py cal start --apply      # 备份设置 → 开 debugMode/关背光 → 发 0xA8
python n68.py cal finish --apply     # 发 0xA9 → 恢复 debugMode/亮度
python n68.py cal status --seconds 90  # 读实时数据验证（自动开关 debugMode）
```

- `cal start` 会在当前目录保存 `pre-cal-<时间>.json`（记录校准前的 func 原始值）
- `cal status` 读的是设备主动推送的 `0xA0` 实时报告；读取期间需要手动按键才能看到该键数据
- 校准结束后建议跑一次 `cal status`，确认按键 `calibraCnt = 0xFF`（已校准）

### 协议细节

| 项 | 内容 |
|---|---|
| 开关 | `func[7]` bit3 = debugMode；打开时 `func[9]`（亮度）写 0 |
| 开始/结束 | `0xA8` / `0xA9`，无参数、无 payload；`0xA9` 有应答，`0xA8` 抓包中未见应答（App 仍 await） |
| 读校准数据 | `0xAA` GetCalibration（addr/len 读取）—— **固件 1.10 未实现**：任何参数都返回 ASCII `"unknw"` |
| 实时报告 | `0xA0` 报告（设备每有变化主动推，65 字节报告内含） |
| 数据存储 | 设备固件内部，无写入命令；只有 0xA8→按键→0xA9 流程能重算 |

### `0xA0` 实时报告格式（已解出）

```text
payload:
  [0]    0xA0            调试报告类型
  [1:4]  keyInfo         3 字节动作元组 [keyClass, code, code1]
                        普通键：10 mods keycode（mods 通常 0），例 A=10 00 04 / Space=10 00 2C
                        修饰键：10 mods 00，例 LShift=10 02 00 / RShift=10 20 00
                        Fn 键：F0 FF 01（按当前键位表映射，不按 HID keycode 硬编码）
  [4:6]  ADC             u16 大端，原始霍尔读数（实测 0~1600）
  [6:8]  行程            u16 大端，单位 0.01mm（实测 0~376 = 3.76mm 满行程）
  [8][9] 未使用
  [10]   calibraCnt      校准计数：0xFF = 该键已校准（官方 UI 据此显示绿色）
```

官方 UI 的进度渲染（bundle 解码）：棕色条高度 = `mm / calibraCntMax`，绿色 = `calibraCnt==0xFF`。

`calibraCntMax` 按轴体取值（bundle 表）：磁白 200 / 磁玉 167 / 万磁 167 / **封底磁银(Amber) 180** / 磁玉Pro 160 / 其余 167。
注意：实测行程最大 376 与该表（180）单位不一致（推测表值是另一种计数单位），此点未完全解开，但不影响使用。

### 实测数据（本机）

- 全键满行程一致：约 **3.76mm**（`mm=376`）
- 校准前采样 61 键已全部 `calibraCnt=0xFF`；完整校准一次后复验 61 键仍全部 0xFF，手感正常
- 校准时输入屏蔽、背光关闭、LED 红/黄/熄灭三态反馈均为固件行为（bundle 中无对应代码）

### 风险与限制（重要）

- ⚠️ **校准数据无法读取/备份**（0xAA 未实现）→ 误校准或换轴体后，只能重新走一次官方校准流程
- ⚠️ 校准过程中**不要断电/拔线**；中途失败可能导致部分键未校准（可重新完整校准）
- ⚠️ 校准会关闭背光并在结束后恢复；不要在校准期间用其他程序操作键盘


### v0.20 高级键协议补充（2026-11-23 官方抓包）

- **RS**：MT 两个槽位都是普通动作（`0x10` 类型）交叉；**不写** travel 的 socdPriority。驱动实现与官方逐字节一致。
- **OKS**（重要修正）：MT 槽位结构为 `[general(本方键), 0x14, 0x00, 对方键码]`，
  即第一段是本键的普通动作，第二段是**类型 0x14（oksRt）**、键码为对方键。
  旧实现两段都用 0x10，已于 v0.20 修正；修正后 dry-run 生成的槽位与官方抓包完全一致：
  `key5(V)=950020 / key32(B)=950105`，槽位 `100019140005` / `100005140019`。
- **RS/OKS 都不写 travel 优先级**（只有 SOCD 写 2/1），已用官方创建动作抓包确认（仅 0xA5 MT 写 + 0x09 键位写）。
- `bind-dks --masks`：新增自定义 10 位区间掩码参数，例：
  `python n68.py bind-dks 6 Q W E R --masks 0x3FF,0x3,0x300,0`（默认仍用官方标准掩码）。


### v0.21 unbind 改进（2026-11-23）

- `unbind INDEX`（不传键名）现在会从设备读取出厂默认键位（`0x07 GetDefaultKeyMatrix`）自动恢复，
  避免手误传错键名导致键位互换（本次测试中曾发生一次，已修复）。
- `unbind INDEX KEY` 仍可按指定键码恢复。
- 解绑高级键时会：搭档键置 `0xFF`、清空对应 MT/TGL/DKS 槽位、SOCD 还清 travel 优先级。
- 注意矩阵映射：`key5=V`、`key32=B`（以设备出厂默认表为准，见 `unbind` 自动恢复）。


### v0.22 SOCD 行为模式彻底解出（真机验证）

- 模式不是假选项：写在 **travel 条目 byte1 高 4 位 `socdPriority`**，官方代码 `_f7e3ab` 重映射表：
  - `last` 最后输入优先：当前键 0，搭档 0
  - `key1` 绝对按键1优先：当前键 1，搭档 2
  - `key2` 绝对按键2优先：当前键 2，搭档 1
  - `neutral` 抵消：当前键 3，搭档 3
- 之前「切换模式无写入」的误判原因：官方 `onSaveSOCD` 在按键未选满/两键相同时会静默 return（零写入），
  早期抓包恰好没有成功保存；官方代码与 captures/sniff2.log 抓包（2/1）都证明模式确实会写。
- 驱动：`bind-socd INDEX KEY1 KEY2 --mode last|key1|key2|neutral --apply`
- 真机验证：写入 --mode neutral 后，官方界面 SOCD 卡片正确显示「抵消模式」。

### v0.23 PySide6 + QML 图形界面（2026-11-23）

- 项目更名 **LibreLions**；界面从 tkinter 迁移到 PySide6 + QML（PyHuskarUI / Ant Design 风格），旧 GUI 归档。
- 页面：设备选择页 → 灯效 / 键灯 / 改键 / 行程 / 性能 / 高级键 / 宏 / 校准 / 备份；深色主题、无边框标题栏、侧边栏导航。
- 新增 app/backend.py（QObject 桥接）与 app/qml/；--selftest / --shots 自动截图。

### v0.24 许可证与发布准备（2026-11-23）

- 代码 Apache-2.0（LICENSE）、文档 CC BY 4.0（docs/LICENSE-CC-BY-4.0.txt）。
- 第三方声明：THIRD_PARTY_NOTICES.md、NOTICE、licenses/（LGPLv3 / GPLv3 / PyHuskarUI / HuskarUI / loguru）。
- 明确 LGPL 合规：动态链接 Qt，二进制分发需使用 onedir 并允许替换 Qt 库；官方 webdriver bundle 仅本地分析、发布时排除。

### v0.25 键盘图与改键、校准修复（2026-11-24）

- 68 键 65% 物理布局（app/layout.json，16×5 单位），键位映射取自设备出厂默认键位表（0x07），改键后不会错位。
- 键盘图支持 4 层切换、点击选键、当前层映射显示。
- 改键：130+ 选项（字母/数字/功能键/修饰键/媒体/鼠标/FN/清空），写入后回读校验；恢复出厂。
- 修复：GUI/CLI 校准结束时按快照恢复亮度与 debugMode（不再硬编码 60/清除），回读校验；CLI 校准使用会话文件关联本次快照。
- 修复：DKS --depths 严格范围校验（不再 & 0xFF 回绕）；DKS/宏绑定的 RESULT 纳入键位回读比较。
- 新增 tests/run_tests.py 离线协议测试（帧/应答/动作/行程/DKS/宏/校准会话）。

### v0.26 高级键图形化（2026-11-24）

- 高级键页：复用 68 键键盘图，点击选键后图形化编辑：
  - MT（单击/按住 + 延迟）
  - DKS（4 个深度点按「开下 / 下底 / 开上 / 上顶」标注；可填 1-4 个动作；4 个深度区间拖选，列头自动显示深度，行头自动显示所选动作）
  - TGL（切换目标）
  - RS / OKS / SOCD（在键盘上点选搭档键；SOCD 支持 4 种模式）
  - 宏绑定（M1-M10）
- 键盘图显示当前层的高级键类型与配对搭档键（黄色边框）；面板显示 MT/DKS/TGL 槽位占用。
- 解除高级键会释放对应槽位并清除配对键。
- 后端新增 bindMT / bindDKS / bindTGL / bindPair / bindMacro，全部写入后回读校验（真机验证后已从基线完整还原）。
- 新增高级键解码测试（tests/run_tests.py）。
- 键盘图选中改为「灰底 + 强调描边」（不再整块填色，文字可读）；点击键盘空白处或切换左侧标签页会取消选中，右侧配置面板点击不受影响。

### v0.27 宏编辑页（2026-11-24）

- 宏页：M1-M10 槽位列表 + 步骤编辑器（方向、按键、延迟），支持添加/删除/上下移动/保存/清空、重新读取。
- 后端新增 readMacros / writeMacro / clearMacro：整块宏区读写（保留其它 9 个宏），写入后回读校验。
- 真机验证：写入 M10（A↓A↑B↓B↑）、读回一致、清空、恢复原始宏区字节一致；全盘状态与基线一致。
- 绑定宏到按键仍在「高级键」页（绑定类型选「宏」）。

### v0.28 逐键 RGB 编辑器（2026-11-24）

- 新增「键灯」页：键盘图直接显示每个键的逐键颜色，点击选键后取色应用；支持全部填充当前颜色、全部关闭、一键切换到「自定义」灯效模式。
- 键帽文字会根据底色亮度自动切换黑/白保证可读。
- 后端新增 setPerkey / fillPerkey / setCustomLightMode，写入后回读校验；refresh 返回逐键 RGB 数据块。
- 真机验证：单键改色、全部填充/关闭、切换自定义模式、恢复逐键块与 func 均通过；全盘状态与基线一致。

### v0.29 DKS 区间掩码可视化（2026-11-24）

- 高级键页 DKS 编辑：新增 10 段区间掩码编辑器（4 个动作各一行，点选每段是否生效），显示十六进制掩码值，支持一键恢复官方标准掩码 0x003/0x018/0x0C0/0x200。
- DKS 布局整理为「深度」一行 + 「动作」一行，绑定后键盘图/当前绑定会显示掩码。
- 后端 bindDKS 支持自定义 4 个 10 位掩码，写入后回读校验。
- 真机验证：自定义掩码 0x3FF/0/0x300/0x200 写入读回一致，解除后恢复普通键，最终全盘状态与基线一致。

### v0.30 DKS 区间改为拖选（2026-11-24）

- 区间掩码编辑改为拖动选择：按住起点向右拖到终点，松手写入；向左拖会被钳制（不会反向扩展）。
- 每次拖选替换该动作的区间；每行有单独清除按钮，顶部有「清空全部」。
- 默认区间为空（与官方网页驱动一致）；掩码全 0 时显示警告，并且「应用绑定」不会写入（避免做出失灵键）。
- 后端 bindDKS 同样拒绝全 0 掩码。
- 真机验证：拖选 0x3E/0/0x40/0 写入读回一致；全 0 掩码被拒绝；解除并还原基线通过。

### v0.31 DKS 区间改为官方 4 区间布局（2026-11-24）

- 原因：协议掩码是 10 位（4 个深度点 + 6 个 1/3、2/3 细分位），官方网页驱动只暴露 4 个深度区间列，每列对应固定掩码组（0x003 / 0x018 / 0x0C0 / 0x200）；之前 GUI 直接显示 10 位，所以格子比官方多。
- 现在 DKS 编辑改为官方布局：4 个区间列 × 4 个动作行，按住拖动选择连续区间（左右两个方向都支持，松手归一化）。
- 默认区间留空；未拖选时提示并且禁止保存；后端仍拒绝全 0 掩码。
- 真机验证：0x2DB / 0 / 0xC0 / 0x200 写入读回一致；非标掩码 0x124 在 GUI 中不改区间保存时原样保留，拖动后才规范化为 0x2DB；解除后恢复，最终全盘状态与基线一致。

### v0.32 DKS 界面完善（2026-11-24）

- 深度点加官方风格图标与标注：↓ 开下、⤓ 下底、↑ 开上、⤒ 上顶；区间列头自动显示对应深度值。
- 动作行头自动显示所选动作（如「1. Q」），未选为「—」；解决了选了动作但下面看不到的问题。
- 支持只填 1-4 个动作（官方也是 1 至 4 种功能）：未填的动作写成 none 并清零对应掩码。
- 未填动作或未拖区间都会提示，且禁止保存；说明文字精简。
- 真机验证：只填 Q/W + 单区间 0x3 → 设备 actions=Q,W,none,none、masks=3,0,0,0；空动作时保存被拦截；还原基线通过。
- 动作下拉固定等宽（68px），未选动作显示空白（不再显示「(选择键)」），行头未选也留空，避免长标签挤压、其它选项显示不全。
- 动作下拉列表里不再有空白项（第一项就是 A）；清空请用控件自带的 ×，清除后下方行头/校验状态会同步更新。

### v0.33 下拉统一（2026-11-24）

- 所有下拉列表去掉模型里的占位空项：改键（原「选择新的键值」）、高级键 MT/TGL、宏步骤、DKS 动作；列表第一项就是真实按键。
- 未选择时显示灰色友好提示：MT/TGL/改键/宏步骤为「请选择按键 / 请选择新的键值」，DKS 四个动作显示灰色「空」；清空用控件自带 ×，清除后状态同步（行头/校验/保存逻辑跟着变）。
- 友好提示统一灰色：备份页还原提示、性能页轮询率提示、高级键底部「解除高级键…」说明；黄色只保留给校验/安全警告（DKS 未填动作/区间、校准等）。
- 真机验证：改键 Q→W、MT 单击=A/按住=B（延迟 150）、DKS 部分动作写入与清空均正常；全盘还原基线通过。

### v0.34 高级键绑定类型同步修复（2026-11-24）

- 修复：高级键默认 MT，切到 OKS 后再点另一个普通键，下面表单按新键重置成 MT，顶部下拉却还停在 OKS。
- 原因：下拉的 currentIndex 是单向绑定，用户手选后绑定断开；同时 refreshSelected 对普通键把类型重置回默认 MT。
- 处理：点击普通键时保留当前选择的绑定类型，只有该键已有高级键绑定才跟随切换；refreshSelected 显式同步下拉 currentIndex。之前的下拉焦点包装已移除，恢复简单实现。
- 验证：切到 OKS 再点普通键 → 上下都保持 OKS；点已有 DKS 绑定的键 → 上下都自动切到 DKS；全盘还原基线通过。

### v0.35 取色器颜色同步修复（2026-11-24）

- 问题：取色器关闭时色块/文字显示当前色（如 #FF0000），重新打开面板却仍是默认紫色渐变，色相条与 HEX 也对不上。
- 原因：HusColorPicker 的面板只在创建时用 defaultValue 初始化内部 HSV，之后外部 changeValue 不会更新渐变/色相状态。
- 处理：新增 LColorPicker 包装：外部颜色变化且面板未打开时重建控件，使面板按当前色初始化；面板打开时不重建，拖动取色正常。
- 验证：设为红色后打开 → 渐变、色相条、HEX 全为红色；面板内点选能实时更新颜色且不重建；9 页截图与离线测试通过。

### v0.36 取色器修复保留 + 精简界面（2026-11-24）

- 保留 v0.35 的取色器颜色同步修复（LColorPicker）。
- 删除键灯页取色器下方重复的颜色预览条（取色器本身已显示色块和 HEX）。

### v0.37 取色器弹层位置修复（2026-11-24）

- 修复：灯效页右侧「箱灯」取色器靠近窗口右边，弹层会伸到窗口外。
- 处理：LColorPicker 计算右侧剩余空间，不够时改为向左展开（右对齐控件），并保证不超出窗口左边。
- 验证：1120 宽窗口下箱灯取色器弹层完整在窗口内；左侧「自定义颜色」取色器仍正常向右展开。

### v0.38 取色器弹层位置修复（补充）（2026-11-24）

- v0.37 的 popup.x 绑定会被控件库的自动翻转让覆盖，所以实际仍可能越界。
- 现在改为弹层打开后再重新定位：按窗口右/下剩余空间决定向左/向上展开，并保证不越出窗口四周。
- 验证：1120×720 主窗口下，右侧「箱灯」取色器弹层完整显示在窗口内；左侧取色器仍正常向右下展开。

### v0.39 官方流程校准页 + 实时按压深度（2026-11-24）

- 校准页重做：按官方界面实现「实时上报开关 / 开始校准 / 保存校准 / 温馨提示」，键盘图实时显示按压深度。
- 实时行程来自设备主动推送的 0xA0 调试报告；新增 n68.parse_debug_frame 解析（keycode / 模位 / ADC / 行程 0.01mm / calibraCnt），后端 30ms 轮询并通过 calLive 信号送到 QML。
- 开关打开时按官方行为把亮度写 0，关闭/保存时从 func 快照恢复 debugMode 与亮度；应用退出时自动收尾。
- 修复 P0：删除 app/backend.py 中 backup/restore/calStart/calFinish 的重复定义（后者覆盖前者导致 GUI 校准结束不按快照恢复）；补回归测试确保 Backend 无重复槽位。
- 真机验证：实时上报开关可正常开关、亮度/调试位回写基线；离线测试新增调试帧解析样例。

### v0.40 校准状态机（2026-11-24）

- 未开始校准（仅打开实时上报）：键盘图全部灰色；按下按键会显示行程白条，但不参与黄/绿/红状态。
- 正式开始校准后：全部恢复灰色，按进度反馈：第一次按到底 → 黄色；第二次按到底 → 绿色；没按到底就松手 → 红色（进度不增加，下次按下时清除红色）。绿色保持到关闭校准。
- 弃用橙色按压态。
- 白条（行程进度）只在收到新数据时更新；不再做超时清零，按住不动时进度条保持，不会突然消失。
- 后端新增 calKeyState 信号与每键进度状态机（按行程阈值 3.2mm 判断是否到位）；离线测试通过，键盘配置保持基线。

### v0.41 修复修饰键/Fn 校准无数据（2026-11-24）

- 现象：校准页里左右 Shift、Ctrl、Alt、Win、Fn 等键一直灰色，收不到实时数据。
- 原因：0xA0 调试帧的 keyInfo 是 3 字节动作元组；修饰键是 (10 mods 00)（keycode=0），Fn 是 (F0 FF 01)。原实现只按 HID keycode 映射，code=0 的修饰键被跳过，0xF0 类的 Fn 帧也被过滤。
- 修复：解析器接受所有 keyClass；后端按完整 3 字节动作元组与当前键位表（含默认键位兜底）建立映射，68 个物理键全部覆盖。
- 验证：离线映射检查 68/68 键全部可映射（含 LShift/RShift/LCtrl/RCtrl/LAlt/RAlt/LWin/Fn）；新增修饰键/Fn 帧解析单测；9 页截图与离线测试通过。

### v0.42 实时上报开启即显示行程条（2026-11-24）

- 只打开实时上报、还没开始校准：键盘图保持灰色，但按下按键会立即显示底部行程白条（与官方行为一致）。
- 黄/绿/红状态仍然只在正式校准开始后生效。

### v0.43 近零行程条超时回落（2026-11-24）

- 保底逻辑：白条卡在近零（≤0.2mm）且超过约 1.2 秒没有新数据时，自动清零隐藏，避免残留一个几乎不可见的小条。
- 按得较深（>0.2mm）时不做超时清零，保持最后一次进度直到设备发来新报告（按住不放/漏报释放都不会突然消失）。
- 松开按键收到行程 0 的报告时立即归零（正常释放路径）。

### v0.44 修复灯效页滑条拖不动（2026-11-24）

- 现象：灯效页亮度/速度/箱灯亮度的滑条能点按钮，但拖动/点击滑条不改变数值。
- 原因：HusSlider 是自绘包装控件，内部 T.Slider 的值变化不会回写外层 value 属性（只从外层往内层同步），需要自己监听 firstMoved / firstReleased 读取 currentValue。
- 修复：4 个滑条都增加 onFirstMoved / onFirstReleased 同步到页面状态；拖动与点击均生效。
- 实测：亮度 100 拖到 80、点击 33；速度/箱灯亮度/箱灯速度拖动均正常。

### v0.45 宏录制（2026-11-24）

- 宏页新增「录制宏 / 停止录制」：临时打开 debugMode 与关背光，按键盘自动追加 down/up 步骤及实际间隔，停止后恢复设置。
- 录制步骤进入现有编辑器，可修改/排序/删除后「保存宏」写入设备并回读校验。
- 后端复用校准的 0xA0 实时帧读取；按行程 1.0mm/0.2mm 判定按下/抬起，修饰键映射为 HID 修饰键码；Fn/媒体/鼠标类动作跳过。
- 离线验证：注入帧序列得到 A↓(0ms) A↑(121ms) LShift↓(51ms) LShift↑(81ms)；开关录制后 func/亮度恢复基线。

### v0.46 录制时空格不再误触按钮（2026-11-24）

- 现象：录制宏时按空格，会触发当前获得焦点的「停止录制」按钮，导致录制提前结束。
- 修复：录制按钮设为 focusPolicy: Qt.NoFocus，并在开始录制时把焦点移到页面根节点；只影响宏页，其它页面不变。
- 验证：点击「录制宏」后发送空格键，录制状态保持 True；停止后正常恢复 debugMode/亮度。

### v0.47 空宏保存跳过写入（2026-11-24）

- 后端 writeMacro/clearMacro：目标宏本来就是空且本次也是空 → 直接返回 ok/skipped，不写设备。
- 目的：避免误点「保存宏/清空该宏」把官方空槽偏移排版重排；实测调用后宏区字节完全不变。
- 之前测试留下的宏区排版差异已按 FULL-BACKUP6 原样写回，全盘与基线一致。

### v0.48 实时行程预览：胶囊 + 折线图（2026-11-25）

- 按键页新增「实时预览」开关（选中键后可用）：开启后下方出现胶囊行程表和实时折线图。
- 胶囊：按该键轴体编码查官方轴体表显示总行程（如封底磁银 3.70mm）、触发点（行程）、释放点（行程 - 抬起 RT）、当前按下深度与填充高度。
- 折线图：自绘 Canvas，50ms 采样选中键行程（最近约 6 秒），带 0-4mm 网格、触发/释放虚线标记、半透明填充；没有按键数据时冻结，不往右拉线。
- 复用校准页的 0xA0 调试报告；开启时自动关背光，关闭/离开页面自动恢复；未启动校准。
- 不引入 QtCharts/第三方图表库（PySide6-Essentials 无 QtCharts），组件全部自绘。

### v0.49 行程折线空闲冻结（2026-11-25）

- 问题：实时预览折线在没按键时也每 50ms 追加 0，导致横线一直向右延伸。
- 修复：只有收到选中键的实时帧后才采样；超过 300ms 没有新帧立即冻结；松手收到行程 0 的帧时追加最后一个 0 再停；再次按键自动继续。
- 胶囊和折线保持同一份选中键数据，空闲时停在原位。

### v0.50 每键 RT / 连续 RT / 换轴 + 官方语义核对（2026-11-25）

- 核对官方 bundle 的行程页代码，确认 travel 条目 byte1 低 4 位的 triggerType：0=RT 关、1=RT 开、2=RT 开+连续快速触发；官方 UI 的「快速触发模式 (RT)」「连续快速触发」就是改这个字段，SOCD 优先级在 byte1 高 4 位不受影响。
- 按键页新增：每键「快速触发 (RT)」「连续快速触发」开关；「轴体」下拉（磁玉/封底磁银/磁皇/天王/磁玉电竞Pro/万磁Gaming/万磁王/极光）；「断触优化（全局）」开关（func[7] bit1）。
- 「写入触发/RT 参数」现在同时写 triggerType；换轴通过 applyShaft 写 travel byte0 低 5 位并回读。
- 胶囊/折线样式按参考图精简：按下深度、轴体总行程、触发/释放图例；RT 开启时追加紫色「快速触发 / 快速释放」两行，不显示 RT 状态/连续状态/提示语，也不在圆柱上画 RT 刻度；折线去掉网格线，只保留曲线、填充和触发/释放虚线。
- 真机验证：A 键读回 triggerType=2（RT 开+连续）、shaft=4（封底磁银轴），空写/轴体写入/断触优化关闭再开启后条目与 func 均恢复基线。

### v0.51 轴体表总行程 + RT 关闭隐藏预览（2026-11-25）

- 从官方 bundle 的轴体元数据表取总行程：磁玉 3.3、封底磁银 3.7、磁皇/天王/磁玉电竞Pro/万磁Gaming/万磁王/极光 3.4mm（磁白 4.0mm）。
- 选中键时读取 travel 条目 byte0 低 5 位的轴体编码，按表切换胶囊总行程、圆柱刻度和折线图量程，不再固定 4.000mm。
- RT 关闭时只隐藏「按下 RT / 抬起 RT」「连续快速触发」；胶囊/折线由「实时预览」开关独立控制（v0.52 修正）。
- 验证：A 键轴体=4（封底磁银）时胶囊显示 3.70mm、折线量程 3.7；RT 关闭时界面只剩行程/死区/轴体/断触优化；截图与基线校验通过。

### v0.52 预览与 RT 解耦 + 选项位置调整（2026-11-25）

- RT 开/关都保留胶囊和折线；是否有胶囊/折线只由「实时预览」开关决定。
- 关闭 RT 只隐藏 RT 相关设置（按下 RT、抬起 RT、连续快速触发），并隐藏胶囊里的 RT 状态行；不影响正在运行的实时预览。
- 行程设置顺序调整为：行程 → 按下死区 → 抬起死区 → 按下 RT / 抬起 RT → 快速触发 (RT) → 连续快速触发，RT 选项集中到下方。
- 实测：RT 关闭时打开实时预览，monitor 正常启动、胶囊/折线正常显示；关闭预览后 monitor 停止。

### v0.53 胶囊/折线按参考图精简（2026-11-25）

- 胶囊文案精简为：按下深度、轴体总行程（含轴体名）、触发图例、释放图例；RT 开启时追加与上面同款的「快速触发 / 快速释放」图例（青绿 / 琥珀独立颜色），去掉 RT 状态、连续快速触发状态和提示语，去掉圆柱上的 RT 刻度线。
- 折线图去掉水平网格线，只保留紫色曲线、半透明填充、触发/释放蓝色粉色虚线；坐标轴 0..轴体总行程。
- RT 关闭时胶囊仍保留，但不显示「快速触发 / 快速释放」；有没有胶囊/折线只由实时预览开关决定。
- 空数据时按下深度显示 0.000mm（不再显示 —）。

### v0.54 RT 触发/释放独立颜色 + 刻度线（2026-11-25）

- 胶囊里的「快速触发」「快速释放」改成和普通触发/释放一致的图例样式：彩色小方块 + 灰色文字，不再用整行紫色文字。
- 独立颜色：普通触发蓝 #4ba3ff、普通释放红 #e06c75；RT 触发青绿 #2dd4bf、RT 释放琥珀 #f59e0b。
- 胶囊圆柱和折线图都增加 RT 触发/释放刻度线（虚线），RT 关闭时自动隐藏；RT 值与普通值相同时会重叠，这是正常现象。
- 截图验证：RT 触发 0.50 / 释放 0.20 时，胶囊和折线分别出现青绿、琥珀两条线；RT 关闭后两条线消失。

### v0.55 折线虚线宽度修复 + RT 字段位置（2026-11-25）

- 修复折线图虚线首次绘制偏细、之后变粗的问题：Canvas 的 lineWidth 状态会跨帧保留，原先只在画曲线时设为 2，导致后续虚线继承粗线；现在虚线绘制前显式设为 1.5，曲线仍为 2。
- 行程设置顺序调整为：行程 → 按下死区 → 抬起死区 → 快速触发 (RT) → 连续快速触发 → 按下 RT → 抬起 RT；按下/抬起 RT 移到连续开关下方，RT 关闭时仍隐藏。

### v0.56 触发/释放点语义修正（2026-11-25）

- 明确并修正：释放点 = 触发行程 − 抬起 RT（仅 RT 开启时）；RT 关闭时释放点等于触发行程，不再减去隐藏的抬起 RT 值。
- 触发/释放差值由「抬起 RT」决定，不是死区；死区是独立的防抖/防误重置设置。
- 两者相等时折线图只显示触发线，胶囊只画触发刻度，避免同位置重复线遮住颜色。

### v0.57 顶部/底部死区可视化 + 线宽统一（2026-11-25）

- 死区标签改成官方名词：顶部死区、底部死区；去掉说明文字，改用外观表达。
- 胶囊圆柱和折线图在行程两端绘制半透明淡色区域：顶部紫色、底部青绿色；预览卡片顶部加图例（顶部死区/底部死区），不写解释。
- 胶囊里的普通触发/释放、RT 触发/释放刻度线统一为 1.5px；折线虚线统一 1.5px、曲线 2px。
- 行程字段顺序：行程 → 顶部死区 → 底部死区 → 快速触发 → 连续快速触发 → 按下 RT → 抬起 RT。

### v0.58 胶囊圆角 + 顶部/底部死区映射修正（2026-11-25）

- 胶囊圆柱改为 Canvas 绘制并按圆角路径裁剪，填充、死区色带、触发/释放/RT 刻度全部落在圆角胶囊内。
- 确认顶部/底部死区确实标反了：官方组件第一个 high/top 滑块绑定 pressTheDeadZone，第二个 low/bottom 绑定 releaseTheDeadZone；现已交换为顶部=pressTheDeadZone、底部=releaseTheDeadZone。

### v0.59 死区位置按坐标轴方向修正（2026-11-25）

- 折线/胶囊的坐标从下往上（0mm 在底部，行程越大越靠上）。
- 因此底部死区 = pressTheDeadZone（按下端），顶部死区 = releaseTheDeadZone（松开端）；上一版把两者对调错了，已改回。
- 顶部色带用顶部死区（release），底部色带用底部死区（press）；右侧输入框、胶囊、折线图三处一致。

### v0.60 死区官方命名与绑定（2026-11-25）

- 官方死区对话框的标签是「按下（触发）」和「抬起（重置）」，不是顶部/底部死区。
- 绑定改为：按下（触发）= pressTheDeadZone（折线/胶囊下方青绿色带）；抬起（重置）= releaseTheDeadZone（上方紫色带）。
- 预览图例同步改为：青绿色「按下（触发）」、紫色「抬起（重置）」；数值输入、色带、图例三处一致。

### v0.61 开关聚焦时忽略空格（2026-11-25）

- 按键页、灯效页、校准页的所有 HusSwitch 都设为 focusPolicy: Qt.NoFocus，点击开关不会获得焦点，按空格不会再切换开关。
- 实时预览开启/关闭后把焦点移回页面根节点，避免空格落到上一次点击的控件上。
- 宏录制按钮此前已做同样处理；现在预览、RT、连续 RT、断触优化、校准实时上报等开关都不会被空格误触。

### v0.62 P0 修复（2026-11-25）

- GUI 改键选择「FN:恢复出厂」时弹出危险绑定确认，确认后才写入。
- DevicePage 明确标注不提供固件升级/整机恢复出厂。
- CLI 高级键/普通改键写入前释放旧高级槽位：bind-mt/tgl/dks/remap/bind-macro/bind-fn/media/mouse。
- 真机验证：MT 重绑 TGL 时旧 MT 槽位被释放，restore-all 后基线一致。
- 官方 NANO68 未见全局 RT/竞技模式入口，暂不实现。

### v0.63 全局 RT / 全局触发行程（2026-11-25）

- 按键页新增「行程应用到全部」和「RT 应用到全部」两个按钮，均带确认弹窗。
- 等价官方“全选所有按键后再改”：行程写入全部 68 个物理键；RT 开关/连续状态写入全部 68 个物理键。
- 底层一次读取 travel 块、修改目标键、整块写回并逐键回读；未使用的 60 个 travel 槽位保持不变。
- 真机验证：全局 RT 关闭后 68 键 triggerType 全为 0；重新写回后 travel 与 FULL-BACKUP6 完全一致。

### v0.64 按键 / 键灯多选编辑（2026-11-25）

- 按键页、键灯页键盘图支持多选：点击切换选中、✓ 标记、已选计数，右侧提供全选 / 反选 / 取消全选。
- 按键页侧栏的改键、恢复出厂、行程/RT/死区写入、轴体应用会作用于所有已选按键；保留全局行程/RT 批量按钮。
- 键灯页取色后“应用到 N 键”会写入所有已选按键；全部填充/全部关闭不变。
- 后端新增 applyKeyMany / setKeyMany / resetKeysMany / applyShaftMany / setPerkeyMany，一次 HID 会话内批量写入并逐键回读。
- 验证：单键多选写入、多键改键、多键颜色、多键轴体路径均回读成功；travel / keymap / perkey 基线不变。

### v0.65 逐键颜色写入后的模式同步（2026-11-25）

- 现象：写逐键颜色后固件立即按自定义灯色显示，但 func 模式字段仍是旧模式（例如涟漪），读回和实际显示不一致。
- 键灯页新增「写入后切换到「自定义」模式」开关，默认开启；应用颜色/全部填充/全部关闭后，如果当前模式不是自定义，会同时写 func[8]=0 并回读。
- 关掉这个开关则只写逐键颜色、不改模式（仍可能出现显示与模式字段不一致，由用户自行选择）。
- 页面说明改为准确描述固件行为，不再声称“其它模式会覆盖逐键颜色”。
- 真机验证：模式涟漪时应用颜色，自动切到自定义并读回 mode=0；测试后 func 已恢复基线。

### v0.66 箱灯官方配置与光谱强制全彩（2026-11-25）

- 箱灯改为官方 5 个模式按钮：波浪、光谱循环、常亮、呼吸、熄灭灯效。
- 按模式调整箱灯参数：波浪/呼吸显示亮度+速度+颜色；常亮显示亮度+颜色；光谱循环显示亮度+速度但禁用颜色；熄灭隐藏全部参数。
- 主灯与箱灯的光谱循环都强制全彩：主灯写入 func[12]=1 并锁定全彩开关、禁用取色器；箱灯写入 func[27]=1 并禁用颜色。
- 真机验证：applyLight(主灯光谱, 箱灯光谱) 后读回 mode=1、colorMark=1、sidelightMode=1、sidelightColorMark=1；测试后 func 恢复基线。
- 灯效页底部不再写“预览后续加入”，应用后由键盘实际显示。

### v0.67 灯效页布局统一（2026-11-25）

- 主灯 24 个模式改成正常大小按钮，和箱灯一样用「选择模式」标签 + 按钮流式排列。
- 原来独立的「自定义颜色」卡片并入「背光灯」卡片，位置在速度下方。
- 背光灯与箱灯统一使用 60px 标签列、相同的行距和参数行样式。
- 光谱循环仍然强制全彩并禁用自定义颜色。

### v0.68 灯效页排版统一与箱灯全彩（2026-11-25）

- 背光灯和箱灯统一行顺序：选择模式 → 全彩 → 亮度 → 速度 → 颜色。
- 箱灯恢复全彩开关，写入 func[27]；箱灯光谱循环仍强制全彩并锁定开关。
- 删除「彩虹循环」「自定义颜色」后面的长段说明，标签统一为「颜色」，底部提示精简。
- 箱灯 5 个模式按钮主灯 24 个模式按钮均为正常尺寸。
- 真机验证：箱灯全彩开关关→读回 func[27]=0，开→1；测试后 func 恢复基线。

### v0.69 按模式隐藏无效参数（2026-11-25）

- 主灯光谱循环、百花：直接隐藏「全彩」开关，后端仍强制 func[12]=1，颜色选择器禁用。
- 主灯阶梯、静态：隐藏「速度」行（设备仍保留原速度字段）。
- 箱灯光谱循环：隐藏箱灯「全彩」开关，后端仍强制 func[27]=1，颜色选择器禁用。
- 真机验证：百花模式 applyLight 后读回 mode=5、colorMark=1，测试后 func 恢复基线。

### v0.70 选中键字母保持正常颜色（2026-11-25）

- 键盘图上主选键不再把中间字母染成主题紫色。
- 选中状态只通过边框和 ✓ 标记表示；字母继续使用正常文字色或逐键颜色对比色。

### v0.71 改键 / 行程拆分为两个页面（2026-11-25）

- 新增「改键」页：只负责当前层的键值映射、多选批量改键、恢复出厂。
- 原「按键」页改名「行程」：只负责行程、按下/抬起 RT、死区、轴体、断触优化、实时预览和全局行程/RT。
- 「改键」页独立提供层切换；每次只改一个键，和高级键页的操作方式一致；危险 FN 恢复出厂仍保留二次确认。
- 导航顺序：设备 → 灯效 → 键灯 → 改键 → 行程 → 性能 → 高级键 → 宏 → 校准 → 备份。
- 设备选择页 + 9 个配置页截图、离线测试通过，全盘基线不变。

### v0.72 改键页改为单键操作（2026-11-25）

- 改键页不再提供多选/全选/反选/取消全选。
- 键盘图点击按键直接选中单个键，右侧只编辑该键的当前层映射。
- 应用改键、恢复出厂都只作用于当前选中的键。
- 行程页仍保留多选批量设置。

### v0.73 改键页分类键值网格（2026-11-25）

- 去掉长下拉框，改为右侧五个分类 tab：键盘按键、系统、宏、灯效、扩展。
- 键值以小正方块网格排列，可滚动；选中项高亮。
- 新增宏 M1-M10 键值（macro:1..10），可直接在改键页绑定。
- 媒体/鼠标键改为中文短标签；FN 功能按灯效/扩展/系统分组。
- 改键仍是单键操作，应用/恢复出厂只作用于当前键。

### v0.74 改键网格完整显示标签（2026-11-25）

- 正方块加大到 70×46，左右内边距缩到 2，长标签字号自动缩小。
- 系统、灯效、扩展等分类里的四字以内标签不再被省略号截断。

### v0.75 键盘图与键值网格文案统一（2026-11-25）

- 键盘图上的 FN 功能改用和改键网格相同的短标签（锁Win、换WASD、灯效+、侧灯亮+、点按切层等）。
- 媒体键/鼠标键在键盘图上显示中文短标签（播放暂停、上一首、音量+、左键等）。
- 宏键显示 M1-M10；高级键显示 DKS/MT/TGL/RS/SOCD/OKS 缩写。
- 键盘图不再出现长文案或省略号，和右侧分类网格一致。

### v0.76 扩展 FN 官方命名与正常尺寸分类 tab（2026-11-25）

- 改键页顶部五个分类 tab 改为正常大小。
- 扩展分类按官方命名提供 FN1 / FN2 / FN3 / Layer0：
  - FN1/FN2/FN3 = function 0xFF + 层号 1/2/3（按住）
  - Layer0 = function 0xFE + 层号 0（点按切到层 0）
- 键盘图同步显示 FN1 / FN2 / FN3 / Layer0，不再显示“按住FN/点按切层”。
- 真机验证：绑定 FN1 写入 f0ff01，回读正确，测试后键位恢复基线。

### v0.77 Layer0 显示为「切普通层」（2026-11-25）

- 扩展分类里的 Layer0 按钮改名为「切普通层」。
- 写入协议不变：仍是 function 0xFE + 层号 0（点按切到普通层）。
- 键盘图上的对应按键也显示「切普通层」。

### v0.78 层按钮官方命名与尺寸统一（2026-11-25）

- 改键、高级键、行程页的层选择按钮统一为正常尺寸。
- 层名按官方改为：普通层、FN1、FN2(Mac)、FN3。
- 当前层高亮、切换后刷新选中键的逻辑不变。

### v0.79 SOCD 优先读取与配对解绑修复（2026-11-25）

- 高级键页选中已有 SOCD 配对时，会从 travel 块读取 socd_priority，优先下拉框显示实际模式（last/key1/key2/neutral）。
- 解除配对高级键时，搭档键不再被写成空，而是恢复该层出厂普通键；MT 槽位/旅行优先级同时释放。
- 没有绑定的键在键盘图上显示「空」而不是「-」，避免和减号混淆。
- 真机验证：绑定 SOCD(key1) 后读回 key1；解除后搭档键恢复出厂；测试后 restore-all 回基线。

### v0.80 SOCD 优先级双边读取（2026-11-25）

- 读取 SOCD 优先模式时同时检查配对的双方 travel 条目。
- 旧数据或半写入的配对里可能只有一侧带高 4 位；现在会信任非零一侧，两个键选中时显示同一个模式。
- 双边都是 0 显示 last，都是 3 显示 neutral；key1/key2 的 (1,2)/(2,1) 仍按当前键显示。
- 真机验证：A/S 绑 neutral 后手动清掉 S 的优先级，选中 A 和 S 都读回 neutral；随后 restore-all 回基线。

### v0.81 SOCD 未保存优先选择自动回退（2026-11-25）

- 高级键页会记录设备里实际保存的 SOCD 优先级（savedSocdModeIndex）。
- 下拉框改到别的模式但没点「应用绑定」时，重新聚焦该下拉框或切回窗口会自动恢复为已保存模式。
- 点「应用绑定」不受影响，仍使用当前下拉选择。
- 真机验证：保存 neutral 后把下拉改成 last，重新聚焦下拉框会回到 neutral。

### v0.82 换键强制重读设备状态（2026-11-25）

- 高级键页每次在键盘图上换键，都会调用 backend.reload() 重新读取设备状态，不再只依赖缓存或未保存的 UI 值。
- 重读后重新刷新右侧面板，SOCD 优先级等表单会回到设备实际保存值；未保存的下拉修改被丢弃。
- backend.reload() 不弹“已连接”提示，避免换键时刷屏。
- 真机验证：保存 neutral 后下拉改成 last，点击键盘换键后回读为 neutral。

### v0.83 高级键按需读取（2026-11-25）

- 换键不再全量 _read_state，改为 readAdvancedKey(layer,index)：
  - 只读当前层键位、默认键位、travel；DKS/MT/TGL 只在需要时读对应槽区块。
  - 单次约 65ms，比全量约 165ms 快。
- 高级键页换键、切层时用按需读取刷新右侧；保存/写入后仍由 backend.updated 全量刷新。
- 其他页面状态刷新时机：
  - 启动时 backend.refresh() 全量读一次；
  - 任意写入成功后 backend.updated → Main 更新 dev → 各页 onDevChanged 同步；
  - 顶部「刷新」按钮全量重读；
  - 页面切换本身不重新读设备，外部变化需要点刷新。

### v0.84 已有 SOCD 配对可直接改优先级（2026-11-25）

- 根因：对已存在的 SOCD 配对点「应用绑定」时，旧逻辑要求两个键都是普通键，直接报错，导致新选的 neutral/last 从未写进设备；刷新自然还是旧值。
- bindPair 现在识别“双方已经是同一个 SOCD 配对”：不再重写键位/槽位，只更新两边的 travel 高 4 位优先级并回读。
- 因此已有配对可以直接在下拉里改 last/key1/key2/neutral，再点应用保存。
- 真机验证：neutral 配对 → 改为 last 后两边优先级 0/0；再改回 neutral 后两边 3/3。

### v0.85 SOCD 下拉选中项显式同步（2026-11-25）

- 根因：设备/后端状态已经读回 neutral，但 HusSelect 的内部 currentIndex 在用户点选后没有跟着 root.socdModeIndex 更新，界面一直显示旧的 last。
- 每次换键/重读后显式执行 socdModeSelect.currentIndex = socdModeIndex，不再只依赖 QML 属性绑定。
- 应用绑定时优先读取下拉框当前可见的 currentIndex，确保保存的就是屏幕上看到的模式。
- 真机验证：保存 neutral 后把下拉改成 last，切到别的键再回来，下拉显示回 neutral；点应用保存的是当前可见项。

### v0.86 清理 SOCD 推测性修复（2026-11-25）

- 删除无效的焦点/窗口回退逻辑：savedSocdModeIndex、restoreSocdMode、Window.window 激活监听、SOCD 下拉聚焦回退。
- 删除双边 SOCD 优先级猜测逻辑，恢复为读取当前键自己的 travel 高 4 位。
- 保留真正有效的修复：下拉 currentIndex 显式同步、应用时读取下拉当前可见项、换键按需读取、已有配对直接更新优先级、配对解绑恢复搭档键、未绑定显示「空」。
- 消除了 QML 警告：Connections 不能再把 Window.window 当 Item 目标，相关监听已移除。

### v0.87 MT 延迟范围与 10ms 编码（2026-11-25）

- 高级键页 MT 判定延迟输入范围改为 10-1000ms，步进 10ms，默认 10ms。
- 协议第三字节 raw = ms / 10（官方采用同样转换）；读取时显示 raw * 10。
- CLI bind-mt 的 --delay 也改为毫秒，默认 10，写入前编码。
- 真机验证：150ms 写入第三字节 0x0F，读回 150ms；restore-all 回基线。

### v0.88 MT 手动输入自动取整（2026-11-25）

- MT 判定延迟手动输入时自动近似到最近的 10ms（10-1000ms）。
- 例如 123 → 120，125 → 130，超出范围则夹到 10/1000。
- 后端写入前仍会再按 ms/10 编码，保证协议值合法。

### v0.89 死区术语与 1.00mm 上限（2026-11-25）

- 行程页右侧字段改名：按下（触发）→ 触发死区；抬起（重置）→ 重置死区。
- 预览图例同步：按下（触发）→ 触发死区；抬起（重置）→ 重置死区。
- RT 图例改名：快速触发 → 按下 RT；快速释放 → 抬起 RT。
- 死区设为 0 时显示提示：死区为0时，会出现手指轻微抖动就判定为按键按下/释放的情况，请谨慎设置。
- 死区上限从 1.27mm 收紧到 1.00mm：界面输入、CLI 与 n68.patch_entry 均拒绝 >1.00；实测 1.01 会被拒绝。

### v0.90 键帽参数小字与悬浮提示（2026-11-25）

- 行程页键盘图右上角新增「参数小字」开关，默认关闭。
- 开启后键帽显示：触发行程（左上，蓝）、按下 RT（左下，青）、抬起 RT（右下，橙）。
- 鼠标悬浮任意键显示悬浮提示：触发行程、按下/抬起 RT、触发/重置死区、RT/连续 RT 状态；提示跟随鼠标位置，不依赖小字开关。
- 校准模式下不显示小字和提示。

### v0.91 悬浮提示跟随鼠标位置（2026-11-25）

- 修复悬浮提示总在键盘左上角的问题：HoverHandler 的 point 是按键局部坐标，之前没有加上按键在 KeyboardView 中的偏移。
- 现在把局部坐标转换为 KeyboardView 坐标，提示跟随鼠标；靠边时自动夹回可视区域。
- 无鼠标坐标时仍回退到按键附近显示。

### v0.92 RT 开启时才显示 RT 小字（2026-11-25）

- 参数小字开启时，RT 开启的按键右上角显示小字「RT」。
- RT 关闭的按键不显示右上角 RT；左下/右下的按下 RT、抬起 RT 小字也一起隐藏。
- 触发行程小字始终显示。
- 多选勾选标记与 RT 小字冲突时，RT 小字自动向左让位。

### v0.93 宏拖拽/批量延迟与高级键冲突提示（2026-11-25）

- 宏步骤表新增拖动列：按住行首「≡」拖动到目标位置松开即可调整顺序；原来的 ↑/↓ 保留。
- 宏步骤的按键、方向、延迟仍然可以直接在行内修改，不需要删除重加。
- 新增「延迟清零」「全部 10ms」按钮，一键批量设置所有步骤延迟。
- 高级键页新增冲突提示：选中已有 DKS/MT/TGL/RS/OKS/SOCD/宏 绑定的键，再改绑定类型时显示警告；
  点「应用绑定」会弹确认框，确认后才解除旧高级键并写入新绑定。

### v0.94 搭档键冲突提示（2026-11-25）

- 配对类高级键（RS/OKS/SOCD）除检查当前键外，也检查搭档键是否已被其他高级键占用。
- 搭档键被占用时显示：搭档键 #N 已被 DKS 占用，请先解除该搭档键的高级键。
- 此时「应用绑定」禁用，避免写入后才报错；需要先到搭档键上解除高级键。
- 如果当前键和搭档键已经是同一配对，不误报冲突。

### v0.95 宏拖拽视觉反馈（2026-11-25）

- 删除「延迟清零」「全部 10ms」两个批量按钮及相关代码。
- 拖动宏步骤时：
  - 原行原地变灰；
  - 鼠标旁显示深色悬浮条（第 N 步 · 方向 按键 · 延迟）；
  - 目标插入位置显示白色横线；
  - 松开后按白线位置插入。
- 保留行首「≡」拖动柄和原来的 ↑/↓ 按钮。

### v0.96 宏拖拽同步与亮色适配（2026-11-25）

- 松手后立即重置拖拽状态并重排模型，调用 ListView.forceLayout()，不需要再移动鼠标才同步。
- 被拖动的行改为整体变暗（opacity 0.45），不再铺灰色背景。
- 插入位置横线改为主题次要文字色、1px、70% 透明度，暗色模式更低调。
- 悬浮条背景/边框/文字改用 HusTheme 颜色，亮色模式自动适配。

### v0.97 拖拽悬浮条起点修复（2026-11-25）

- 按下拖动柄时立刻用当前鼠标位置更新悬浮条坐标和插入目标，不再沿用上一次拖拽释放的位置。
- 拖拽结束清空鼠标坐标缓存；第二次拖动无需移动鼠标即可从按下位置显示。

### v0.98 弹窗按钮关闭修复（2026-11-25）

- HusModal 的确认/取消按钮只发信号，不会自动关闭弹窗。
- 所有弹窗的 onConfirm 在执行动作后显式调用 close()；onCancel 也调用 close()。
- 涉及：宏录制确认、应用到全部行程/RT、高级键冲突、危险 FN 绑定、备份还原。
- 右上角叉号原本就调用 close()，行为不变。

### v0.99 拖拽时禁用列表滚动（2026-11-25）

- 按住宏步骤拖动柄时，步骤 ListView 的 interactive 设为 false，拖拽期间页面/列表不再上下滚动。
- 拖动柄 MouseArea 设置 preventStealing，避免拖动手势被滚动容器抢走。
- 松手后恢复列表滚动。

### v1.00 清理 QML 参数注入警告（2026-11-25）

- 宏步骤拖动柄的 onPressed / onPositionChanged / onReleased 改用箭头函数显式接收 mouse 参数。
- 消除 qt.qml.context 的 “Parameter mouse is not declared. Injection of parameters into signal handlers is deprecated” 警告。
- 行为不变。

### v1.01 键灯页亮色模式对比度修复（2026-11-25）

- 逐键颜色 [0,0,0] 在 face 中视为“未设置”并使用主题底色，但标签对比色仍按黑色算成浅色文字，亮色模式下白底白字。
- perkeyContrast 现在与 face 使用同一规则：全黑回退到主题文字色，亮色模式可正常看清键名。

### v1.02 GUI 单实例锁（2026-11-25）

- app/main.py 启动时用 QLockFile 获取临时目录下的 LibreLions-NANO68.lock。
- 第二个 GUI 实例会直接退出并提示“LibreLions 已在运行”，避免两个进程同时抢 HID。
- 锁不覆盖 CLI 与官方网页驱动，仍需遵守“同一时间只允许一个驱动进程”。

### v1.03 危险改键与 PgDn 修复（2026-11-25）

- 修正“长按恢复出厂”守卫字符串不匹配：QML 使用 backend.isFactoryResetToken 判断，后端 setKey/setKeyMany 默认拒绝危险 token，确认后才放行。
- 修复 PgDn 选项 token 写成 PGDN 导致的未捕获 SystemExit。
- restore-all 的 func 写入容忍 USB 重枚举无应答，由回读校验决定成败。
- startCalMonitor 失败时恢复 debugMode/亮度快照。
- 新增 keyOptions 全 token 解析、危险 token 必须确认等离线测试。

### v1.04 写入加载遮罩与批量确认（2026-11-25）

- 全局忙碌遮罩：首次读取、写入/回读、备份/还原、校准等设备通信期间，背景变暗，中间显示旋转图标和“正在读取设备配置… / 正在应用修改…”。
- 遮罩会拦截鼠标，避免等待期间重复点击；后端暴露 busy/busyText 属性。
- 初次打开先渲染窗口，再延迟 60ms 读取设备，保证加载遮罩能被看到。
- 多键行程写入、键灯“全部填充/全部关闭”加入确认框，和单键/全量写入保护一致。
- 性能页重新读取时同步轮询率/防抖下拉框。
- restore 增加设备 VID/PID 校验；还原校验失败会自动写回 pre-restore 快照，并报告是否回滚成功。
- 危险 FN 守卫、PgDn token、restore func 重枚举、实时上报失败回滚已包含在 v1.03。

### v1.05 控件同步、响应式布局与日志（2026-11-25）

- 灯效页亮度/速度滑条、全彩开关、颜色选择器在重新读取后显式同步。
- 行程页行程/死区/RT 输入框、RT 开关、轴体下拉在切换按键后显式同步。
- 性能页轮询率/防抖下拉在重新读取后同步。
- 行程页右侧面板改为可滚动，最小窗口下不再裁掉底部按钮。
- 宏步骤列在窄窗口下压缩列宽；1120×720 下仍能显示拖动柄和操作按钮。
- 行程图/胶囊图颜色改为明暗主题两套，并在主题切换时重绘。
- 使用 loguru 写文件日志：%LOCALAPPDATA%/LibreLions/logs/librelions.log（1MB 轮转，保留 3 份）。

### v1.06 窄窗口侧栏与高级键快速读取优化（2026-11-25）

- 行程页/高级键页右侧设置面板宽度随窗口自适应，左键盘区显式分配宽度，1120×720 下不再互相遮挡。
- 高级键页窄窗口下深度/动作 4 列控件改为弹性宽度，避免被右侧裁切。
- 页面标题行在空间不足时省略，不再把四层按钮挤出屏幕。
- 高级键页单键切换触发的快速读取不再弹出全屏忙碌遮罩，避免按住/连续选择时被遮罩打断。

### v1.07 设备选择页与子页面导航（2026-11-25）

- 废弃原“设备信息”页，首次启动显示居中的设备选择页。
- 设备卡片展示键盘缩略图、NANO68 型号、连接状态/固件，点击后进入配置页面。
- 配置页面侧栏去掉“设备”项；左上角“返回设备”回到设备选择页。
- 原 10 页配置变为 9 个配置子页面；截图新增 ui-devices.png。

### v1.08 设备选择页视觉微调（2026-11-25）

- 按参考图调整：左上角“已连接的设备”标题 + 说明，设备卡片居中偏下。
- 卡片改为 505×470，底部信息区显示型号、USB ID、连接/固件状态和进入箭头。
- 刷新入口改为卡片下方的“未识别到设备？请点击 [刷新设备]”。
- 移除设备选择页内的品牌头像行；设备页已从 pages/qmldir 移除。

### v1.09 设备选择页布局再调整（2026-11-25）

- 顶部改为标题/说明在左、连接数量在右，并加分隔线，避免标题单独悬空。
- 卡片背景改为比最深处略淡、但比页面背景更暗的一档，增强卡片层次。
- 卡片左右内边距加大，底部型号/状态/箭头更居中留白。

### v1.10 设备卡片扁化与上下分层（2026-11-25）

- 卡片尺寸从 505×470 调整为 480×410，整体更扁。
- 卡片位置上移，视觉重心更居中。
- 卡片改为上下渐变分层：上半部预览区更亮，下半部信息区保持深灰。
- 左右内边距继续保留，底部信息区不贴边。

### v1.11 设备卡片悬停高亮（2026-11-25）

- 参照 HusButton 文本按钮的 hover 逻辑，为设备卡片增加：
  - hover 时叠一层低透明度主色 tint
  - 卡片边框切到主色
  - 卡片外圈淡主色高亮描边
  - 按下时 tint/描边增强，卡片轻微缩放
- 进入/离开 hover 与按下状态都有过渡动画。

### v1.12 设备卡片可选官方图（2026-11-25）

- 设备卡片支持本地可选官方图：存在 assets/nano68-official.webp 时显示产品图，缺失时自动回退到自绘键盘缩略图。
- 官方图仅本地使用，不纳入 Apache-2.0/CC BY 4.0，.gitignore 已排除 assets/nano68-official.*。
- 增加 assets/README.md 说明来源/再分发限制；产品名/厂商名仅用于兼容性说明。

### v1.14 侧边栏 ATK 化（2026-11-25）

- 侧边栏宽度调整为 240，顶部增加 NANO68 设备卡（型号、固件/连接状态），点击设备卡返回设备选择页。
- 增加“键盘配置”分组标题。
- 导航改为自绘列表：
  - 选中项使用填充背景 + 左侧主色短条 + 主色图标
  - hover 有浅色背景与文字/图标变化
  - 行高 42，图标 17，文字 14
- 保留底部许可证说明。

### v1.15 侧边栏与顶栏精简（2026-11-25）

- 删除配置页左上角“返回设备”按钮，返回设备选择页统一走侧栏设备卡。
- 删除配置页右上角“已连接 · 固件”提示，只保留“刷新”。
- 侧栏设备卡状态文字改为灰色，去掉右侧箭头。
- 删除侧栏底部“Apache-2.0 · 非官方工具”小字。
- 侧栏未选中项不再使用灰色文字/图标；选中项只保留左侧紫色竖条和背景色，图标与文字同色。

### v1.16 侧栏品牌行与首页按钮（2026-11-25）

- 左上角改为：品牌闪电头像 + LibreLions + 右侧“↶ 首页”按钮。
- 去掉“NANO68 控制中心”副标题，设备信息统一由下方设备卡展示。
- 侧栏内容左边距增加到 20，品牌/设备卡/菜单与窗口左边缘留出安全距离。
- 首页按钮带 hover 背景，点击返回设备选择页。

### v1.17 设备自定义名称（2026-11-25）

- 侧栏设备卡点击改为打开“设备名称”弹窗，不再返回主页；主页仍由“首页”按钮进入。
- 默认名称：MADLIONS Nano 68；支持修改和恢复默认。
- 自定义名称显示在主页设备卡和侧栏设备卡；超长名称自动省略。
- 名称按设备本地标识保存到 %LOCALAPPDATA%/LibreLions/devices.json。
- 设备标识由 USB 序列号 + HID 端口实例组成：USB 序列号为固件提供的 2024-04-25，端口实例来自 Windows HID 路径。
  - 可区分同时连接在不同 USB 口上的同型号键盘；
  - 如果键盘换到另一个 USB 口，Windows 端口实例变化，自定义名称会回退到默认名称；
  - 固件没有提供跨端口稳定的每台设备唯一序列号，因此做不到真正的“设备搬家仍记住名字”。
- 弹窗内显示当前设备标识，便于排查。

### v1.18 本地配置管理页（2026-11-25）

- 原“备份”页改为“配置”页，侧栏/页面标题统一为“配置”。
- 配置只保存在电脑本地（%LOCALAPPDATA%/LibreLions/profiles/<设备标识>/），不写键盘板载存储。
- 支持：
  - 新建配置：保存当前整机配置
  - 应用配置：先确认，再写入并回读校验
  - 重命名、删除
  - 导入/导出 JSON 配置
  - “应用中”标记；最后应用的配置会持久化
- 配置按设备标识隔离，同型号键盘不会互相覆盖配置列表。
- 设备标识沿用 USB 序列号 + HID 端口实例；换 USB 口后配置列表会按新标识隔离。

### v1.19 修复新建配置调用参数（2026-11-25）

- backend.createProfile 的 @Slot 声明有两个字符串参数，但方法只接收一个，QML 调用时报 Insufficient arguments。
- 已将 Slot 改为单参数，QML 新建配置弹窗保存流程恢复正常。

### v1.20 配置弹窗先关闭再执行（2026-11-25）

- HusModal 的 onAboutToHide 会为了关闭动画重新置 visible=true，应用配置时主线程被写入阻塞，动画无法结束，弹窗会卡住。
- 新建/重命名/应用/删除配置弹窗现在先关闭动画、立即 close()，再用 Qt.callLater 执行后台操作；加载遮罩能立即出现。

### v1.21 恢复配置弹窗动画（2026-11-25）

- 上一版为了立即关闭弹窗把 animationEnabled 永久关掉了，导致配置页弹窗进出动画丢失。
- 现在仅在提交操作关闭弹窗的瞬间临时禁用动画，close() 后立刻恢复；后续打开/取消仍有完整动画。
- 应用/新建/重命名/删除都走同一个 dismissForWork；提交后加载遮罩仍立即接管。

### v1.22 配置匹配与板载未备份提示（2026-11-25）

- 全量读取时计算当前键盘配置指纹，并与所有本地配置逐项比较：
  - 匹配某个配置 → 该配置显示“应用中”
  - 没有任何匹配 → 列表顶部显示“板载配置 · 未备份”，提供“保存当前配置”
- 手动新建配置时如果与已有配置完全一致，拒绝保存并提示“已存在相同配置：xxx”。
- 指纹覆盖 func/app/travel/4 层键位/宏/DKS/MT/TGL/逐键 RGB；device/info/时间戳不参与比较。
- 应用配置、手动修改灯光/按键等只要最终配置相同，也会自动匹配到对应配置。

### v1.23 全局 toast 提示（2026-11-25）

- 新增 Main 顶层 toast，统一显示 backend.message，3 秒后自动消失。
- 配置页错误/重复提示改为 backend.showToast，不再依赖页面内 HusMessage。
- 修复手动保存重复配置时没有可见提示的问题。

### v1.24 toast 改为单条自定义控制器（2026-11-25）

- 查清 HusMessage 不显示的原因：它继承 Item，没有 implicitWidth/implicitHeight；不 anchors.fill 时宽高为 0，内部 Column 宽度也是 0，toast 被裁掉。
- anchors.fill 后能显示，但 HusMessage 内部是消息队列，连续消息会叠多层；close(key) 不能可靠清掉前一条。
- 为保证只显示一条瞬时 toast，改回 Main 顶层自定义 Rectangle + Timer 控制器；backend.showToast 只负责写 message，Main 统一展示。
- 配置页重复提示、错误提示继续走 backend.showToast。

### v1.25 改回官方 HusMessage toast（2026-11-25）

- Main 使用官方 HusMessage，anchors.fill: parent + z:20000，解决之前零尺寸导致完全不显示的问题。
- backend.showToast 只负责写入 message 信号，Main 接到后调用 messenger.info。
- 官方组件内部是消息队列，连续消息会纵向堆叠；这是官方行为，不再用自定义单条 controller。
- 配置页重复提示、错误提示继续走 backend.showToast。

### v1.26 消息提示统一为官方 HusMessage（2026-11-25）

- 全应用只保留 Main 中一个 HusMessage 实例（anchors.fill + z:20000）。
- 页面不再维护自己的 toast：统一调用 backend.showToast，或由 backend._say 发出 messageChanged，Main 统一显示。
- 移除了之前的自定义 toast 代码路径；官方组件的队列会按 duration 自动销毁。

### v1.27 toast 改为底部向上堆叠（2026-11-25）

- 官方 HusMessage 只支持从顶部向下堆叠，没有底部模式。
- 基于其源码派生 BottomMessage：保留官方消息卡、图标、阴影、动画、队列和自动销毁逻辑，只把内部 Column 改为 anchors.bottom，增加 bottomMargin。
- Main 使用 BottomMessage；连续消息从窗口正下方往上堆，最新一条在最下面。
- 派生文件保留 PyHuskarUI 的 Apache-2.0 头，并在文件顶部注明来源。

### v1.28 板载配置行与保存配置行对齐（2026-11-25）

- “未备份”badge 从行中间移到“板载配置”标题后，位置和已保存配置的“应用中”badge 一致。
- 左侧板载标识块、标题/副标题、右侧保存按钮保持与普通配置行同一行高和对齐方式。

### v1.29 badge 左对齐与板载高亮（2026-11-26）

- “应用中”badge 从行尾移到配置名称后，与“未备份”badge 位置一致；长名称在 badge 前省略。
- 板载配置行套用与“应用中”配置相同的主色边框和主色左侧标识块。

### v1.30 pre-restore 快照自动归档（2026-11-26）

- pre-restore 快照从当前工作目录迁移到 %LOCALAPPDATA%\LibreLions\pre-restore\。
- 启动时自动迁移旧目录中的 pre-restore-*.json，并只保留最近 10 份。
- GUI 还原/应用配置、CLI restore-all 共用同一套归档逻辑。
- 成功还原的最近快照仍保留，作为短期的 undo/故障恢复缓存；更旧的自动清理。

### v1.31 忙碌遮罩与弹窗暗度统一（2026-11-26）

- BusyOverlay 背景从自定的黑色 0.55/0.30，改为 HusTheme.Primary.colorBgMask。
- 和 HusModal 的 colorOverlay 使用同一个主题色，加载遮罩与设备名称/配置弹窗的暗度一致。

### v1.32 首次启动无设备空状态（2026-11-26）

- 新增 backend.deviceSeenThisSession：仅在本次启动至少成功连接过一次键盘后为 true。
- 启动时从未连接过设备：设备页显示空白键盘示意图 + “未找到兼容的键盘”，不显示“未连接”设备卡。
- 本次启动连接过、后来断开：仍显示设备卡和“未连接”，方便重新刷新/识别。
- 首次连接失败提示改为“未找到兼容的键盘”。

### v1.33 无设备时不再预读宏（2026-11-26）

- MacroPage 在页面创建时无条件调用 readMacros，StackLayout 提前创建所有页面，导致无设备启动时额外弹出“读取宏失败：NANO68 not found”。
- 现在 MacroPage 仅在 dev.ok 时加载宏；连接设备/页面可见时按需加载，断开后重置加载标记。
- 无设备启动只保留设备页的“未找到兼容的键盘”空状态提示。

### v1.34 修复 MacroPage 重复 onVisibleChanged（2026-11-26）

- v1.33 为宏页面加按需加载时，又写了一个 onVisibleChanged，和已有的录制停止 handler 冲突。
- QML 报 Property value set multiple times，导致 MacroPage 不可用、主界面加载失败。
- 现已合并成一个 handler：不可见时停止录制；可见且已连接时按需加载宏。

### v1.35 断开设备卡可关闭（2026-11-26）

- 本次启动连接过、但当前断开的设备卡右上角增加红色 ×。
- 点击后调用 backend.dismissDisconnectedDevice()，清空本次启动的已连接标记，回到“未找到兼容的键盘”空状态。
- 之后刷新并连接成功，设备卡会重新出现。

### v1.36 关闭按钮缩小弱化（2026-11-26）

- 断开设备卡的 × 从 36px 红色描边改为 26px 无边框。
- 默认灰色，hover 才出现浅色背景，不再抢设备卡主体。

### v1.37 设备在线探测与断连回首页（2026-11-26）

- backend 每 2.5 秒轻量枚举一次 HID 接口，不打开设备、不干扰当前操作。
- 连续 2 次未发现当前设备才判定断开，避免写入后 USB 重枚举的瞬时误报。
- busy 期间跳过探测；断开只触发一次，重新连接成功后会重置。
- 在配置页检测到断开：显示“设备已断开”toast，并回到设备主页；主页显示断开设备卡（本次启动连接过）。
- 未使用 WM_DEVICECHANGE，避免额外窗口句柄/Win32 消息过滤复杂度；当前频率下 SetupAPI 枚举开销很低。

### v1.38 主页自动等待设备接入（2026-11-26）

- 主页无设备、或断开设备卡状态下，backend 每 5 秒轻量枚举一次兼容 HID。
- 发现兼容设备后自动走 refresh 连接流程：读取状态、更新设备卡、显示“已连接”提示。
- 仅在 viewMode=devices 且当前无设备时启用；进入配置页或已连接后自动停止轮询。
- 自动连接失败不弹错误，避免设备被其他程序占用时每 5 秒刷提示。

### v1.39 自绘品牌标题栏（2026-11-26）

- 使用 HusWindow 自带的 HusCaptionBar，不新建顶层窗口。
- 标题栏高度改为 40，背景使用 colorBgContainer。
- 左侧通过 winNavButtonsDelegate 自绘品牌区：闪电头像 + LibreLions + NANO68。
- 右侧通过 winExtraButtonsDelegate 增加连接状态；主题切换、最小化/最大化/关闭继续使用官方 caption 按钮。
- 页面标题只在内容区显示，标题栏不再重复“灯效/配置”等页面名。
- 未复制 ATK 的更新/通知/设置图标；当前没有对应功能的入口不添加。

### v1.40 标题栏品牌与首页入口整理（2026-11-26）

- 删除标题栏的 NANO68 小字和连接状态，只保留 LibreLions 品牌。
- 删除侧栏顶部重复的 LibreLions 品牌行；侧栏从设备卡开始。
- “首页”从侧栏移到标题栏右侧，用 Home 图标；仅在配置页显示，点击回到设备主页。
- 标题栏右侧顺序：主题切换、首页（配置页）、最小化/最大化/关闭。

### v1.41 首页按钮回到标题旁（2026-11-26）

- 删除标题栏右侧的单图标 Home 按钮。
- 恢复之前的「↶ 首页」58×30 按钮样式，放到 LibreLions 标题右侧。
- 仍只在配置页显示；设备主页隐藏。

### v1.42 分页分割线整理（2026-11-26）

- 删除 Keys/PerKey/Advanced/Macro/Remap 页面内的横向分割线。
- 左右分栏页面只保留一条竖向分割线，使用 HusTheme.Primary.colorBorder：
  - 亮色下是暗灰
  - 暗色下是亮灰
- 左右栏间距从 14 调整为 6 + 1px 分割线 + 6，总间距基本不变。

### v1.43 移除卡片外圈描边（2026-11-26）

- 删除各页卡片、宏/校准/配置容器、侧栏设备卡、主页设备卡箭头圆环的外圈描边。
- 亮色模式下不再出现一圈白色线框；暗色模式也同步去掉。
- 保留：
  - 配置行的“应用中”主色高亮
  - 板载配置的主色高亮
  - 左右分栏的唯一 colorBorder 竖线
  - 键盘图、DKS 单元格等功能性边框

### v1.44 左右分栏布局统一（2026-11-26）

- Keys / PerKey / Advanced / Remap 的右侧栏统一为 380px，竖向分割线位置一致。
- 左侧键盘区域宽度按同一公式计算，键盘初始横向位置统一。
- Remap 键值网格按钮宽度 70→64，适配 380px 右栏仍保持 5 列。
- 空状态提示统一为“未选择按键（点击左侧键盘图选择）”。
- 操作提示统一为“点击键盘图选择按键 → 右侧…”。

### v1.45 行程页最小窗口自适应（2026-11-26）

- 行程页新增 narrow 判断：左侧键盘面板不足 620px 时进入紧凑布局。
- 紧凑布局下：
  - “参数小字”缩为“小字”
  - 层按钮文案缩短为 普通/FN1/FN2/FN3
  - 左卡片开启 clip，避免内容越过右侧栏
  - 行程预览胶囊宽度 300→220
- 修复最小窗口时标题、键盘、预览图越过右侧栏造成的遮挡。

### v1.46 RT/死区批量写入补全（2026-11-26）

- “RT 应用到全部”现在同时写入：
  - RT 开关/连续快速触发状态
  - 按下 RT 值
  - 抬起 RT 值
- 新增“死区应用到全部”，与行程/RT 的批量按钮逻辑一致：
  - 需要先选中按键
  - 弹确认框
  - 写入全部物理按键并回读校验
  - 同时写入触发死区和重置死区
- 确认框会显示当前要写入的具体值。

### v1.47 宏页空状态与拖拽框（2026-11-26）

- 宏步骤为空时，右侧显示友好提示：
  - 当前宏暂无步骤
  - 点击「添加步骤」开始编辑，或点「录制宏」自动记录按键。
- 步骤列表为空时隐藏空 ListView，只显示提示。
- 删除宏拖拽幽灵卡的白边框，亮色模式下不再出现白色框线。

### v1.48 浮层描边跟随主题（2026-11-26）

- 宏拖拽幽灵卡恢复 1px 描边，颜色改用 HusTheme.Primary.colorBorder：
  - 亮色：暗灰
  - 暗色：亮灰
- 键盘图悬停行程提示卡同样改用 colorBorder，不再使用偏弱的 secondary。

### v1.49 行程页未选键空状态（2026-11-26）

- 行程页右侧改为与高级键一致的未选择状态：
  - 仅显示“未选择按键（点击左侧键盘图选择）”
  - 增加“请先在键盘图上点击一个按键。”
  - 隐藏行程/死区/RT/轴体/全局写入等所有参数区
- 选中按键后才恢复完整参数面板。

### v1.50 导航重组为 7 个主页面（2026-11-26）

- 侧栏主导航调整为：按键 / 灯效 / 行程 / 高级键 / 宏 / 校准 / 配置。
- “改键”更名为“按键”，并排到第一位；页面内“改键”标题同步改为“按键设置”。
- “键灯”不再是独立侧栏项，改为“灯效设置”的子页 Tab。
- “性能”不再是独立侧栏项，改为“行程设置”的子页 Tab。
- 主页面标题在子页模式下显示“灯效设置 / 行程设置”，右侧有两个小 Tab 切换子页。
- 截图脚本仍保留 ui-lighting/ui-perkey/ui-keys/ui-performance 四张子页截图。

### v1.51 子页入口与面包屑（2026-11-26）

- 灯效页底部增加“相关设置 → 键灯”入口卡；行程页右栏底部增加“相关设置 → 性能”入口卡。
- 入口卡参考微软设置列表：相关设置标题、图标、名称、右侧箭头，使用主题填充和 hover。
- 进入子页后，顶部改为面包屑：
  - 未进入子页：只显示“灯效设置 / 行程设置”
  - 进入子页：显示“灯效设置 › 键灯”或“行程设置 › 性能”
  - 点击面包屑父标题返回主页面
- 顶级 Tab 按钮移除，入口改由页面底部的相关设置卡承担。

### v1.52 导航命名与默认页修正（2026-11-26）

- 主页面标题恢复为「灯效」「行程」，不再带“设置”后缀。
- 「键灯」统一改名为「自定义键灯」（入口卡、子页面包屑、页内标题）。
- 入口卡增加 1px HusTheme.Primary.colorBorder 标准描边。
- 「按键」恢复为「改键」。
- 默认进入页改为改键页；每次从主页重新进入设备都固定回到改键页，并重置灯效/行程子页 Tab。

### v1.53 入口卡与主页描边统一（2026-11-26）

- 相关设置入口卡背景改为透明，和默认按钮背景一致；取消 hover 变亮/变暗，只保留标准描边和箭头。
- 设备主页卡片删除外层紫色 hover 描边，只保留卡片自身内描边。
- 内描边颜色改为 HusTheme.Primary.colorBorder：
  - 亮色模式暗灰
  - 暗色模式亮灰
- 与系统/UI 库的标准描边色保持一致。

### v1.54 描边高亮对齐组件库（2026-11-26）

- 设备主页卡片恢复内描边高亮，不再使用外层紫色 outline：
  - 默认 colorBorder
  - hover colorPrimaryBorderHover
  - pressed colorPrimaryBorderActive
- 相关设置入口卡同样使用组件库的默认/hover/pressed 描边色。
- 保持背景透明，不随 hover 变亮或变暗。

### v1.55 校准/宏页细节修复（2026-11-26）

- 删除设备主页标题下方的横向分割线。
- 校准页：
  - 亮色模式校准键盘不再强行使用深色底；未进入状态时使用主题浅底，校准状态使用主题警告/成功/错误浅底。
  - 提示卡改用 colorWarningBg/colorWarningText，亮色下不再出现深棕底。
  - 开始/保存校准按钮设置 focusPolicy: NoFocus，避免未校准时按空格误触发保存（连续弹“实时上报未开启”）。
- 相关设置入口卡图标颜色改为和文本一致，不再固定紫色。
- 宏页：
  - 最小窗口隐藏顶部说明文字，避免撑宽右侧栏。
  - 底部提示使用 WrapAnywhere，避免水平裁切/覆盖。

### v1.56 空格误触与校准配色二次修复（2026-11-26）

- 宏页 compact 阈值从 1240 降到 1040：默认窗口显示顶部说明，只有最小窗口才隐藏。
- 页面内 HusButton 统一设置 focusPolicy: NoFocus，避免点击后焦点残留、按空格误触发按钮（如切换颜色/应用）。
- 校准页：
  - 亮色校准状态色从几乎透明的主题浅底改为更明确的中性黄/绿/红（#f5d06f / #8fd3a7 / #e9a29a）。
  - 暗色提示卡背景改为 #3b2a12，文字 #ffd8a8，提高可读性。

### v1.57 页面切换重置焦点（2026-11-26）

- Main 的 content 作为焦点接收区；切换页面、子页、进入/离开设备时统一调用 resetFocus。
- 使用 Qt.callLater 延后到页面切换完成后执行，避免新页面初始化重新抢焦点。
- 重新进入任意界面时，不再保留上次 HusInput/HusSelect 等控件的焦点。

### v1.58 行程页移除层切换（2026-11-26）

- 行程参数按物理按键生效，不需要上层切换。
- 删除行程页普通层/FN1/FN2(Mac)/FN3 四个按钮。
- 键盘图固定展示普通层，选择按键后直接编辑行程/RT/死区。
- 移除“上方按钮只切换键盘图标签层”的过时提示。

### v1.59 滚动行为统一（2026-11-26）

- 原因：Keys/Macro 原本显式配置了 ScrollBar 和 StopAtBounds；Lighting/Performance/Advanced/Remap 以及配置列表/侧栏列表没有配置，Flickable 默认允许拖拽越界并回弹，也没有可见滚动条。
- 统一处理：
  - 所有可滚动页面添加 ScrollBar.vertical
  - 添加 boundsBehavior: Flickable.StopAtBounds，不再滚过头回弹
  - Remap 右栏改为整栏 Flickable，选项 Flow 不再嵌套滚动
  - Advanced 右栏 contentHeight 改为 panel.implicitHeight + 28
  - 配置列表、侧栏导航补上滚动条
- 滚动条按需显示；内容不足时不占位。

### v1.60 改键页仅按键区滚动（2026-11-26）

- 取消改键页右栏整栏滚动，标题、选中信息、分类 Tab、应用按钮和底部说明固定。
- 只有键值网格使用独立 Flickable + ScrollBar + StopAtBounds。
- 滚轮只滚动按键区，操作按钮始终可见。

### v1.61 宏步骤拖拽自动滚动（2026-11-26）

- 拖动宏步骤时，步骤列表上下各设触发区（64px 或列表高度 20% 取小值）。
- 指针在触发区内时，启动 16ms 定时器平滑滚动：
  - 越靠近边缘滚动越快
  - 鼠标离开列表或离开触发区立即停止
  - 滚动到顶部/底部后自动停住
  - 松开或取消拖拽时停止
- 滚动过程中同步重算 dropTargetIndex，步骤仍可正确插入。

### v1.62 灯效速度档位与亮度警告（2026-11-26）

- 主灯/箱灯速度滑条改为 5 档吸附：
  - stepSize 1 + SnapAlways
  - 0/1/2/3/4 五档平均分布
- 速度显示从 x/4 改为 0% / 25% / 50% / 75% / 100%。
- 主灯亮度 >60% 时显示“背光灯亮度高于 60%…”谨慎提示。
- 箱灯亮度 >60% 时显示对应谨慎提示。

### v1.63 高级键功能说明（2026-11-26）

- 高级键页选中按键并选择绑定类型后，在类型下拉框下显示对应功能说明：
  - MT：单击/长按、切层与单击判定延迟
  - DKS：按压/松开程度绑定 1–4 个动作
  - TGL：按一次持续触发，再按取消
  - RS：两键深度监控与触发关系
  - OKS：两键互绑，释放一个触发另一个
  - SOCD：对立键同时按下的模式处理
  - 宏：按键执行宏步骤

### v1.64 重进页面重置滚动位置（2026-11-26）

- 性能页两个下拉框用 Row + 等宽绑定，宽度始终各占一半，不随文本内容变化。
- 各页面记录自己的滚动容器；页面重新可见/重新进入时统一回到顶部：
  - 灯效、性能：主 Flickable
  - 改键：键值网格 Flickable
  - 行程、高级键：右栏 Flickable
  - 宏：宏槽位列表与步骤列表
  - 配置：本地配置列表
- 子页切换、设备进入/退出后也不会保留上次滚动位置。

### v1.65 页面切换过渡（2026-11-26）

- 页面切换采用标准 Qt Quick ParallelAnimation，不引入第三方组件。
- 新页面淡入（180ms）+ 轻微上浮（220ms，8px），OutCubic 缓动。
- 关闭 HusTheme.animationEnabled 时动画时长自动为 0。
- 覆盖侧栏页面和灯效/行程子页切换；页面切换完成后仍会重置焦点和滚动位置。

### v1.66 主页进配置快速淡入（2026-11-26）

- 从设备主页进入配置页时增加 120ms 快速淡入，不带上浮。
- 进入设备时抑制普通切页动画，避免两个 opacity 动画互相抢目标。
- 关闭 HusTheme.animationEnabled 时同样自动为 0ms。

### v1.67 整页过渡与主页淡入（2026-11-26）

- 切页动画范围扩大为整个配置页：标题、面包屑、刷新按钮和页面内容一起淡入/上浮，侧栏保持不动。
- 点击首页返回设备主页时，设备主页使用相同节奏的淡入 + 轻上浮（180ms / 220ms）。
- 从主页进入配置仍使用更快的 120ms 整页淡入。
- 进入配置时继续抑制普通切页动画，避免 opacity 动画冲突。

### v1.68 主页/配置整窗淡化（2026-11-26）

- 从设备主页卡片进入配置：整个窗口内容（含左侧栏）一起淡入 120ms，不带上滑。
- 从配置页点击首页返回：整个窗口内容（含左侧栏）一起淡出 120ms，再切回设备主页，不带上滑。
- 侧栏、内容、标题一起参与主页面切换动画。
- 配置页内部功能页切换仍使用原来的淡入 + 上滑（180ms / 220ms），侧栏保持不动。

### v1.69 返回主页改为渐显（2026-11-26）

- 从配置页点击首页：不再淡出配置页，立刻切回设备主页。
- 主页内容先隐藏，再用 120ms 渐显，不带上滑。
- 首页卡片进入配置：仍为整个窗口内容（含侧栏）120ms 淡入。
- 配置页内部功能页切换：仍为 180ms 淡入 + 220ms 上浮。

### v1.70 主页设置入口（2026-11-26）

- 设备主页右下角新增加独立设置按钮（齿轮），不占用侧栏配置页。
- 新建设置页，参考 Ant Design 的左右分栏与卡片布局：
  - 界面设置：语言（简体中文）、主题（浅色/深色/跟随系统，立即生效）、配色展示
  - 关于 LibreLions：版本、版权/许可证、项目说明、GitHub 仓库、查看日志
- 设置页支持返回/关闭/Esc，覆盖整个内容区域；主题切换即时应用到设置页和主界面。
- 后端新增 appVersion() 与 openLogFolder()。

### v1.71 设置页首页按钮与主题持久化（2026-11-26）

- 设置页删除“返回”和“关闭”按钮，统一使用标题栏的「↶ 首页」按钮退出。
- 打开设置页时标题栏首页按钮自动显示；点击它关闭设置并回到主页。
- 主题设置持久化到 %LOCALAPPDATA%\LibreLions\ui-settings.json：
  - 无配置文件时默认深色（1）
  - 浅色/深色/跟随系统（0/1/2）均会保存
  - 启动时自动读取并应用
  - 标题栏主题切换按钮也会同步保存
- “github 仓库”文案改为“GitHub 仓库”。

### v1.72 系统强调色与真实取色器（2026-11-26）

- 配色“跟随系统”通过 HusSystemThemeHelper.themeColor 读取系统强调色，并应用为 HusTheme 主色。
- 配色“自定义”启用真实 LColorPicker/HusColorPicker，选色后立即应用为主题强调色。
- 强调色模式与自定义颜色写入 %LOCALAPPDATA%\LibreLions\ui-settings.json，下次启动自动应用。
- 设置页右上角版本号删除；版本信息保留在“关于 LibreLions”。
- 系统强调色变化时，跟随系统模式会实时更新。

### v1.73 跟随系统保留自定义色（2026-11-26）

- 选择「跟随系统」时，取色器不再显示系统强调色，而是保留自定义颜色值。
- 取色器在跟随系统模式下整体变灰并禁用，点击「自定义」后才恢复可用。
- 自定义颜色独立保存，切换主题强调色不会覆盖它。

### v1.74 设置页样式与过渡统一（2026-11-26）

- 设置页左栏选中/未选中样式与配置页统一：42px 行高、选中填充、左侧紫色指示条、14px 文本。
- 界面设置页主题/配色按钮改为正常尺寸。
- 设置大标题右移 10px。
- 界面设置/关于卡片外框改用组件标准 colorBorder。
- 主页设置齿轮改为描边按钮：透明背景、标准边框，图标使用次级文本色，不再用强调色。
- 打开设置页使用与配置页换页相同的淡入 + 上滑（180ms/220ms）；切换界面设置/关于子页也使用该动画。
- 通过标题栏「首页」退出设置时，立即回到主页并让主页 120ms 淡入，与配置页返回主页一致。

### v1.75 设置页面包屑与无上浮进入（2026-11-26）

- 设置页顶部改为页面包屑：首页 › 软件设置。
- 点击面包屑中的「首页」或标题栏首页按钮，均立即返回主页并让主页 120ms 淡入。
- 进入设置页改为整个内容区 120ms 淡入，不再上浮；与主页进配置页一致。
- 设置内部“界面设置/关于”切换仍保留配置页风格的上滑过渡。

### v1.76 设置页面包屑右移（2026-11-26）

- “首页 › 软件设置”面包屑整体向右移动 10px，与内容区留出更自然的间距。

### v1.77 设置进入动画对齐（2026-11-26）

- 首页进设置与首页进配置都调用同一个 contentFadeIn（120ms，OutCubic）。
- 修复设置页上次“界面设置/关于”切换动画未结束时再次进入，可能叠加导致观感变长的问题：
  - 打开设置时停止并复位 sectionAnim
  - 进入动画前先 stop 已在运行的 contentFadeIn

### v1.78 设置入口状态与焦点重置（2026-11-26）

- 撤回 v1.77 对设置进入动画的额外 stop/复位处理。
- 每次打开设置页都强制回到“界面设置”，即使上次退出时停在“关于”。
- 打开设置、切换界面设置/关于时调用 Main 的 resetFocus()，与配置页换页使用同一套焦点重置逻辑。

### v1.79 配置页侧栏悬停高亮（2026-11-26）

- 配置页左侧导航增加鼠标悬停时的浅灰高亮，与设置页左栏一致。
- 选中项保持原有紫色指示条和填充高亮。

### v1.80 导出配置文件名预填（2026-11-26）

- 点击「导出」时，用当前配置名称生成默认文件名并填入系统保存对话框：
  - 自动去掉 Windows 不允许的文件名字符
  - 已有 .json 后缀不会重复添加
  - 保留上次选择的导出目录，文件名部分预先填好

### v1.81 文档同步与缺陷修复（2026-11-26）

- 文档与代码对齐：README/PROJECT/AUDIT/ROADMAP/HANDOFF/REVIEW 的规模数字、页面清单与版本号统一到 v1.81（n68.py 2420 行、backend.py 2473 行、QML 7228 行、离线测试 47 项）。
- 6 项已验证缺陷修复：高级键切换按键时表单残留上一键 MT/DKS 参数；设备已连接仍显示「未识别到设备？请点击刷新设备」；改键页「恢复出厂」实为单键恢复并改为「恢复默认键值」+ 确认框；灯效/性能页「重新读取」未真正读设备；校准保存回读校验亮度/debugMode；配置页操作失败重复 toast。
- 47 项离线测试保持全通过（帧/应答/高级键/宏/校准/焦点守卫等）。
- git 仓库初始化：基线提交 5e9e50a；.gitignore 排除 archive/、backups/、captures/、*.bin、pre-cal-*.json、.cal-session.json 与可选官方产品图等本地材料。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.81.0。
- docs/ui-devices、lighting、perkey、remap、keys、performance、advanced、macro、calibration、config 共 10 张页面截图按 v1.81 重新生成（`python -m app --shots`，本机当前浅色主题）。

### v1.82 数据安全加固与主题对比度修复（2026-11-26）

- 高级键绑定事务化：bindMT / bindDKS / bindTGL / bindPair 写入失败会自动回滚旧 keymap、旧槽位与旧 travel；回滚失败时自动清理无引用的孤儿槽位，失败信息附带「已回滚／回滚失败」提示。
- 孤儿槽位工具：n68.py 新增纯函数 `orphan_slots()` 与 CLI 子命令 `clean-orphans`（默认 dry-run，`--apply` 写 0 并回读校验）；app/backend.py 新增 `orphanReport()` / `cleanOrphanSlots()` 两个 Slot（GUI 一键清理入口尚未做）。
- restore / applyPerf 的忙碌遮罩全程连续、不再闪断，并新增阶段文案：读取当前配置 / 保存 pre-restore 快照 / 写入设备 / 等待设备重连 / 回读校验 / 回滚；长操作在阶段间泵事件保持遮罩动画，不引入线程。
- 数据安全：本地配置档 JSON 改为原子写（临时文件 + `os.replace`）；dump 新增 `schema=1`（旧备份兼容、未来 schema 被拒绝）；后端用 loguru 记录写失败 / 回滚 / 清理。
- 主题对比度修复：键盘图参数小字与悬停提示补亮色/深色两套；行程页预览图例色与图表一致；warning 文字改用成对 token（亮色 `colorWarningText` / 暗色 `colorWarning`，涉及灯效/行程/键灯/高级键/宏页）；搭档键黄框使用成对色。
- 55 项离线测试全通过（新增孤儿槽位检测 4 项、dump schema 4 项）；版本入口 app/main.py 的 setApplicationVersion 设为 1.82.0。

### v1.83 键盘测试页与孤儿槽位清理入口（2026-11-26）

- 新增独立「键盘测试」页 `app/qml/pages/TestPage.qml`（562 行）：用 0xA0 实时调试帧驱动全键盘热力图与实时统计（已按下键数 / 最大行程 / 最近按键）；实时上报复用 startCalMonitor / stopCalMonitor，测试期间临时关闭背光，关闭页面自动恢复；只读不写，不改动任何键盘配置。（该实现已于 v1.84 重构为本地按键事件版本）
- 入口与导航：主页（设备选择页）左下角、设置齿轮左侧新增「键盘测试」pill 按钮；页面为独立全屏覆盖层（不占侧栏），面包屑「首页 › 键盘测试」可返回，Esc 关闭；与设置层互斥，标题栏首页按钮在测试页时关闭测试页。（v1.84 起已移除 Esc Shortcut，改为点「首页」面包屑或标题栏首页按钮关闭；v1.86 起入口移至主页右下角、设置齿轮左侧 12px）
- Main.qml 接入 testOpen；`python -m app --shots` 增加 test 页，现共 11 页截图（新增 docs/ui-test.png，其余 10 张同步重生成）。
- 高级键页新增孤儿槽位检测与清理入口：检测到无 keymap 引用的 MT/TGL/DKS 槽位时显示 warning 提示 +「清理」按钮，确认弹窗后调用 backend.cleanOrphanSlots()，无孤儿时隐藏（P1-8 GUI 入口完成）。
- 55 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.83.0。

### v1.84 键盘测试页重构（2026-11-26）

- 重构原因：上一版用 0xA0 设备实时上报（临时关背光）做键盘测试，实测卡顿且方向不合适；v1.84 放弃该方案，改为本地 Qt 按键事件捕获。
- 修复：移除 Esc Shortcut（会与按键测试冲突，导致 Esc 无法被测试）；页面关闭改为点左上角「首页」面包屑或标题栏首页按钮，Esc 作为可测试按键会被捕获并计入统计。
- 新实现不产生任何设备 I/O、不与键盘通信：监听本机窗口按键事件（过滤系统自动重复），按键映射到键位后只更新界面状态。
- 交互：键帽按下缩小（scale 0.93）并高亮、松开回弹；三态（按下 / 已释放 / 未测试）；焦点丢失或窗口切后台时自动清掉按下态，避免卡键。
- 本地统计：当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键、APM（10 秒），支持「清空」。（v1.85 已调整：标题改为「统计」并删除说明段，APM 改为 3 秒窗口）
- 提示：Fn 键由硬件处理无法捕获；需窗口在前台；页面只读本地按键。（v1.86 起替换为三行提示文案）
- 入口与页面位置不变（主页左下角 / 独立全屏覆盖层 / 与设置层互斥）；KeyboardView 新增 testPressed / testTested 可视化参数，其它页面外观不受影响；`--shots` 仍为 11 页并重新生成 docs/ui-test.png。（v1.86 起入口移至主页右下角、设置齿轮左侧 12px）
- 55 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.84.0。
- 注：v1.85 对键盘测试页做了细节调整（副标题、统计区命名与说明、固定布局、APM 3 秒、移除右上角「返回首页」按钮、@FN 显示等），见下方 v1.85 条目。

### v1.85 键盘测试页细节调整（2026-11-26）

- 页面副标题改为精确文案「按下键盘上的按键进行测试。」；删除页面右上角「返回首页」按钮，退出仍为左上角「首页」面包屑或标题栏首页按钮（Esc 不退出，作为可测按键被捕获并计入统计，提示块保留说明）。（v1.86 起提示块替换为新三行文案）
- 统计区：「本地统计」标题改为「统计」，并删除其下方说明文字（不再有「数据全部来自本机按键事件…」段落）。
- 键盘图改为固定内容：新增 backend 只读静态布局槽 `testLayout()`（来源 app/layout.json，每项 {match, display, x, y, w}），不再从设备 keymap / labels 读取；@FN 显示为「FN」（不是 FN1）；未连接设备也能正常显示并使用测试页（可测键固定 67）；dev.layout 不再用于本页。
- APM 时间窗口 10s → 3s：显示「APM（3 秒）」，值 = 最近 3 秒按下次数 × 20；刷新 Timer 1000ms → 500ms，空闲 3 秒归 0。
- 其余（本地按键事件、按下缩小/回弹、三态、清空、失焦清空、主题等）不变；`--shots` 仍 11 页并重新生成 docs/ui-test.png 等截图。
- TestPage.qml 918 行（v1.86 为 923 行）；app/backend.py 2912 行（新增 testLayout 只读 Slot，共 69 个 @Slot）；55 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.85.0。

### v1.86 键盘测试页布局与入口细节（2026-11-26）

- 测试页主标题「键盘测试」+ 副标题「按下键盘上的按键进行测试。」整体右移 14px（与面包屑视觉对齐），仅排版变化。
- 每次重新进入测试页会清空上次测试内容：当前按下、最大同时、累计次数、已测试键、最近按键、APM 全部归零（复用 clearAll）；隐藏时仍只清按下防卡键；页面内焦点变化不会误清空。
- 主页「键盘测试」入口从原来左下角移到右下角：与设置齿轮同一行、位于齿轮左侧 12px，pill 样式不变（1120×720 不重叠）。
- 黄色提示文案改为三行：「部分按键可能由硬件处理，这些按键无法被捕获。」「如果您更改过某个按键的绑定，该按键可能无法被正常捕获。」「测试时需窗口在前台，本页只读本地按键，不与键盘通信。」（删除旧的 Fn / Esc 退出长说明）。
- 其余（固定布局 / 无设备可用、本地按键事件、按下缩小/回弹、三态、统计、清空、关闭方式、主题等）不变；`--shots` 仍 11 页并重新生成 docs/ui-test.png 等截图。
- TestPage.qml 923 行；55 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.86.0。

### v1.87 修复数字键改键被写成字母（2026-11-26）

- 用户反馈：改键页把 O 改成 4，实际键却变成 A。
- 根因：n68.py 的 `resolve_key()` 先判断 `t.isdigit()` 并返回十进制整数，再做 KC_* 名字匹配；而 GUI 键值网格「数字」组的 token 是裸数字 "0".."9"，于是 "4" 被当作十进制键码 4（= KC_A），写入 0x04 → 键变成 A。
- 影响范围：裸数字 0→KC_NO（禁用）、1→KC_ROLL_OVER、2→KC_POST_FAIL、3→KC_UNDEFINED、5→B、6→C、7→D、8→E、9→F；CLI 的 remap / bind-* 等裸数字参数同样受影响。
- 修复：`resolve_key()` 改为「KC 名字优先、十进制回退在后」；裸数字 "4" 现在正确解析为 KC_4（0x21）、"0"→KC_0（0x27）；原始键码仍可用 `0x04` 这类 0x 前缀写法。GUI 数字键/CLI 数字键参数均已修复。
- 回归测试：新增 4 项（digit token 4→0x21、digit token 0→0x27、全部 0-9 与 KC_ 名字一致、0x 原始键码不受影响），离线测试 55→59 项全通过。
- 本轮仅代码与测试，未写入/改动用户设备配置（修复前设备键位已恢复、与 FULL-BACKUP6 一致）。
- n68.py 2519 行；tests/run_tests.py 311 行；版本入口 app/main.py 的 setApplicationVersion 设为 1.87.0。

### v1.88 改键「Reset」选项改名「写空键」（2026-11-26）

- 改键页「扩展」分组原选项「重置（无功能）」（网格短名 Reset，token NONE）容易误解为「恢复默认」，现改名：完整名「写空键（无功能）」、网格短名「写空键」。
- token 仍为 NONE，行为不变：写入 keymap 条目 FF 00 00（type 0xFF 空键），该键不输出任何功能；与改键页「恢复默认键值」按钮不同——后者读取设备出厂默认并恢复该层默认键，本选项只是把当前键写成空键。
- 纯 UI 文案调整，不涉及协议/设备写入逻辑；59 项离线测试保持全通过。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.88.0。

### v1.89 灯效/宏页未保存保护（2026-11-27）

- 灯效页、宏页每次进入都重置为设备当前状态（丢弃该页未保存编辑）：灯效从最新 dev 快照 syncFromDev；宏调用 backend.readMacros() 重新读取并重置选中宏步骤；进入时都不主动 refresh（不弹「已连接」提示）。（v1.90 起宏页进入改为 readMacrosQuiet 静默读取，显式重新读取仍用 readMacros）
- 有未写入修改时，用户尝试离开页面被拦截：弹「配置未保存」对话框（标题/说明按现有风格），三按钮「留在此页」「放弃并离开」「保存并离开」（保存为主色）。
- 拦截时记录用户本来要去的目标（侧栏目标页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位 M1-M10 切换）；保存/放弃后执行该目标，不是回固定页；留在此页则关闭对话框并保留修改。
- 「保存并离开」调用页面 savePending（灯效 backend.applyLight / 宏 backend.writeMacro），成功才跳转；失败留在当前页、保留编辑与 dirty，用现有 toast 提示。
- 其它：点当前页/同宏槽位不弹窗；设备断开自动回首页不弹窗；应用/保存成功清 dirty；显式「重新读取/刷新」按钮仍为原有直接重置语义（本次未纳入 guard）。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.89.0。

### v1.90 宏页进入静默重读（2026-11-27）

- 问题：v1.89 后每次点开宏页会闪一下全屏加载提示——进入时自动重置为设备状态需要真实读取设备宏区，触发了全局忙碌遮罩。
- 修复：新增 backend.readMacrosQuiet()（静默读取，不显示全屏遮罩，仍真实读取并重置页面，读取失败处理不变）；宏页进入时改用 loadMacros(true) → readMacrosQuiet()；显式「重新读取」按钮仍走普通 readMacros()（用户主动读取，保留加载提示）。
- 灯效页进入本来就用缓存快照，无此问题；其它未保存保护行为不变。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.90.0。

### v1.91 统一弹窗设计（2026-11-27）

- 新增通用组件 `app/qml/components/LModal.qml`（继承 HusModal，全项目唯一弹窗外壳），并注册到 `components/qmldir`。
- 图标规则（tone）：none=无图标；info=InfoCircleFilled + colorInfo；warning=ExclamationCircleFilled + colorWarning；danger=CloseCircleFilled + colorError；图标位于标题左侧并与标题垂直居中。
- 副标题统一用 `description` 属性渲染（沿用 HusModal 主题默认字号/颜色/行高，不再自绘 body 文案；bodyDelegate 只放输入控件等特殊内容）；有图标时副标题与标题文字左对齐。
- 底部按钮顺序统一为 [取消 Type_Default] [次操作 Type_Default] [确认 Type_Primary]，取消在左、主操作在右且主色高亮；三按钮弹窗用于「配置未保存」：留在此页 / 放弃并离开 / 保存并离开。
- 16 个 HusModal 全部迁移为 LModal，tone 归类：none（设备名称、新建配置、重命名配置）；info（清理孤儿槽位、批量写入行程、恢复默认键值）；warning（配置未保存、高级键冲突、应用配置、应用到全部行程/死区/RT、开始录制宏清空步骤、逐键全部填充/关闭）；danger（删除配置、危险绑定长按恢复出厂）。输入型弹窗的说明文字移入 description，body 只留输入控件。
- 所有弹窗按钮统一 `focusPolicy: Qt.NoFocus`；既有 objectName（nameDialog / unsavedGuardDialog / applyProfileDialog / orphanCleanDialog 及 unsaved 三按钮）保留。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.91.0。

### v1.92 弹窗先关闭再执行写入（2026-11-27）

- 问题：用户反馈「配置未保存」弹窗点「保存并离开」时，弹窗与后台「正在保存」的全局忙碌遮罩重叠。
- 根因：确认回调里直接执行设备写入，弹窗关闭动画与忙碌遮罩同屏。
- 修复：LModal 新增 `closeForWork()`（暂存 animationEnabled → 置 false → close() → 恢复动画）；Main.saveUnsavedAndNavigate 改为先 closeForWork 再 Qt.callLater 执行 savePending，成功再跳转、失败留页 + toast。
- 统一范围：同样的「确认后先关闭弹窗、再执行设备写入」模式推广到 RemapPage resetKeyConfirm/factoryBindConfirm、AdvancedPage conflictConfirm/orphanCleanConfirm、KeysPage multiTravelConfirm/allTravelConfirm/allDeadzoneConfirm/allRtConfirm、MacroPage recordConfirm、PerKeyPage bulkConfirm（ConfigPage 原本已用该模式）；AdvancedPage 冗余私有 dismissForWork 删除，统一用 LModal.closeForWork。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.92.0。

### v1.93 忙碌遮罩覆盖标题栏（2026-11-27）

- 问题：弹窗遮罩覆盖整个窗口（含自绘标题栏），但忙碌灰遮罩只覆盖内容区、不盖标题栏，两者不一致，且忙碌时标题栏按钮仍可被点击。
- 修复：BusyOverlay 由 Main content 内的普通 Item 改为 Overlay 层 `T.Popup`（parent: T.Overlay.overlay，尺寸跟随窗口），遮罩 Rectangle + 全屏 MouseArea + 居中忙碌卡片全部覆盖整个窗口（含标题栏）；忙碌期间标题栏/窗口按钮的 QML 点击被拦截。
- Main 中去掉 BusyOverlay 的 anchors.fill/z；forceVisible/textOverride/backend.busy 行为、颜色主题、旋转图标与文案保持不变；初始加载（forceVisible）也覆盖整窗。
- 验证：忙碌时标题栏像素变为遮罩混色、标题栏「首页/最大化」点击无效（idle 时有效对照）、窗口 resize 跟随、快速开关不卡、offscreen selftest / tests 通过。
- 已知限制：HusWindow 原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口（QML Overlay 拦不到原生命中），按钮点击已被拦截。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.93.0。

### v1.94 关于页开源许可声明窗口（2026-11-27）

- 关于页版权卡文案「Apache-2.0」改为「项目许可证：Apache License 2.0」。
- 关于页按钮行新增「开源许可声明」按钮；点击打开独立 LModal（tone info，标题「开源许可声明」，约 940 宽，左侧 9 个第三方项目列表、右侧只读等宽许可证全文，可滚动，单按钮「关闭」），复用统一弹窗规范与亮/暗主题。
- 数据：backend 新增只读 Slot `licenseCatalog()`（无设备 IO），从仓库文件读取并返回 9 项：LibreLions 本项目（Apache-2.0）、PySide6/Qt for Python（LGPL-3.0，附 GPL-3.0 引用文本）、PyHuskarUI（Apache-2.0）、HuskarUI（MIT）、loguru（MIT）、colorama（BSD-3-Clause）、win32-setctime（MIT）、Python（PSF License）、LibreLions 文档（CC BY 4.0）；版本尽量用 importlib.metadata 检测，文件缺失时给提示不抛错。
- 新增 `licenses/colorama-BSD-3-Clause.txt`、`licenses/win32-setctime-MIT.txt`、`licenses/Python-PSF-LICENSE.txt`；THIRD_PARTY_NOTICES.md 增加 colorama 条目、补齐 win32/Python 文件引用，并注明应用内许可窗口展示这些文本。
- 取舍说明：调研过网上现成 Qt/QML 许可展示组件，未找到许可兼容（MIT/Apache/BSD）且可直接嵌入、无 KDE/Silica/WebEngine 依赖的项目（最接近的 Mozilla VPN 为 MPL-2.0 且需重写其自研组件），因此采用最小实现：Qt/HuskarUI 现有组件 + 仓库许可证文本。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.94.0。

### v1.95 LGPL 动态链接合规标注（2026-11-27）

- 关于页（SettingsPage aboutCard）新增醒目声明：「本软件使用 Qt / PySide6（© The Qt Company Ltd. 及贡献者，LGPL-3.0，动态链接）。随包分发的 Qt/PySide6 共享库保持为独立可替换文件，可用接口兼容版本替换；完整许可证全文与源码获取方式见「开源许可声明」。」（v1.96 起更新为 PySide6 三选一许可说明、v1.97 起版权措辞改为「版权归各自的著作权人所有」，见下方条目）
- 开源许可声明的 Qt/PySide6 条目正文前增加「合规提示（LGPL-3.0 动态链接）」块：库及其使用受 LGPL-3.0 约束、共享库独立可替换、The Qt Company Ltd. 及贡献者版权声明、LGPL-3.0+GPL-3.0 全文、Qt 许可与源码获取链接（qt.io/qt-licensing、code.qt.io）。
- THIRD_PARTY_NOTICES.md §1 合规要点扩充：分发包需带 LICENSE/licenses/THIRD_PARTY_NOTICES；onedir 不用 onefile；应用内需有醒目声明与版权/许可/源码指引；不得加限制修改/替换 Qt 库或反向调试的条款。
- 按 LGPLv3 §4 的 a/b/c/d1 要点补齐应用内与分发说明（非法律意见）；其它许可条目不变；59 项离线测试保持全通过（无设备 IO）。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.95.0。

### v1.96 PySide6 三选一许可说明（2026-11-27）

- 用户指出 PySide6 自身开放三种许可选项，本项目需明确说明。已核实本机 PySide6-Essentials 6.12.0 与 shiboken6 6.12.0 的 METADATA 许可字段均为「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」（另有 Qt 商业许可）。
- 关于页许可声明更新为：PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 LGPL-3.0 并按动态链接使用；Qt 库按 LGPL-3.0 使用；共享库独立可替换；完整全文与源码指引见许可窗口。
- 开源许可窗口 Qt/PySide6 条目正文前的合规提示块列出三种选项（LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only）与本项目选择（LGPL-3.0），并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文。
- 新增 `licenses/GPL-2.0.txt`（官方 SPDX GPL-2.0-only 文本，17,337 字符）；licenses/ 现有 9 份文本。
- THIRD_PARTY_NOTICES §1：许可证行改为三选一列表（说明本项目选 LGPL-3.0），随附文件补 GPL-2.0，合规要点第 1 条注明三选一选择；其余不变。
- 59 项离线测试保持全通过（无设备 IO）；版本入口 app/main.py 的 setApplicationVersion 设为 1.96.0。

### v1.97 许可窗口版权措辞与右键菜单（2026-11-27）

- 版权措辞：Qt/PySide6 版权结构复杂，不再写「归 The Qt Company Ltd. 及贡献者所有」；关于页声明、许可窗口 Qt 条目正文、THIRD_PARTY_NOTICES 均改为「PySide6 / Qt for Python 及所使用的 Qt 库的版权归各自的著作权人所有，详见其源码文件头部声明」。
- 许可列表 license 字段精简：Qt 条目由「LGPL-3.0 / GPL-2.0 / GPL-3.0（选 LGPL-3.0）」改为「LGPL-3.0 / GPL-2.0 / GPL-3.0」，选择说明只保留在右侧正文合规块（避免列表行显示不全）。
- 许可窗口右侧文本区新增右键上下文菜单：直接用 PyHuskarUI 自带 HusContextMenu（未自绘 UI，默认小号样式）；右键弹出「复制 / 全选」；无选中时复制置灰，已是全选状态时只显示「复制」；复制写入剪贴板、全选可用；菜单夹取在文本区内；左侧框选/滚动/Esc 关闭不受影响（persistentSelection 保持选区）。
- 59 项离线测试保持全通过（无设备 IO）；版本入口 app/main.py 的 setApplicationVersion 设为 1.97.0。

### v1.98 许可文本区选中文字与边框配色（2026-11-27）

- 许可窗口右侧文本选中文字：亮色模式反转为白色 #ffffff（叠在品牌主色 60% 选区上提高可读性）；暗色模式保持主题默认选中文字色（#f3f3f3，非纯白）。绑定：`colorSelectedText: HusTheme.isDark ? licenseTextArea.themeSource.colorTextSelected : "#ffffff"`。
- 文本区边框：始终为对应亮/暗主题的灰色（亮 #26000000、暗 #26f3f3f3，即 `HusTheme.Primary.colorBorder`），hover/focus/选中文本时不再变主题主色；覆盖 `borderBg` 为 `HusBorder { color: HusTheme.Primary.colorBorder }`。
- 选区底色、右键菜单（复制/全选/全选后仅复制）、左键框选、滚动、Esc 均不变；验证：亮色选中文字纯白像素 / 暗色 0 纯白、亮暗 border 前后一致且 ≠ colorPrimary、右键菜单回归正常。
- 59 项离线测试保持全通过（无设备 IO）；版本入口 app/main.py 的 setApplicationVersion 设为 1.98.0。

### v1.99 修复许可文本滚动后切换条目空白（2026-11-27）

- 问题：许可窗口右侧文本区向下滚动后，点击左侧另一许可证条目，右侧显示不全或空白。
- 根因：`HusTextArea.scrollToBeginning()` 只把内部 TextArea 的 cursorPosition 设为 0，不会重置其内部 T.ScrollView/Flickable 的 contentY；旧滚动偏移残留，换文本后视口停在旧位置/内容之外。另有 text === body 早退：两个条目文本完全相同时（本项目 Apache 与 PyHuskarUI Apache 文本相同）直接跳过，连光标都不复位。
- 修复（仅 SettingsPage licenseBody）：1) shownEntryIndex 守卫——同一条目重复调用跳过（不把用户手动滚动拉回），不同条目即使文本相同也照常切换；2) resetTextScroll() 从 licenseTextArea.textArea 沿 parent 链（最多 8 层）找到带 contentY 的 ScrollView/Flickable 并置 0；3) showEntry 顺序：先复位旧文本滚动 → 清空+赋新文本 → scrollToBeginning → Qt.callLater 布局完成后再复位一次兜底；4) applyCatalog 打开时 shownEntryIndex=-1，保证首项从顶部展示。
- 验证：长→短、短→长、同长度条目、连续切换、真实点击左侧行、重开弹窗后 contentY 均为 0 且首行渲染；切换后 1 秒内手动滚动不被拉回；右键菜单/复制/全选/左键框选/亮暗选中文字/灰边框回归正常；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 已知限制：offscreen 软件渲染偶见一帧不重绘（数据正确），真实 GPU 窗口预期正常。（v1.99 在真实 Windows 窗口仍复现白屏，v1.100 改为重建查看器彻底修复，见下）
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.99.0。

### v1.100 彻底修复许可文本滚动后切换条目白屏（2026-11-27）

- 问题：v1.99 在用户真机仍复现白屏（librelions 拉到底立刻切 PyHuskarUI 白屏；PyHuskarUI 滚一点切 HuskarUI 同样），本轮彻底修复。
- v1.99 根因修正：真实 Windows 窗口诊断发现 HusTextArea 内部结构是 T.ScrollView → contentItem 才是 QQuickFlickable；T.TextArea 的直接 parent 是 ScrollView，真正的 Flickable 不在 parent 链上，所以 resetTextScroll 沿 parent 链找 contentY 实际是空操作（offscreen 偶发 contentY=0 是内容高度变化自动 clamp 的假象）；且「滚动态换 text」在 Qt 渲染层不可靠，即使 contentY=0 旧实例仍可能保留白屏帧。
- 修复方案（仅 SettingsPage，最小可靠）：每次切换条目用 Loader 销毁并重建 HusTextArea（切换 active=false → Qt.callLater active=true，新实例 text 绑定 pendingText），新实例天然 contentY=0、无 flick/滚动/渲染残留；同一条目重复调用跳过（保留用户滚动），不同条目即使文本相同也重建；打开弹窗首项同样重建。右键菜单/复制/全选改从当前 Loader.item.textArea 取；亮色白字/暗色默认/灰边框/左键框选/滚动/Esc 全部保留。
- 真实 Windows 窗口验证（非 offscreen）：用户两个复现场景均从白屏变为正常显示（右侧文本像素 1058/1484，contentY=0、首行在顶部）；长→短、短→长、连续 0→8→2→5→1 切换均 PASS；右键菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 说明：重建瞬间可能有短暂空白/一帧过渡，实测很快恢复；如仍有明显闪烁可再优化。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.100.0。

### v1.101 许可查看器加载占位与淡入（2026-11-27）

- 问题：长许可证切换重建时加载稍慢，会看到白闪/空白。
- 加载占位：文本区中间无边框、无背景卡片的小号「加载中…」（HusIcon.LoadingOutlined 18px 主色旋转 + HusText 12px colorTextTertiary），占位在重建期间显示，至少 80ms（避免一闪而过）。
- 淡入：新 HusTextArea 查看器 opacity 0→1，160ms OutCubic（HusTheme.animationEnabled 时；关闭动画直接显示）；旧实例先销毁、新实例淡入，避免双影。
- 状态机：loading / viewerOpacity / fadeIn / loadGeneration；快速连续切换用代次校验丢弃旧 Timer；showText 立即隐藏旧文本、显示占位。
- 保留每次切换重建查看器、同条目跳过、不同条目即使同文本也重建、右键菜单/复制/全选、亮色白字/暗色默认/灰边框、左键框选/滚动/Esc。
- 真实 Windows 窗口验证：场景1 librelions 拉到底→PyHuskarUI：t0/t50ms 占位可见、viewerOpacity=0、非底色像素约 62；t300ms 占位隐藏、opacity=1、darkPx=2469、contentY=0；场景2 同理 PASS；长→短/短→长（qt 9.5 万字符重建约 0.1s）/连续切换均 PASS；菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。占位+淡入总过渡约 0.24–0.34s。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.101.0。

### v1.102 下拉框清除审计与设置分段选择器（2026-11-27）

- 下拉框清除审计：全项目 16 个 HusSelect（此前 grep 的 18 行含 README 两处描述），按「空状态是否合法」分类：
  - 保留 ×（8 个，空/未选是合法状态，业务有 -1/空处理）：AdvancedPage 的 MT 单击目标、MT 按住目标、DKS 动作 0-3（4 个，placeholder 空）、TGL 切换目标、MacroPage 的宏步骤按键；
  - `clearEnabled:false`（8 个，禁用后组件只显示向下箭头，不再出现 ×）：AdvancedPage 高级键类型、SOCD 模式、宏编号 M1-M10；KeysPage 轴体型号；MacroPage 步骤方向；PerformancePage 轮询率、防抖等级；SettingsPage 语言（仅简体中文）。
- 额外修复：HusSelect 用户点选/清除后 currentIndex 绑定会断开，切换按键时下拉框不再跟随页面状态；AdvancedPage 新增 id 与 `syncFormSelects()`，在 refreshSelected 末尾命令式回写（配合原有守卫，不反触发保存/死循环）。
- SettingsPage 界面设置：删除原 5 个 HusButton（主题：浅色/深色/跟随系统；配色：跟随系统/自定义），改为两个 HusSegmented：主题 3 段（宽 330，value 0/1/2）、配色 2 段（宽 240，system/custom），均 `block:true` 让每段等宽铺满控件；currentIndex 与 HusTheme.darkMode / themeBridge.accentMode 双向同步（外部标题栏/系统主题变化回写选中态且不重复保存；用户点击才调用 saveThemeMode/setAccentMode 一次）；LColorPicker 保留在配色段右侧，仅自定义模式可用；语言下拉保留并 clearEnabled:false。
- 验证：16 个控件 8/8 分类；组件级真窗验证禁用后 indicator 一直是 DownOutlined、启用时出现 × 且清除后状态同步；Settings 分段选择器用 offscreen harness 实测点击主题中段→currentIndex=1、saveThemeMode(1)，点击配色右段→currentIndex=1、setAccentMode('custom')，外部状态变化能回写选中态；qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；未写设备。ui-settings.json 已确认恢复为 themeMode=0/custom/#722ed1。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.102.0。

### v1.103 清除命中区、区间外框、宏页 M1 与分段配色（2026-11-27）

- 清除 × 命中区加大（LSelect）：新增 `components/LSelect.qml`（继承 HusSelect），在控件右侧加透明命中层（整行高度、宽约 30px/按控件宽度自适应），仅在有值且悬停时生效，点击行为与原清除一致（currentIndex=-1 + clickClear）；已替换 8 个可清除下拉（AdvancedPage MT 单击/按住、DKS 动作 0-3、TGL 目标；MacroPage 步骤按键）。8 个不可清除下拉保持 `clearEnabled:false` 只显示箭头。
- AdvancedPage DKS 区间 1-4 格删除常驻外框：未选中透明（无 border/无灰底），选中或拖选时显示主色块 + 白色数字；拖选逻辑不变。
- MacroPage 每次进入页面时先把选中槽位重置为 M1，再做进入时的静默重读/重置步骤；返回宏页不再停留在上次选中的 M2-M10。
- 分段选择器配色（LSegmented）：新增 `components/LSegmented.qml`（继承 HusSegmented）：轨道背景用 `colorFillSecondary`（亮色比卡片深一点的灰，暗色为淡灰），选中胶囊用主题强调色 `colorPrimary`、文字白色；SettingsPage 的主题/配色两个分段选择器改用 LSegmented，交互/双向同步不变。
- 验证：qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；真实 Windows 窗口 harness 验证 LSelect：hover 后右侧 30px 命中层出现，点击控件右侧 12px 处 currentIndex 变 -1 且 clickClear 触发 1 次；LSegmented 亮/暗截图显示灰色轨道 + 紫色选中胶囊，点击/外部同步正常；无设备 IO。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.103.0。

### v1.104 配色默认紫、取色器延迟提交与主题应用中遮罩（2026-11-27）

- DKS 区间 1-4 格恢复浅灰底（`colorFillQuaternary`），只去掉常驻边框（`border.width=0`）；选中/拖选仍是主色块 + 白字。
- 配色分段选择器从 2 段改为 3 段：默认紫 / 跟随系统 / 自定义。选「默认紫」把主色设为 `#722ED1`（ThemeBridge 新增 default 模式并持久化到 ui-settings.json 的 `accentMode="default"`；ui_settings 校验允许 default）；选「跟随系统」= system；选「自定义」= custom 且颜色选择器可用。
- 自定义取色器改为「关闭后提交」：LColorPicker 新增 `committed(color)` 信号（仅 popup 关闭时发出）；拖动只改面板不重算主题，关闭取色器后才调用 `themeBridge.setCustomAccent`，避免拖动一下界面就卡。
- 主题/配色切换加「应用中…」遮罩：Main 新增 `applyAppearance(action)`——先显示 BusyOverlay（`showSpinner=false`、`textOverride="应用中…"`、全窗遮罩），30ms 让遮罩绘制后执行 HusTheme.darkMode / setAccentMode / setCustomAccent 等重算，40ms 后关闭；SettingsPage 主题/配色及标题栏主题按钮都改走该路径，避免应用主题时界面像卡死；初始加载仍保留转圈。
- 验证：qmllint 0 syntax（Main/BusyOverlay/LColorPicker/Settings/AdvancedPage）；tests 59 PASS；offscreen selftest 通过；ThemeBridge default 模式单测（临时 LOCALAPPDATA）：default→#722ed1 且持久化 accentMode=default，system/custom 切换正常；真实 ui-settings.json 未被测试修改（仍 themeMode=0、custom/#722ed1）；无设备 IO。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.104.0。

### v1.105 仅应用中遮罩无转圈（2026-11-27）

- 回归原因：v1.104 的 BusyOverlay `showSpinner` 绑定为 `window.initialLoading`，导致除初始加载外的所有忙碌遮罩（设备读取/写入等）都丢失转圈。
- 修复：Main.qml 中 BusyOverlay 改为 `showSpinner: !window.applyingAppearance || window.initialLoading`，即：
  - 主题/配色「应用中…」→ 无转圈（applyingAppearance 且非 initialLoading）；
  - 设备读写等常规忙碌 → 有转圈（applyingAppearance=false）；
  - 初始加载「正在读取设备配置…」→ 有转圈（initialLoading=true）。
- 其余遮罩样式/文案/全窗覆盖/点击拦截不变。
- 验证：qmllint Main 0 syntax、tests 59 PASS、offscreen selftest 通过；无设备 IO。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.105.0。

### v1.106 宏页拖拽稳定性、插入定位与清空列表（2026-11-27）

- 最小窗口拖拽修复：原实现把拖拽 MouseArea 放在每行 delegate 的拖动列里，小窗口自动滚动时该行 delegate 会被 ListView 回收/裁剪，MouseArea 随之 canceled。改为 ListView 外包 Item，在列表视口左侧拖动列加固定透明命中层（不随 delegate 回收），按下时按 `contentY + mouse.y`（行高 44）计算行号，移动/释放都由该层处理；自动滚动/拖拽 ghost 逻辑不变。
- 拖拽后定位：finishStepDrag 记录插入下标，model 更新/forceLayout 后 `Qt.callLater` 调 `stepList.positionViewAtIndex(insertedIndex, ListView.Center)`，定位到插入位置附近而不是回到顶部。
- 「清空该宏」改为「清空列表」：只清空当前编辑列表（steps=[]、refreshDirty），不调用 backend.clearMacro；toast 提示「列表已清空，要保存再点一下」；保存宏时才真正写设备。
- 验证：qmllint MacroPage 0 syntax；tests 59 PASS；offscreen selftest 通过；临时 harness（MacroPage + fake backend，30 步，1120×720）验证 finishStepDrag 后 contentY=782（列表高 538，定位到插入点而非 0）、clearMacro 后 steps=0 且 dirty=true；无设备 IO。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.106.0。

### v1.107 清空列表 toast 文案优化（2026-11-27）

- 旧文案：`列表已清空，要保存再点一下`
- 新文案：`已清空编辑列表（未写入设备），点「保存宏」后生效`
- 语义不变：仍只清空本地编辑列表、不写设备；点「保存宏」后才写入设备。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.107.0。

### v1.108 恢复出厂设置功能与真机验证（2026-11-27）

- 协议来源：官方 webdriver bundle 中 `FactoryDataReset` 命令 = **0xEE，空 payload**；已用 n68 帧格式验证 `55 EE 00 00 ...`（checksum 正确），无需 USB 抓包（本机无 USBPcap/Wireshark，官方 bundle 已足够）。
- 实现：CLI `python n68.py factory-reset` 默认 dry-run，`--apply` 会先读取完整配置并保存 pre-restore 备份、再发送 0xEE；backend 新增 `factoryReset` slot（先备份、再发送、等待设备恢复、刷新状态，返回 saved 路径）；GUI 配置页底部新增「危险操作」卡片（红色标题），「恢复出厂设置」按钮只在设备连接时可用，点击弹 danger LModal 二次确认（说明会清空全部配置、可能清除校准数据、不可撤销、执行前自动备份）。（v1.108.1 起卡片改为普通底色、固定红色强调与两步确认，见下）
- 真机验证（用户明确授权发送一次）：设备回复 `aa ee ...`；复位后 func（灯效等）与 travel 块、macro 块被重置，info 仍正常；复位前 `cal status` 显示 19 个键 calibrated；复位后 `cal_get` 无回复（固件 0xAA 本就不支持读取），而 `cal status` 的 debug reports 只在按键时产生，本次采样未按键，**不能据此判断校准是否被清除**；校准状态仍未验证。配置可备份还原，但校准数据不可读不可备份。
- 复位前完整备份：`backups/FACTORY-TEST-before-20261127-202317.json`，以及设备端 pre-restore 备份 `%LOCALAPPDATA%/LibreLions/pre-restore/pre-restore-*.json`；当前设备处于出厂默认状态，待用户决定是否恢复配置/重新校准。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.108.0。

### v1.108.1 恢复出厂 UI 调整（2026-11-27）

- 卡片：背景从灰底 colorFillQuaternary 改为普通卡片色（亮色 #ffffff、暗色 colorBgContainer），保留细边框；主标题从「危险操作」/主题红改为「恢复出厂」、正常标题色 colorTextPrimary；说明文案改为「恢复出厂会清空键盘全部配置…并清除校准数据；操作不可撤销。执行前会自动保存一份完整配置备份到本机。」（v1.108.2 起卡片改透明背景、按钮改小号全称「恢复出厂设置」，见下）
- 强调色固定红：恢复出厂按钮、两个确认弹窗的图标和确认按钮都用固定 #E5484D（hover #F06A6A / active #C93C42，白字），不跟随主题强调色。
- 两步确认：点卡片按钮先弹「恢复出厂设置」说明弹窗（红色「继续」/「取消」）；点继续再弹第二个弹窗，标题「二次确认」，说明「清空之后，校准数据不可从备份中应用，是否真的要恢复出厂？」，按钮为红色「确认恢复」/「取消」；只有第二步确认才调用 backend.factoryReset。
- 验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过；临时 QML harness 实际打开页面并点按钮验证：卡片白色、按钮/图标/确认按钮均为 #E5484D、第一弹窗出现、继续后第二弹窗标题/文案正确；无设备 IO。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.108.1。

### v1.108.2 恢复出厂卡片背景/按钮微调（2026-11-27）

- 卡片背景由普通卡片色改成 transparent（保留 colorBorder 细边框）。
- 卡片按钮改 sizeHint: "small"，按钮文案改为全称「恢复出厂设置」（原来短文案「恢复出厂」）；红色固定强调不变。
- 其余两步确认/弹窗/红色强调逻辑不变；验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过。
- 59 项离线测试保持全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.108.2。

### v1.109.0 P1 工程化（2026-11-27）

- HID 长操作后台线程化（P1-4）：backend 新增单 QThread + worker（_HidOpWorker），把 applyPerf / factoryReset 的阻塞 HID 体放到后台线程；新增 applyPerfAsync / factoryResetAsync（立即返回 pending）与 operationStarted/operationFinished 信号；PerformancePage 改调 applyPerfAsync，ConfigPage.doFactoryReset 改调 factoryResetAsync 并用 operationFinished 收尾；主线程 busy 遮罩/阶段文案持续更新，n68 observer 跨线程用 ioActivityChanged 队列信号转主线程；同步 applyPerf/factoryReset 保留兼容；backup/restore 仍同步（GUI 未调用）。fake 慢操作 1.86s/2.66s 期间主线程 40/57 次心跳、最大间隔 <60ms，失败/重复触发/关闭线程均通过，无跨线程 Qt 警告。评审后加固：worker 结果 dict/emit 异常也会回传失败结果不卡死；shutdown 清理在途 async/busy 状态；移除未使用的 asyncStageChanged 死信号。
- 跨进程设备锁（原 P2 提前做）：n68.py 新增 Windows 命名 mutex（`Global\\LibreLions-NANO68-DeviceLock-v1`，环境变量可覆盖；Hid 与 Nano68 会话获取/释放，默认 4s 超时抛 DeviceBusyError，崩溃自动 abandoned 释放，同线程可重入）；CLI/GUI 同时操作时后者等待/超时并给明确提示（官方网页驱动不经过本锁，无法自动检测）。跨进程超时 0.7/8.6s、崩溃 0.08s 释放、同进程重入、CLI info 失败信息清晰；GUI 进程设置 `N68_DEVICE_LOCK_TIMEOUT=1.0`（避免主线程无遮罩冻结 4s，CLI 默认仍 4s）；未写设备。
- P1-C 回归：tests/run_tests.py 新增 40 项（parse_reply/parse_debug_frame fuzz、build_frame 边界、load_dump 12 项、orphan_slots 5 项、collect_all 5 项）与 3 项设备锁自动回归（同线程重入、跨进程争用超时、子进程退出后可获取），总 59→102 PASS；app/main.py 新增 --shots-dark，--shots 增加设置页/关于/许可（现浅色 14 页 + 暗色 14 页）；新增 tests/visual_check.py（37 图/14 对，检查尺寸/非空白/亮暗差异，PASS）；docs/ui-*.png 已更新（含 settings/about/license 与 dark 版本），ui-main.png 已用最新 UI 重新生成；shots 不写用户 ui-settings.json（当前仍 custom/#722ed1/themeMode0）。
- 规模实测：n68.py 2800 行；backend 3390 行/79 @Slot/22 Signal；app/main.py 243 行；QML 9904 行（Main 862 + pages 6885 + components 2138 + qmldir 19）；tests/run_tests.py 923 行/102 项，tests/visual_check.py 186 行；docs/ui-*.png 37 张。
- 已知剩余：P1-5 打包/CI 暂缓；普通 HID 读写（非长操作）仍在主线程；backup/restore 仍同步；官方网页驱动不参与锁；视觉检查非像素级 golden；异步/锁未做真实设备端到端；设备仍为手动恢复后状态，BASELINE-FACTORY 与校准未验证结论不变。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.109.0。

### v1.109.1 键盘底部无空位与空状态提示上移（2026-11-27）

- layout.json 底部行真实排列不留空：SPACE 宽度 6u→7u，RAlt x9→10、@FN x10→11、RCtrl x11→12，方向键保持 13/14/15；底行 16 列全部覆盖、无空洞。所有键盘形象（KeysPage/RemapPage/TestPage/DeviceLanding）均由该 layout 驱动，统一生效。
- 设备页空状态（未找到兼容键盘）内容整体上移：DeviceLanding 空状态 ColumnLayout 增加 `anchors.verticalCenterOffset: -24`，使连接提示视觉居中（键盘图形偏重）。已知：设备在线时无法进入空状态，空状态具体像素未截图验证；布局数据已校验 16 列无洞。
- 截图已按新布局重新生成：--shots 浅色 14 页（含设置/关于/许可）、--shots-dark 暗色 14 页，ui-main.png 也已用 --selftest 重生成；visual_check 37 图/14 对仍 PASS。
- 用户 ui-settings.json 保持 custom/#722ed1/themeMode=0（截图/自检不写盘；期间观察到一次 themeMode 异常后已恢复 0，以当前文件为准）。
- 102 项离线测试全通过；版本入口 app/main.py 的 setApplicationVersion 设为 1.109.1。

### v1.110.0 English i18n（2026-11-27）

- 语言设置：设置页「语言」下拉由 i18n 桥驱动（简体中文默认 / English）；选择后保存到 ui-settings.json 的 `uiLanguage`（保留 accentMode/customAccent/themeMode），需重启应用生效（设置页提示）；app/main.py 启动时按语言安装 QTranslator（zh_CN 用中文源字符串，en_US 加载 app/translations/librelions_en_US.qm）。（v1.110.1 起改为立即自动重启，见下）
- 实现：Qt 标准 qsTr/QTranslator/lupdate/lrelease；QML 493 处中文字面量包 qsTr；backend.py 426 处用户可见字符串包 T()（app/i18n.py helper，Qt 上下文 Backend）+ 23 个 n68.py 动态标签 seed；QML 共 9950 行。
- 翻译：app/translations/librelions_en_US.ts 762 条 message（4266 行，0 unfinished），librelions_en_US.qm 约 91.6 KB；tools/build_i18n.py 支持 --extract/--compile/默认 extract+compile，自动从 QML lupdate + Python T() 提取并保留已有翻译。
- 测试：tests/run_tests.py 102 PASS 不变；新增 tests/i18n_check.py 15 项全 PASS（语言隔离加载、T 翻译、backend 动态标签/keyOptions 全英文、TS 762 条无未完成/无中文残留、跨上下文分组一致、QML CJK 全部 qsTr）；全量 qmllint 0 syntax；visual_check 37 图/14 对 PASS；中文 docs 截图按默认中文重新生成（English 模式人工看过 keys/settings/advanced/config/test/remap/macro/lighting/perkey/calibration/about）。
- 规模实测：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）；app/main.py 253 行；app/i18n.py 366 行；tools/build_i18n.py 326 行；QML 9950 行；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4266 行/762 条；docs/ui-*.png 37 张（中文默认）。
- 已知限制：只做 zh_CN/en_US；语言切换需重启；n68 CLI 仍中文；backend 日志与缺失许可证兜底文案仍中文（非主 UI）；动态数量文案暂用 `key(s)`/`slot(s)` 简化；英文截图未入 docs（docs 截图保持中文默认）。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.110.0。

### v1.110.1 英文布局修复与语言切换自动重启（2026-11-27）

- 英文 Travel/KeysPage 右栏截断修复：轴体行改为「轴体下拉一行 + 应用轴体按钮另起一行占满宽度」；断触优化说明加 wrapMode；三个批量按钮改成 Flow 自动换行。QML 几何检查右栏 width=380、无可见子项溢出；英文选中 3 键正常。
- 改键页英文模式切分类列表消失修复：根因是运行时切换语言后 backend.keyOptions 仍缓存中文 group，而 QML 标签已英文，过滤匹配不上。现在语言切换后自动重启应用（新进程重新导入 backend/QML，语言一致）；实测全新 English 启动下 Remap 切 System 分类有 25 个选项，group 翻译与 backend 完全一致。
- 设置页语言切换改为立即自动重启：保存 uiLanguage → 释放 QLockFile 单实例锁 → QProcess.startDetached 拉起新的 python -m app（打包版为 exe，工作目录项目根）→ 当前进程退出；新进程读取保存语言并正常启动到主页。设置页原「需重启/手动重启」提示行已删除；若拉起失败则 toast「自动重启失败，请手动重新启动 LibreLions。」（已翻译）。重启会回到主页。
- 翻译：762 条 message / 0 unfinished（qm 91618 字节）；替换了旧的手动重启提示条目。tests/run_tests.py 102 PASS；tests/i18n_check.py 15 项 PASS；visual_check 37 图/14 对 PASS；全量 qmllint 0 syntax；中文 docs 截图按新设置页重新生成。
- 规模实测：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）；app/main.py 295 行；app/i18n.py 383 行；tools/build_i18n.py 326 行；KeysPage.qml 868 行；SettingsPage.qml 830 行；QML 9944 行（Main 862 + 11 页面 6923 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4264 行/762 条；docs/ui-*.png 37 张。
- 已知限制：语言切换立即重启回主页（不保留当前页）；自动拉起失败时保留手动重启提示；仅 zh_CN/en_US；n68 CLI / backend 日志 / 缺失许可证兜底仍中文；英文截图未入 docs。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.110.1。

### v1.110.2 退出日志清理（2026-11-27）

- 根因：应用退出/重启时 Python 先销毁了 QML context 对象（backend/themeBridge/i18n），QML 引擎还活着，所有绑定各求值一次 null，于是产生 SettingsPage.accentMode/customAccent、TestPage.testLayout、SettingsPage.appVersion、ConfigPage/Main/DeviceLanding.deviceName、DeviceLanding.officialImageUrl、Main.deviceId、BusyOverlay.busy 等一次性警告；只发生在退出/重启，不影响运行。
- 修复：app/main.py 新增 aboutToQuit 的 teardown_qml()，先 close 根窗口、deleteLater/DeferredDelete 销毁 QML 引擎，此时 backend/themeBridge/i18n 仍存活；然后再执行 backend.shutdown。关闭期若仍有 QML 警告降级为 DEBUG（日志文件不再出现 WARNING）。
- 验证：`--selftest` 与 `--shots` 全流程日志中 `QML:` 警告数均为 0（修复前 selftest 可稳定复现 12 条）；语言切换自动重启正常；tests 102 PASS；i18n_check 15 PASS；visual 37 图/14 对 PASS；QML 全量 qmllint 0 syntax。中文 docs 截图已重新生成；用户当前 uiLanguage=en_US 设置未被截图流程改动。
- 无 UI 变化，仅日志/退出顺序；app/main.py 323 行（原 295 行）。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.110.2。

### v1.110.3 同语言忽略与切换语言保留配色（2026-11-28）

- Bug 1：选择当前已生效语言时出现加载/无谓动作。修复：SettingsPage.applyLanguage 先比较 `code === i18n.language` 直接忽略；I18n.setLanguage 也在 `canonical == 当前语言` 时提前返回 `{changed:false}`，不保存文件、不安装 translator、不重启。
- Bug 2：切换语言后「默认紫」变成「自定义」。根因是 setLanguage 会立即 install_translator + engine.retranslate()，重译 SettingsPage 的 LSegmented 模型时触发 accentSegmented.onCurrentIndexChanged，误把 accentMode 保存成 custom（UI 显示自定义 #722ED1）。修复：语言切换不再现场 retranslate；只保存 uiLanguage → SettingsPage 调 restartApplication 自动重启，新进程按持久化设置加载，配色字段保持不变。临时 settings harness 验证切换语言前后 accentMode 保持 default；用户当前已恢复 default（customAccent 仍 #722ed1、themeMode 0、uiLanguage zh_CN）。
- 回归：tests/i18n_check.py 增加 2 项（同语言选择是真正 no-op（文件字节不变）、切换语言保留 accentMode），总数 15→17 全 PASS；tests/run_tests.py 102 PASS；visual 37 图/14 对 PASS；全量 qmllint 0；中文 docs 截图重新生成（默认紫选中）。
- 规模：app/i18n.py 400 行（setLanguage 精简语义）、app/main.py 323 行、tests/i18n_check.py 157 行/17 项；QML 9950 行（Main 862 + 11 页面 6929（SettingsPage 836）+ 11 组件 2140 + qmldir 19）；backend 3420、n68 2800、TS 4264/762、QM 91618 字节、docs/ui 37 张不变。
- 行为：切换语言一定重启到主页；旧 UI 不再先局部变英文再退出；同一语言不重启。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.110.3。

### v1.110.4 灯效页重进滚回顶部（2026-11-28）

- 问题：窗口最小、灯效页内容可滚动时，若上一次滚到下面，重新进入页面仍停在旧滚动位置。
- 修复：LightingPage.qml 的 onVisibleChanged（visible=true）在 syncFromDev/清 dirty 之后增加 `if (pageFlick) pageFlick.contentY = 0`。
- 无 UI/截图变化；验证：qmllint LightingPage 0 syntax、tests/run_tests 102 PASS、tests/i18n_check 17 PASS、全量 qmllint 0、无设备写入。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.110.4。

### v1.111.0 实验性多设备与 HAL（2026-11-28）

- 多设备首页：backend.devices/activeDeviceId/deviceCount/selectDevice/refreshDevices；DeviceLanding 由 devices 驱动（0 空状态/1 台 480×410 居中大卡/多台响应式 Flow 2 列→1 列+滚动）；新增 DeviceCard.qml；点击非 active 卡 selectDevice 成功才进入配置；active 高亮/「当前设备」角标；断连卡变暗不可点；header 按真实 connectedCount 显示连接数（全断「未连接设备」）。
- 每设备独立配置/profile：切换 active 时 backend 重新读取该设备状态，profile 目录仍按真实 _device_uid，device names 按 uid；QML 现有页面/面包屑仍使用 active backend，不需要额外设备参数。
- HAL/适配器：新增 app/devices/（descriptor/base/nano68_adapter/registry/fake_adapter）；KeyboardAdapter 统一 discovery/identity/session（matches/enumerate/probe/open/capabilities）；backend `_device_session` 走 `registry.adapter_for(path).open(path)`，n68 仅 session 内部协议；fake adapter 可离线构造多设备。**诚实边界**：feature 层（remap/lighting/travel/advanced/macro/calibration）仍是 NANO68-specific，capabilities 只上报未消费；新增型号目前 discovery/identity/session 可插拔，全功能仍需 adapter feature facade/backend 路由。
- 多设备可靠性（评审后已修）：selectDevice 读失败回滚旧 active；active 拔掉 2 次 poll 后自动 failover 到其它 present 设备，无其它则清空；USB path 重枚举用 serial（其次 uid）重新绑定，applyPerf 回读/restore 等待跟随新 path；同路径换机 absent→present 清 identity 重 probe；非 active 长期不在卡按扫描 TTL 清理；全局产品级设备锁仍串行。（v1.111.1 起改为按设备 per-device 锁；v1.111.3 起移除自动 failover/自动选择，见下）
- 验证/规模：tests/run_tests.py **168 PASS**（原 102 + 多设备/HAL 66 项，含 fake 多设备/热插拔/failover/失败切换回滚/path 重枚举/同路径换机/cache TTL/profile 独立）；tests/i18n_check 17 PASS；visual 39 图/14 对 PASS；全量 qmllint 0 syntax；单真机 selftest 0 QML warning/0 ERROR；无设备写入。n68.py 2878 行；backend 4247 行（82 @Slot / 24 Signal / 10 Property）；app/devices/ 6 文件共 728 行（base 114/descriptor 118/nano68 97/registry 194/fake 173/__init__ 32）；Main.qml 872 行；DeviceLanding 542 行；DeviceCard 272 行；QML 10276 行（Main 872 + 11 页面 6932 + 12 组件 2452 + qmldir 20）；tests/run_tests.py 1645 行/168 项、tests/i18n_check.py 157 行/17 项；TS 4293 行/767 条（0 unfinished）、QM 91904 字节；docs/ui 39 张（含 2 张 fake 多设备证据）。
- 已知限制：无第二把真机（fake/patched 验证，真机双设备时序未验证）；uid=serial:sha1(path)（换 USB 口可能改设备名/profile 目录，failover 按 serial 兜底，profile 迁移未做）；feature 层/校准 0xA0 仍 NANO68-only；capabilities 未驱动 UI；失败转移约 2 次 poll ≤5s；同 serial 多把设备无法区分；断连卡 TTL 按扫描次数。（v1.111.1 起锁改为 per-device；v1.111.2 起 uid serial 优先并自动迁移旧数据；v1.111.3 起移除自动 failover/自动选择并处理重复 serial，见下）
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.111.0。

### v1.111.1 按设备 per-device 锁（2026-11-28）

- n68.py 新增 `_device_lock_key(path, serial)`：有 serial 用 `serial:<serial>`（USB 重枚举/path 变化仍同一把锁）；无 serial 用 `path:<sha1(lower(path))[:16]>`；`_device_lock_name_for_key` 生成 `Global\LibreLions-NANO68-DeviceLock-v2-<hash>`（原始 path/serial 不进内核名）。
- 多 named mutex 账本：按锁名独立 handle/depth/owner；不同 key 可并行（跨线程/跨进程），同 key 串行；WAIT_ABANDONED/崩溃释放保留；`DeviceBusyError` 含等待秒数和设备提示。
- Hid：先打开 handle → HidD 读 serial（零协议、无需锁）→ 算 per-device key → acquire 对应锁；close 释放本次锁。Nano68.__enter__ 重入同一 per-device 锁（不再回退全局），close 释放两层；同线程递归保留。
- `N68_DEVICE_LOCK_NAME` 设置时强制所有设备 key 映射到同一锁（测试/兼容）；公共 `device_lock(timeout,name)` 默认产品级锁仍保留（历史/test helper），设备会话用 per-device。
- 新增 18 项纯离线测试（serial 优先/path fallback、name 不泄露 path、override 单锁、不同 key 双线程并发、同 key 超时/释放/递归、fake Hid/Nano68 生命周期、跨进程不同 key 并行/同 key 阻塞/进程退出释放）；总计 **186 PASS**（原 168 全保留）。i18n 17、visual 39 未变；单真机 selftest + CLI info 正常，无写设备。
- 规模：n68.py **3035 行**（原 2878）；tests/run_tests.py **1934 行/186 项**；backend 4250 行（仅注释更新）；docs/MULTIDEVICE.md 113 行；其它规模不变（QML 10276、Main 872、pages 6932、components 2452、TS 4293/767、QM 91904、docs/ui 39）。（v1.111.2 规模见下）
- 行为/限制：锁已按 serial/path 分设备——不同键盘可并行、同键盘串行；GUI 仍是单 active 门面；无第二真机、真机双设备时序未验证；无 serial 设备重枚举会换锁；`N68_DEVICE_LOCK_NAME` 可强制单锁；`device_lock()` 默认产品锁仅 legacy/test helper；校准 0xA0 仍是 NANO68-only。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.111.1。

### v1.111.2 稳定 serial 身份与旧数据迁移（2026-11-28）

- UID 稳定化：serial 非空 → `serial:<serial>`（换 USB 口/重枚举不变）；serial 为空 → `no-serial:<sha1(lower(path))[:12]>`（预期 path 依赖）；保留 `legacy_device_uid(path, serial)` 旧格式仅供迁移；Nano68Adapter.probe 自动使用新 UID。
- 首次识别 active 设备（`_apply_device_identity`）执行旧身份迁移：profiles 旧目录在新目录不存在时 `os.replace` 原子移动；新旧都存在时保留新、log warning、旧目录不删（安全优先）；devices.json 中旧 uid 名称在新 uid 无名称时改名，冲突保留新；迁移后更新 `_device_name`、按需 emit profilesChanged/devicesChanged；每个 (legacy,new) 每进程一次，重启后旧目录不在即 no-op；失败捕获 log，连接继续，旧数据不丢。
- 测试：serial 跨 path 相同、无 serial fallback、legacy 格式、adapter probe；迁移目录/内容/_active.json、名称改名、信号、profileList 新 uid、幂等/重启 no-op、新旧冲突、rename 失败不崩溃、无 serial 不迁移；总计 **207 PASS**（原 186 全保留）。i18n 17、visual 39 不变。
- 真机单设备验证（临时 LOCALAPPDATA 副本，真实用户数据未动）：selftest exit0/0 QML warning；旧 uid `2024-04-25:f03e929a57fe` → `serial:2024-04-25`，profile 目录 a798…→a692…，二次启动不重复迁移；用户下次启动应用时会自动迁移。
- 规模：n68.py **3051 行**（原 3035）；backend **4334 行**（UID/迁移逻辑）；tests/run_tests.py **2227 行/207 项**；docs/MULTIDEVICE.md 113 行；其它不变（main 323、QML 10276、i18n 17、TS 4293/767、QM 91904、docs/ui 39）。
- 限制：serial 设备 UID 已稳定并自动迁移；无 serial 仍按 path（换口会变）；同 serial 多把设备共享身份（v1.111.3 起重复 serial 改用路径限定 identity，见下）；升级前已换过口可能反推不到旧 uid；旧/新目录冲突时旧不删不合并；`device_lock()` legacy 产品锁、GUI 单 active、无第二真机、feature 层 NANO68-specific、capabilities 未驱动 UI 保持不变。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.111.2。

### v1.111.3 移除自动选择/自动 failover 与重复 serial 身份（2026-11-28）

- 不再自动 failover/自动选设备：active 被拔掉（2 次 poll，同 serial 重枚举可 rebind 除外）→ 清空 active path/uid/name/info，emit devicesChanged/activeDeviceChanged/updated/profilesChanged，若 was_connected 再 emit deviceLost；不自动选另一把（QML 已回主页，用户自己点卡片）。
- `_check_home_arrival` / `refresh` / `refreshDevices` 在无 active 时不自动选、不读任意键盘；active stale 先按同 serial rebind，失败清空。因此启动/回首页后只有卡片，不会自动高亮/进入某把键盘，用户点击才 active。
- selectDevice 失败：previous 仍在→恢复 previous；previous 也不在→清空 active，不切到别的；返回 ok=false，QML 留在主页并 toast。删除 `_auto_select_active` / `_select_failover_path` / `_failover_active_path`。
- serial 不保证唯一：HID serial 从 USB 描述符读（当前真机 `2024-04-25`，像批次/日期，不能当全局唯一）。多设备 present 检测到同 serial 时使用 path-qualified effective uid `serial:<serial>#p:<sha1(path)[:8]>`；卡片 uid/名称/profile 目录隔离，卡片加 `identity_ambiguous`/`identityWarning`；重复 serial 只 warning 一次。冲突出现/消失时 active 的 serial-only profile/名称往返迁移；历史共用目录无法拆分时保留 + warning。无 serial 仍 path hash。
- 测试：不自动选择/不 failover、select 失败回滚/清空、同 serial 重枚举 rebind、duplicate serial effective uid/卡片/profile 隔离/往返迁移/无法归属安全保留、唯一 serial 稳定/无 serial path；总计 **237 PASS**（原 207 + 30）。i18n 17、visual 39 不变；截图按新行为重新生成（启动无 active 高亮，用户点击选择）。
- 规模：backend **4571 行**（原 4334）、tests/run_tests.py **2601 行/237 项**；其它不变（n68 3051、main 323、i18n 400、QML 10276、TS 4293/767、QM 91904、docs/ui 39）。
- 已知限制/待做：仍无第二真机；重复 serial 无法完美区分（冲突出现/消失身份会变化，历史共用数据无法拆分时保留）；静态 capabilities 尚未驱动 UI；feature 层仍 NANO68-specific（下一步抽象）。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.111.3。

### v1.112.0 功能抽象 Phase 0：契约 / capabilities / QML 门控（2026-11-28）

- 新增 `app/devices/features/`：api.py 581 行 + `__init__.py` 53 行（FeatureUnavailable/FeatureResult、FeatureProvider ABC、9 个领域 ABC 骨架全部 NotImplemented、DeviceFeatures、CanonicalState 骨架、KeyboardSession Protocol）。
- DeviceCapabilities：新增 detail/点号 supports/to_qml_dict；to_dict 仍返回 8 个粗键（稳定契约）；NANO68 detail 全支持。backend 新增 capabilities Property、dev.capabilities/limits/schema/identity 附加字段；47 个公开功能槽接 `_feature_guard`，NANO68 行为不变、fake 子集能力返回 ok=false/unsupported。
- QML 门控：Main 导航按 cap 过滤；Lighting perkey、Keys performance、Config profiles/factory 区域显隐；无 capabilities/旧后端全显示；缺失细分键回退粗根；NANO68 全 true 视觉不变。
- 测试 283（237 + 46：契约 16/backend 门控 13/QML harness 16+1 汇总）；i18n 17；visual 39；单真机 selftest 0 QML warning；qmllint 0。
- 未完成（明确）：NANO68 真实 feature 仍在 backend 直连 n68、Nano68Adapter.features(path) 仍返回 None、CanonicalState 只是骨架、第二型号全功能未完成、Phase 1+ 才迁移 45 功能槽/2400 行；capabilities 是代码/适配器静态声明而非设备上报；缺 map 全显示/缺细分回退粗根；守卫消息暂英文常量未 i18n。
- 规模：backend 4837 行、tests/run_tests.py 3299 行/283 项、features 581+53、app/devices 1520 行、QML 10418（Main 954 + 页面 6992 + 组件 2452 + qmldir 20）；其它不变（n68 3051、main 323、TS 4293/767、QM 91904、docs/ui 39）。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.112.0。

### v1.113.0 NANO68 功能 provider 完整迁移（2026-11-28）

- providers：新增 app/devices/features/nano68/（约 2476 行）——Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless、session 由 backend 传入）；catalogs 从 backend 迁出；Nano68Adapter.features(path) 返回真实 facade，FakeAdapter 支持 features/raw_hid。
- backend 4837→4270 行：协议/字节实现迁入 providers；保留 busy/异步/path 重绑/回读校验/事务回滚重试/本地 profile/阈值/消息编排；旧私有 helper 保留同名 shim。仍保留 n68 接触点：无 adapter 时 Nano68/Hid legacy fallback、_device_hid legacy、n68.decode_action/RATE_NAMES、load_dump/save_pre_restore/dump_to_dict/config_fingerprint、set_io_observer；高级键/restore 极端失败回滚与路径重绑仍在 backend；CanonicalState 仍骨架。
- QML/i18n：DeviceCard 显示 identityWarning（重复 HID serial）；守卫消息改 T("当前型号不支持该功能") 并有英文翻译；新增 3 条翻译（TS 4311 行/770 条、qm 92533 字节）。
- 测试 384（283 + 101：provider/路由/契约/golden）；i18n 17；visual 39；单真机 selftest 0 QML warning；qmllint 0。
- 规模：backend 4270、features/nano68 2476（catalogs 467/providers 1844/features+init 165）、tests 5219/384、app/devices 4064、QML 10440（Main 954 + 页面 6992 + 组件 2474 + qmldir 20）、TS 4311/770、QM 92533；n68 3051、main 323。
- 剩余/风险：Pro/Plus 仅实验性白名单（协议证据来自官方 bundle，无真机验证）；无第二真机/真机双设备时验证；CanonicalState 已完整投影（v1.115）但 nested 视图未上 QML；backend 旧 shim/路径回滚编排仍在；QML 仍有型号常量硬编码；能力守卫只对非 NANO68 fake 子集可见。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.113.0。

### v1.114.0 NANO68 Pro/Plus 实验性支持（2026-11-28）

- 官方 bundle 解包确认 NANO68/Pro/Plus/Ultra 共用 Fire controller/Nano68Profile/firmwareMark Nano68，仅 product ID/轴体/主题不同；只白名单 Pro/Plus：base 0x1064、Pro 0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143、Plus 0x1101；未发布/未验证的 Ultra（0x11A1 等）/LL 不加入。
- n68.py 新增 NANO68_FAMILY/FAMILY_PIDS/family_info/is_family_pid/is_experimental/experimental_key/product_id_for_path；device_paths 接受 family PID，dump PID 跟随实际 path；Nano68Adapter matches/handles_path/_descriptor 按 PID 返回 Pro/Plus 型号；backend restore 校验接受 family PID，读状态保留 family model。
- 卡片左上角常驻「实验性」角标（避开右上角 active/×）；进入配置前 LModal 警告（动态文案「%1 尚未经过充分测试…」+ HusCheckBox「不再提示」）；勾选并确认写 ui-settings.json 的 experimentalAcknowledged（按 model key：NANO68 Pro/NANO68 Plus）；不勾选每次提示；角标始终显示。新增 7 条相关翻译（TS 4363/780、QM 93597）。
- 测试 400（384+16：白名单/adapter/descriptor/卡片字段/ack 持久化/dump PID）；i18n 17；单真机 selftest 0 QML warning；qmllint 0。
- 规模：n68 3138、backend 4340（85 @Slot/25 Signal/11 Property）、ui_settings 103、nano68_adapter 133、tests 5290/400、QML 10621（Main 954 + 页面 6994 + 组件 2653 + qmldir 20）、TS 4363/780、QM 93597、docs/ui 39。
- 诚实限制：Pro/Plus 无真机验证（仅官方 bundle 协议证据），写入前备份；Ultra 未发布不白名单；QML 型号硬编码/双设备真机时序等既有边界仍在。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.114.0。

### v1.115.0 CanonicalState 完整投影 + QML limits 去硬编码（2026-11-28，微调）

- CanonicalState：api.py 从骨架落地为完整投影（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra）；to_qml() 生成与旧 info_map 键集/值/顺序一致的扁平 dev map，to_dict() 提供 nested 视图；state provider 构建 canonical 后 info=to_qml()，snapshot 额外返回 canonical；golden 等价测试覆盖读序/device/cal_keymap/config_fp/layout labels/adv/keys 过滤/perkey/slots/board/limits。
- QML limits 去硬编码：Remap/Advanced 的 layerNames/层数取 dev.layerNames/dev.limits.layers；Lighting 模式/侧灯列表取 dev.modes/dev.sideNames，offIndex/sideOffIndex 与亮度/速度范围取 dev.limits.lighting；Advanced 槽位 total 取 dev.slots；Keys/PerKey/Calibration/TestPage 的 boardW/H 取 dev；MacroPage 槽数取 dev.limits.macroSlots、CalibrationPage 矩阵取 dev.limits.matrixKeys；缺数据回退旧常量。像素回归 14 页最大差异 0.036%。**nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）**：backend 新增 canonicalState Property；Main 给 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 传 canonical，LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍扁平、flat fallback 保留。
- 收尾功能：固件提示参数化（firmware_tested；基础 NANO68=1.10 一次性提示，Pro/Plus 不启用）；关于页清空本地数据（两步危险确认，删除 %LOCALAPPDATA% 下 LibreLions，不碰键盘配置，下次启动执行/失败重试）；关于页版本行提交哈希（git short hash/—，LIBRELIONS_COMMIT 覆盖）；首次启动默认主题跟随系统、配色默认紫、语言按 QLocale；设置页输入 blocker 修复卡片穿透；Pro/Plus 默认名 model-aware；Pro/Plus 保持可写（无真机验证，备份后写入）。backend 标签清理：n68.RATE_NAMES/decode_action 展示辅助迁到 features/nano68/catalogs.rate_name/decode_action，直接 n68 引用 34→31（剩余 identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）。
- 测试 434（400+34，含 QML 发布收尾自检：aboutCommitHash/resetLocalDataButton/两个 reset dialog/experimentalDeviceDialog/firmwareNoticeDialog/settingsInputBlocker）；i18n 17；visual 44 图/14 对；单真机 selftest 0 QML warning；改动 QML qmllint 0 error。
- 规模：n68 3156、main 329、backend 4439 行（89 @Slot/25 Signal/11 Property）、ui_settings 121、i18n 431、features/api 708、state 304、catalogs 483、features/nano68 2544（providers 1896）、app/devices 4265、tests 5824/434、QML 11583（Main 991 + 页面 7824（LightingPage 678）+ 组件 2748 + qmldir 20）、TS 4439/794、QM 96387、docs/ui 44。
- 诚实剩余：无第二真机/Pro/Plus 真机；双设备时序未验证；**CanonicalState nested 已迁移 10 页**（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍消费扁平 dev、flat fallback 保留）；backend legacy n68 接触点（identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）仍在；QML 灯效语义数组/校准矩阵/宏槽数已数据驱动；capabilities 静态声明；打包/CI/签名/自动更新暂缓；日志不上传；官方网页驱动不参与锁。
- 版本入口 app/main.py 的 setApplicationVersion 设为 1.115.0。
