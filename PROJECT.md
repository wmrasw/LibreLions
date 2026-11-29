# LibreLions — NANO68 控制中心

> 当前状态、版本与交接说明见 **HANDOFF.md**；审计结论见 **AUDIT.md**，路线图见 **ROADMAP.md**。本文件描述 **v1.115.0（2026-11-28）** 的架构与现状。

Madlions NANO68（VID:PID `373B:1064`）的第三方开源本地驱动/配置软件，包含命令行 `n68.py` 与 PySide6 + QML 图形界面 `app/`。协议由官方网页驱动逆向并实机验证，完全离线运行、不需要管理员权限。本项目为非官方工具，与 Madlions（美加狮）无关联。

## 技术栈

- **语言**：Python 3.10+
- **GUI**：PySide6 6.11+（Qt for Python，LGPLv3；本机实测 6.12）+ QML
- **组件库**：PyHuskarUI 0.7（Ant Design for QML，Apache-2.0）/ HuskarUI（MIT）
- **键盘图**：68 键 65% 物理布局（16×5 单位；底行 SPACE 7u、RAlt/@FN/RCtrl x10/11/12、方向键 x13/14/15，16 列无空洞），自绘 QML 键帽，支持 4 层切换、多选、参数小字与悬浮提示
- **驱动核心**：`n68.py`，**3156** 行，仅 Python 标准库（ctypes Win32 HID）；CLI 29 个子命令、CMD 表 27 项、改键选项 149 个；含 Windows 命名互斥、按物理设备锁、稳定 UID、NANO68 家族白名单（base 0x1064 + Pro/Plus 实验性，Ultra/LL 排除）、family firmware_tested/default_name 元数据
- **测试**：`tests/run_tests.py` **5839** 行、**435** 项离线 check，不需要连接键盘（含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + 35 项 CanonicalState/QML canonical-only/收尾功能/QML 发布自检 + 静态守卫 QML bridge has no flat dev consumer，fake adapter）；`tests/i18n_check.py` 157 行、17 项 i18n 检查；`tests/visual_check.py` 186 行做 **44 图/14 组**亮暗对结构检查
- **i18n**：Qt 标准 qsTr/QTranslator/lupdate/lrelease；`app/i18n.py`（400 行）提供 `T()`（Backend 上下文）与 QML i18n 桥（language/availableLanguages/setLanguage/restartApplication）；选当前语言直接忽略（no-op），切换语言只保存 uiLanguage 并自动重启（不现场 retranslate，避免 LSegmented 回调误存 accentMode；释放单实例锁 + QProcess.startDetached，失败保留手动提示）；`app/translations/librelions_en_US.ts`（794 条、4439 行）/`.qm`（96387 字节）；`tools/build_i18n.py` 提取/编译

## 目录结构

```text
nano68/
├─ app/                     # PySide6 + QML 图形界面（QML 共 11533 行）
│  ├─ main.py               # 入口（329 行；启动按 uiLanguage 安装 QTranslator；语言切换自动重启 handler；aboutToQuit teardown_qml；GUI 设 N68_DEVICE_LOCK_TIMEOUT=1.0；v1.115 首次启动默认值/清空本地数据标记在日志打开前执行）
│  ├─ backend.py            # QObject 桥接（4439 行，89 @Slot/25 Signal/11 Property）：v1.115 canonicalState Property（nested 10 页）/commitHash/清空本地数据/固件提示 ack/model-aware 默认名；保留编排与 legacy shim
│  ├─ devices/              # HAL（4265 行）：base 131 / descriptor 208 / nano68_adapter 133 / registry 194 / fake_adapter 231 / __init__ 59 + features/（api 708（CanonicalState）+ init 57；nano68/ 2544：providers(1896) + catalogs(483) + features/init(165)）
│  ├─ theme_bridge.py       # 强调色桥接与持久化（v1.104 新增 default 模式 #722ED1；setAccentMode 允许 default/system/custom）
│  ├─ ui_settings.py        # ui-settings.json 读写（themeMode/accentMode/customAccent/experimentalAcknowledged；v1.115 首次默认值/固件 ack/清空本地数据标记）（121 行）
│  ├─ i18n.py               # 界面语言持久化 + QTranslator 安装 + QML i18n 桥 + Python T() helper；v1.115 首次启动按 QLocale 选默认语言（431 行）
│  ├─ translations/         # librelions_en_US.ts（4439 行/794 条，0 unfinished）/ librelions_en_US.qm（96387 字节）
│  ├─ layout.json           # 68 键物理布局（447 行；底行 SPACE 7u，RAlt/@FN/RCtrl x10/11/12，方向键 x13/14/15，16 列无空洞）
│  └─ qml/
│     ├─ Main.qml           # HusWindow + 侧边栏 + 页面栈 + 设置层/键盘测试覆盖层 + 未保存拦截 + 外观遮罩（976 行；导航按 caps 过滤；v1.115 设置页输入 blocker、给 10 页传 canonicalState）
│     ├─ pages/             # 11 个页面文件，共 7795 行（v1.115 limits 去硬编码 + 10 页 nested canonical；LightingPage 678、SettingsPage 976）
│     └─ components/        # 12 个组件文件，共 2743 行（v1.115 DeviceCard 实验性角标 357 / DeviceLanding 实验性+固件提示 748；KeyboardView、LModal、BusyOverlay、LSelect、LSegmented、LColorPicker 等）
├─ n68.py                   # 驱动核心 + CLI（3138 行，仅标准库；v1.114 NANO68_FAMILY/FAMILY_PIDS/family_info/is_family_pid/product_id_for_path，base+Pro/Plus 白名单（Ultra/LL 排除））
├─ run_app.py / start.bat   # 图形界面启动
├─ install.bat              # 一次性安装依赖
├─ requirements.txt         # PySide6-Essentials / PyHuskarUI / loguru
├─ tests/run_tests.py       # 离线协议与 GUI 后端测试（435 项，含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML canonical-only/收尾功能 + 静态守卫 QML bridge has no flat dev consumer）
├─ tests/i18n_check.py      # i18n 检查（17 项：语言隔离/T()/TS 794 条/QML CJK qsTr/同语言 no-op/切换保留 accent 等）
├─ tests/visual_check.py    # 截图结构检查（44 图 / 14 组亮暗对，尺寸/非空白/差异）
├─ tools/build_i18n.py      # 翻译提取/编译工具（lupdate + Python T() / lrelease）
├─ README.md                # 使用 + 协议文档（CC BY 4.0）
├─ docs/MULTIDEVICE.md      # 多设备与 HAL 设计/接口/接入步骤/限制（实验性，113 行）
├─ REPORT.md                # 逆向记录（CC BY 4.0）
├─ AUDIT.md / ROADMAP.md / HANDOFF.md / REVIEW.md   # 审计、路线、交接、回顾
├─ LICENSE / NOTICE / THIRD_PARTY_NOTICES.md
├─ licenses/                # 9 份许可证文本（LGPLv3/GPLv3/GPLv2、PyHuskarUI、HuskarUI、loguru、colorama、win32-setctime、Python PSF）
├─ docs/                    # 界面截图 + CC BY 4.0 文本
├─ backups/                 # 设备状态备份（本地，不入库）
├─ captures/                # 协议抓包（本地，不入库）
└─ archive/                 # 历史归档（旧 tkinter GUI、探针脚本、官方 bundle 分析副本；不入库）
```

## 架构与数据流

```text
QML 界面（Main.qml + pages/*，HuskarUI/Ant Design 组件）
        │  QVariantMap 数据 / 信号 / 槽
Backend(QObject)（app/backend.py；用户可见文案经 T()）
        ├─ 多设备门面：devices / activeDeviceId / deviceCount / selectDevice / refreshDevices
        ├─ HAL：app/devices/registry.adapter_for(path).open(path)（descriptor/base/nano68_adapter/fake_adapter）
        ├─ i18n：I18n 桥 + QTranslator（app/i18n.py，zh_CN 源字符串 / en_US .qm）
        ├─ 短操作：主线程同步调用（读取/写入/回读校验）
        └─ 长操作：单 QThread + _HidOpWorker（applyPerfAsync / factoryResetAsync）
        │  operationStarted / operationFinished / ioActivityChanged（队列信号）
n68.py（Hid / Nano68 / collect_all / write_all / ...；按设备 serial/path 的跨进程命名互斥锁）
        │  HID 65 字节报告（0x55 写 / 0xAA 应答）
NANO68 键盘
```

- 长操作（applyPerf / factoryReset）已放到单后台 QThread + worker：QML 调 applyPerfAsync/factoryResetAsync 立即返回 pending，主线程 busy 遮罩/阶段文案持续更新，operationFinished 统一收尾（成功 reload/updated，失败 toast）；普通读取/写入仍主线程同步（单次约 0.3-1s）；backup/restore 仍同步（GUI 暂无入口）。n68 observer 跨线程经 ioActivityChanged 队列信号回主线程。
- 跨进程设备锁（v1.111.1 起按物理设备）：n68.py 用 `_device_lock_key(path, serial)` 生成 key（有 serial 用 `serial:<serial>`，USB 重枚举仍同一把；无 serial 用 `path:<sha1(lower(path))[:16]>`），`_device_lock_name_for_key` 映射到 `Global\\LibreLions-NANO68-DeviceLock-v2-<hash>`；多 named mutex 账本按锁名独立 handle/depth/owner，不同 key 可并行（跨线程/进程）、同 key 串行；默认 4s 超时抛 DeviceBusyError（含等待秒数与设备提示），崩溃 WAIT_ABANDONED 自动释放。Hid 先开 handle、HidD 读 serial（零协议）后取对应锁；Nano68.__enter__ 重入同一 per-device 锁、close 释放两层；同线程递归保留。`N68_DEVICE_LOCK_NAME` 可强制所有设备映射到同一把锁（测试/兼容）；公共 `device_lock()` 默认产品级锁仅保留为 legacy/test helper。GUI 进程设 `N68_DEVICE_LOCK_TIMEOUT=1.0`。官方网页驱动/其它 HID 工具不经过该锁，无法自动检测。
- 多设备/HAL（v1.111，实验性）：backend 暴露 devices/activeDeviceId/deviceCount/selectDevice/refreshDevices；DeviceLanding 按 0/1/多台渲染（多台响应式 Flow 2→1 列 + 滚动，`DeviceCard.qml`），非 active 卡先 selectDevice 成功才进入配置。切 active 时 backend 重新读取该设备状态；profile 目录/设备名按 `_device_uid` 独立。**UID（v1.111.2）**：serial 非空 → `serial:<serial>`（换口/重枚举稳定）；无 serial → `no-serial:<sha1(lower(path))[:12]>`（path 依赖）；首次识别 active 时 `_apply_device_identity` 自动迁移旧格式 profile 目录（os.replace）与 devices.json 名称（冲突保留新、旧不删；失败 log 不阻塞连接；每进程每对一次，重启后 no-op）。`_device_session` 走 `app/devices/registry.adapter_for(path).open(path)`，HAL 统一 discovery/identity/session（matches/enumerate/probe/open/capabilities）。**Phase 0（v1.112.0）**：features 契约骨架、DeviceCapabilities detail/95 门控、backend capabilities Property + 47 槽守卫、QML 按 caps 显隐。**NANO68 家族（v1.114.0）**：n68.py 的 `NANO68_FAMILY` 白名单 base 0x1064 + 7 个 Pro PID（0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143，model NANO68 Pro）+ Plus 0x1101（NANO68 Plus）；Ultra（0x11A1 等）/LL 不加入。`device_paths` 接受 family PID，dump PID 跟随实际 path；Nano68Adapter matches/handles_path/_descriptor 按 PID 返回型号；backend restore 校验接受 family PID、读状态保留 family model；DeviceCard 左上角常驻「实验性」角标，进入配置前 LModal 警告（HusCheckBox「不再提示」写 ui-settings 的 `experimentalAcknowledged`，按 model 记录，不勾选每次提示）。Protocol evidence 来自官方 bundle（共用 Fire controller），**无真机验证**。
**Phase 1（v1.113.0）**：新增 `app/devices/features/nano68/`（约 2476 行）——Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless、session 由 backend 传入）+ catalogs 迁出；Nano68Adapter.features(path) 返回真实 facade，FakeAdapter 支持 features/raw_hid；backend 协议/字节实现迁入 providers（4837→4270 行），保留 busy/异步/path 重绑/回读/回滚/本地 profile/阈值/消息编排与同名旧 shim；QML DeviceCard 显示 identityWarning，守卫消息已 T() 并翻译。**仍保留的 n68 接触点**：无 adapter 时 Nano68/Hid legacy fallback、_device_hid legacy、n68.decode_action/RATE_NAMES、load_dump/save_pre_restore/dump_to_dict/config_fingerprint、set_io_observer；高级键/restore 极端失败回滚与路径重绑仍在 backend；**Phase 2（v1.115.0）**：CanonicalState 完整投影落地（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra），state provider 构建 canonical 后 info=to_qml()（旧扁平 dev 键集/值/顺序完全兼容），snapshot 额外返回 canonical；QML 全部 canonical-only（10 页 + Main/DeviceLanding），QML 层已全部 canonical-only；QML 主要 limits/catalogs 去硬编码（Remap/Advanced layerNames/layers、Lighting modes/sideNames/limits.lighting、Advanced slots、Keys/PerKey/Calibration/TestPage boardW/H，缺数据回退旧常量）；canonical limits 含 keys=68（layout）、matrixKeys=128（校准索引空间，勿混用）、macroSlots=10，以及 limits.lighting 的 mainForcedFullColor [1,5]/mainNoSpeed [2,3]/sideSpectrum [1]/sideUsesSpeed [0,1,3]/sideUsesColor [0,2,3]；MacroPage 槽数取 dev.limits.macroSlots、CalibrationPage 深度/状态数组取 dev.limits.matrixKeys、LightingPage 灯效语义数组取 dev.limits.lighting（缺省回退 NANO68 常量）。backend 标签清理：n68.RATE_NAMES/decode_action 迁到 features/nano68/catalogs.rate_name/decode_action，直接 n68 引用 34→31。**QML 全部 canonical-only（10 页 + Main/DeviceLanding）**：backend 新增 canonicalState Property（_apply_read_state 设置 nested to_dict()，清 active/无状态为空），Main 给 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 传 canonical；全部 QML 层已 canonical-only：10 页 + Main + DeviceLanding 均无 property var dev/window.dev/backend.current() 消费，只在 canonical 缺失时回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；flat QML 层已移除（旧/空 canonical 行为不变）；**MacroPage/ConfigPage 本轮接入（范围有限）**：Macro 取 `canonical.status.ok`/`canonical.limits.macroSlots`（dev 回退），宏数据仍独立走 `backend.readMacros`（canonical 无 macros 段）；Config 取 `canonical.status.ok`/`canonical.capabilities`（dev 回退），profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main 不再复制 flat dev、页面都不接收 dev；DeviceLanding active 固件读 canonical.status；flat QML 层已移除；backend current() 仍存在但只供 backend 测试/CLI，不再是 QML 契约；**仍保留**：无 adapter 时 Nano68/Hid legacy fallback、_device_hid legacy、identity/family、本地 dump/restore 策略、raw Hid fallback（n68.RATE_NAMES/decode_action 已迁 catalogs）；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；第二型号全功能未完成；capabilities 是静态声明非设备上报。选择语义（v1.111.3）：不再自动 failover/自动选设备——active 拔出（2 次 poll，同 serial 重枚举 rebind 除外）只清空 active 并回首页，由用户点卡片；`_check_home_arrival`/refresh/refreshDevices 在无 active 时不自动选、不读任意键盘；selectDevice 失败时 previous 在则恢复 previous、previous 不在则清空（不切别的），QML 留主页 toast。重复 serial（v1.111.3）：serial 仅是 USB 描述符、不保证唯一（真机 observed 2024-04-25 像批次），多设备 present 同 serial 时用路径限定 effective uid `serial:<serial>#p:<sha1(path)[:8]>`，卡片/名称/profile 隔离并带 `identity_ambiguous`/`identityWarning`（每 serial 只 warning 一次）；冲突出现/消失时 active 的 serial-only profile/名称往返迁移，历史共用目录无法拆分时保留+warning。USB path 重枚举用 serial（其次 uid）重绑；同路径换机 absent→present 清 identity 重 probe；非 active 断连卡按扫描 TTL 清理。
- 所有写操作：读当前值 → 写入 → 回读校验 → 失败用 BottomMessage/HusMessage 提示；高级键绑定（bindMT/bindDKS/bindTGL/bindPair）失败时自动回滚旧 keymap、旧槽位与旧 travel，回滚失败则自动清理无引用的孤儿槽位。
- backend 通过 `@Slot` 暴露设备读写、备份/还原、本地配置档、主题设置等接口；QML 只依赖 dev 快照与 `backend.*`，不直接碰 HID。
- 离线测试直接 import `n68` 与（有 PySide6 时）backend 的纯逻辑部分，不访问设备。

## 图形界面结构（v1.91）

- **设备选择页（首页，v1.07 起；v1.111 多设备）**：设备卡片与连接状态、刷新设备、进入配置；支持可选本地官方产品图与自定义设备名；无设备时显示空状态并每 5s 自动等待接入，配置页断连会提示并返回首页（v1.109.1 空状态内容整体上移 24px，连接提示视觉居中）。多设备：`backend.devices` 驱动 0 空状态 / 1 台 480×410 居中大卡 / 多台响应式 Flow（宽 2 列、窄 1 列 + 滚动）；`DeviceCard`（272 行）显示名称/型号/固件/序列/连接态，active 高亮 +「当前设备」角标，断连卡变暗不可点；点击非 active 卡仅 `selectDevice` 成功才进入配置；页头按真实 connectedCount 显示连接数（全断「未连接设备」）；右下角齿轮打开设置层。
- **7 个主导航页**（侧栏顺序）：
  1. **改键**：68 键键盘图 4 层切换 + 右侧「键盘按键/系统/宏/灯效/扩展」分类键值网格 +「恢复默认键值」（确认框，只恢复当前键默认值）；v1.110.1 起语言切换自动重启，全新 English 进程下分类过滤与 backend.keyOptions group 一致（Remap System 25 项正常）。
  2. **灯效**：主灯模式/亮度/速度（5 档吸附、显示百分比）/全彩/自定义颜色/箱灯；子页「自定义键灯」逐键 RGB（可多选）。每次进入重置为设备当前状态（丢弃未保存编辑、不主动 refresh），窗口最小可滚动时重新进入自动滚回顶部（v1.110.4，`pageFlick.contentY = 0`）；有未写入修改时离开会弹「配置未保存」对话框。
  3. **行程**：行程/RT/死区编辑 + 每键 RT 开关/连续 RT/换轴 + 全局断触优化 + 实时预览；子页「性能」轮询率/防抖。v1.110.1 英文布局修复：轴体下拉一行、应用轴体按钮另起一行占满宽度；断触优化说明可换行；三个批量按钮 Flow 自动换行（右栏 width=380 无溢出）。
  4. **高级键**：键盘图选键，图形化编辑 MT / DKS / TGL / RS / OKS / SOCD / 宏绑定，槽位占用显示与解除；写入失败自动回滚；检测到无 keymap 引用的孤儿槽位时显示 warning +「清理」按钮（确认后调用 backend.cleanOrphanSlots()，无孤儿时隐藏）。DKS 区间 1-4 格保留浅灰底（`colorFillQuaternary`）但无常驻边框（`border.width=0`），选中/拖选显示主色块 + 白色数字。
  5. **宏**：M1-M10 步骤编辑（按下/抬起、按键、延迟），支持键盘录制、增删/上下移动/保存/清空与回读校验。每次进入先把选中槽位重置为 M1，再静默重读设备（`readMacrosQuiet()`，不闪加载遮罩）并重置选中宏步骤；显式「重新读取」仍走普通 readMacros() 并显示加载提示；有未保存修改时离开或切换宏槽位会弹「配置未保存」对话框。v1.106：拖拽命中层固定在列表视口左侧（不随 delegate 回收，最小窗口可稳定拖拽）；拖拽后 `positionViewAtIndex(..., Center)` 定位到插入点；「清空列表」只清当前编辑列表并标脏不写设备（toast「已清空编辑列表（未写入设备），点「保存宏」后生效」），保存时才写。
  6. **校准**：官方流程校准页（实时上报开关、开始/保存、键盘图实时按压深度）。
  7. **配置**：本地配置档管理与整机备份/还原；底部「恢复出厂」卡片（透明背景 + colorBorder 细边框、正常标题色；按钮为小号全称「恢复出厂设置」）——仅设备连接时可用；强调色固定红 #E5484D（hover #F06A6A / active #C93C42，白字，不跟随主题）；点击为两步确认：第一步「恢复出厂设置」说明弹窗（红色「继续」/「取消」），第二步「二次确认」提示校准数据不可从备份应用（红色「确认恢复」/「取消」），只有第二步确认才调用 backend.factoryReset()（先备份再发送 0xEE、等待设备恢复并刷新状态）。
- **未保存保护（v1.89，灯效/宏）**：离开前拦截并记录目标（侧栏页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位切换），三按钮「留在此页」「放弃并离开」「保存并离开」（保存为主色）；保存并离开调用 savePending（灯效 backend.applyLight / 宏 backend.writeMacro），成功才跳转，失败留在当前页；点当前页/同宏槽位、设备断开回首页不弹窗；显式「重新读取/刷新」按钮仍是直接重置语义。v1.90 起宏页进入自动重读为静默读取（不闪遮罩）。
- **设置全屏层（不占侧栏）**：界面设置（主题/配色为两个 LSegmented 分段选择器：主题 3 段宽 330、配色 3 段宽 330（默认紫/跟随系统/自定义），均 `block:true` 等宽铺满；轨道 colorFillSecondary 灰色、选中胶囊 colorPrimary 且文字白色；默认紫=#722ED1 并持久化 `accentMode="default"`；右侧 LColorPicker 仅自定义可用且改为关闭后 `committed` 提交一次；主题/配色切换走 Main `applyAppearance()`：全窗「应用中…」无转圈遮罩先绘制 30ms 再重算，40ms 后关闭；语言 HusSelect 保留且 `clearEnabled:false`，选择后保存 uiLanguage 并立即自动重启到主页）与关于；每次打开都回到「界面设置」。主题/强调色持久化到 `%LOCALAPPDATA%\LibreLions\ui-settings.json`，主题默认深色。
  - 关于页：版权卡显示「项目许可证：Apache License 2.0」；「开源许可声明」按钮打开独立 LModal（info tone、约 940 宽、左侧 9 个第三方项目列表 + 右侧只读等宽许可证全文、可滚动、单按钮「关闭」）；文本来自 backend 只读 Slot `licenseCatalog()`（读仓库 LICENSE/licenses/docs 文件，无设备 IO，缺失文件给提示不抛错）。关于卡另有醒目三选一许可声明：PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 LGPL-3.0 并按动态链接使用；Qt 库按 LGPL-3.0 使用，共享库独立可替换。许可窗口 Qt/PySide6 条目正文前有「合规提示（PySide6 三选一许可；本项目选择 LGPL-3.0 动态链接）」块（列出三种选项与选择、著作权人说明、可替换库、qt.io/code.qt.io 链接，并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文）；右侧文本区支持右键菜单（PyHuskarUI HusContextMenu，「复制 / 全选」）。v1.98 起许可文本区选中文字亮色为 #ffffff、暗色为主题默认 #f3f3f3，边框始终为对应主题灰色（`colorBorder`），hover/focus/选中不再变主色；v1.99 尝试切换条目时复位滚动（真实窗口仍复现白屏）；v1.100 改为每次切换条目用 Loader 销毁并重建 HusTextArea（新实例天然 contentY=0、无滚动/渲染残留，同条目跳过、不同条目即使文本相同也重建；右键菜单改从当前 Loader.item.textArea 取），彻底修复滚动后切换条目白屏；v1.101 重建期间显示无边框/无背景「加载中…」占位（至少 80ms），新查看器 160ms OutCubic 淡入（关闭动画直接显示），快速连续切换用代次校验丢弃旧 Timer，占位+淡入总过渡约 0.24–0.34s。
- **键盘测试（独立全屏覆盖层，不占侧栏，v1.83 起；v1.86 入口/提示细节调整）**：主页右下角、设置齿轮左侧 12px（同一行）「键盘测试」pill 按钮进入，pill 样式不变（1120×720 不重叠）；主标题「键盘测试」+ 副标题「按下键盘上的按键进行测试。」整体右移 14px。每次重新进入测试页会清空上次测试内容（当前按下 / 最大同时 / 累计次数 / 已测试键 / 最近按键 / APM 全部归零；隐藏时只清按下防卡键，焦点变化不会误清空）；键盘图为固定物理布局（`backend.testLayout()` 只读读取 app/layout.json，不依赖设备 keymap / labels），未连接设备也能显示与测试（可测键固定 67，@FN 显示「FN」）；只捕获本机窗口的按键事件，不做任何设备 I/O、不与键盘通信：按下键帽缩小（scale 0.93）并高亮、松开回弹，键位三态（按下 / 已释放 / 未测试）；「统计」面板显示当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键、APM（3 秒，最近 3 秒次数 × 20）并可清空；黄色提示三行：部分按键可能由硬件处理而无法被捕获 / 更改过绑定的按键可能无法被正常捕获 / 测试时需窗口在前台（本页只读本地按键，不与键盘通信）。页面无右上角「返回首页」按钮，点左上角「首页」面包屑或标题栏首页按钮关闭；Esc 不退出，作为可测试按键计入统计；与设置层互斥。

## 本地配置与备份

- 本地配置档存于 `%LOCALAPPDATA%\LibreLions\profiles\<设备 ID>\`，支持命名保存/应用/重命名/删除/导入导出；整机指纹与板载不一致时配置页显示「板载配置·未备份」。
- 整机备份/还原：`dump`/`restore-all`；还原前自动保存 pre-restore 快照（保留最近 10 份），restore 做 VID/PID 校验，失败自动回滚；忙碌遮罩跨多次设备会话保持连续并显示阶段。恢复出厂设置（CLI factory-reset / GUI 危险操作卡）执行前也会自动保存完整配置备份，但复位会清空全部配置并可能清除校准数据。
- 数据安全：本地配置档 JSON 原子写（临时文件 + `os.replace`）；dump 文件带 `schema=1`，旧备份兼容、未来 schema 被拒绝；后端用 loguru 记录写失败/回滚/清理。v1.110.2 起退出/重启顺序修正：aboutToQuit 先 `teardown_qml()` 关根窗口并销毁 QML 引擎（backend/themeBridge/i18n 仍存活），再 `backend.shutdown()`；关闭期 QML 警告降为 DEBUG，避免日志里成批 `Cannot read property ... of null`。
- 多配置档只用本地文件模拟：NANO68 固件 1.10 不支持设备侧多档；校准数据固件不可读/备份。

## 运行与验证

```bat
install.bat                       :: 一次性安装依赖（PySide6-Essentials + PyHuskarUI + loguru）
start.bat                         :: 启动 LibreLions（或 python run_app.py）
python n68.py -h                  :: CLI 帮助（29 个子命令，默认 dry-run）
python -m app --selftest          :: 启动并截图到 docs/ui-main.png 后退出
python -m app --shots             :: 浅色截图 14 页（设备选择 + 9 配置页 + 设置/关于/许可 + 键盘测试）到 docs/ui-*.png，需设备
python -m app --shots-dark        :: 暗色截图 14 页（输出 *-dark.png），需设备
python tests/run_tests.py         :: 435 项离线测试（无需设备，含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能），当前全通过
python tests/i18n_check.py       :: 17 项 i18n 检查（语言隔离/翻译完整性/QML qsTr 覆盖/同语言 no-op/切换保留 accent），当前全通过
python tools/build_i18n.py        :: 提取 QML+Python 翻译并编译 .qm（--extract / --compile 可分开）
python tests/visual_check.py      :: 44 图 / 14 组亮暗对的结构检查（尺寸/非空白/亮暗差异），当前 PASS
```

命令行（无第三方依赖）：

```bat
python n68.py info
python n68.py dump --out backups/my.json
python n68.py keys
python n68.py restore-all backups/my.json --apply --yes
python n68.py clean-orphans          # 只检测高级键孤儿槽位
python n68.py clean-orphans --apply  # 写 0 清理并回读校验
```

## UI 改动约定（2026-11-25 起）

- 页面只接收 dev 快照、调用 `backend.*`，不直接碰 HID。
- 任何显示设备当前值的控件（滑条/开关/输入框/下拉/取色器）在 dev 变化后必须显式同步一次；不能只依赖初次绑定，否则用户拖动过控件后绑定会失效。
- 所有设备读写自动触发布局顶层的忙碌遮罩；页面不需要自己再做全屏 loading。
- 多键/全部写入必须保留确认框；危险绑定必须先经 `backend.isFactoryResetToken` 判断。
- 新增或移动页面（含全屏覆盖层）时同步更新：pages/qmldir、Main.qml 的 pageIndex/pageTitle/StackLayout 与覆盖层状态、app/main.py 的 PAGE_KEYS（--shots）、README 页面列表、docs/ui-*.png。
- 颜色优先用 HusTheme；Canvas 用明暗两套调色板，并在主题切换时 requestPaint。warning 文字用成对 token（暗色 `colorWarning` / 亮色 `colorWarningText`）；键盘图参数小字、悬停提示、行程图例、搭档键黄框等硬编码色必须给明暗两套值。
- 弹窗统一使用 `components/LModal.qml`（继承 HusModal，全项目唯一弹窗外壳）：tone 决定标题图标（none 无 / info 蓝 i / warning 黄 ! / danger 红 ×），副标题只用 `description`（bodyDelegate 只放输入控件），底部按钮顺序 [取消][次操作][确认(主色)] 且全部 `focusPolicy: Qt.NoFocus`；输入型弹窗 tone=none；确认后先 `closeForWork()` 无动画关闭弹窗，再 `Qt.callLater` 执行设备写入/跳转，避免与忙碌遮罩重叠。
- 全局忙碌遮罩使用 Overlay 层 Popup（覆盖整个窗口含自绘标题栏），忙碌期间拦截标题栏/窗口按钮的 QML 点击；初始加载同样覆盖整窗；原生标题栏空白拖动受 HusWindow WM_NCHITTEST 限制。转圈规则（v1.105）：只有主题/配色「应用中…」遮罩无转圈，设备读写等常规忙碌与初始加载均保留转圈（`showSpinner = !applyingAppearance || initialLoading`）。
- 下拉框清除规范（v1.102 起；v1.103 加大命中区）：16 个 HusSelect 按「空状态是否合法」区分——可清空/未选合法的保留 ×，必须有值的加 `clearEnabled:false`（只显示向下箭头）；8 个可清除下拉改用 LSelect（右侧透明命中层，整行高、约 30px/自适应宽，仅悬停有值时生效，点击等价 currentIndex=-1 + clickClear）；HusSegmented 用于 2-3 段互斥选择（如主题 3 段、配色 2 段），`block:true` 让每段等宽铺满，currentIndex 与外部状态双向同步时用 onXxxChanged 命令式回写、只在用户点击且值变化时保存一次。
- 文本与按钮不要依赖空格键触发；交互控件默认 `focusPolicy: Qt.NoFocus`，除非明确需要键盘输入。
- 可滚动区域统一 `ScrollBar.vertical` + `boundsBehavior: Flickable.StopAtBounds`，重进页面重置到顶部。

## 已知限制

- 仅 Windows；基于固件 1.10（其它固件版本字段可能不同）。
- 长操作（applyPerf/factoryReset）已后台线程化；普通 HID 读写仍在 GUI 主线程同步（单次约 0.3-1s），backup/restore 仍同步（GUI 无入口）。
- 跨进程设备锁只覆盖 LibreLions CLI/GUI；官方网页驱动/其它 HID 工具不参与，仍可能抢占设备。
- async 的自动化覆盖仍限于 fake harness；设备锁有 3 项离线回归（同线程重入、跨进程争用超时、子进程退出后可获取），尚未真实设备端到端；视觉检查为结构级 smoke（尺寸/非空白/亮暗差异），非像素级 golden。
- 未打包发布（用户明确暂不考虑发布打包）；若将来发布需 PyInstaller --onedir 满足 LGPL 可替换库要求，CI 亦暂缓。
- 校准数据固件不可读取/备份，误校准只能重新校准；校准原始数据不可导出。恢复出厂设置会清空全部配置并可能清除校准数据；复位后校准状态未验证（0xAA 不可读，`cal status` 需按键采样），校准不可备份。
- 整机恢复出厂（0xEE）提供显式入口（CLI `factory-reset` 默认 dry-run；GUI 配置页「恢复出厂」卡片两步确认；执行前自动备份），不随普通操作隐式触发；固件刷写（bootloader PID 0x202B）不提供。FN 0x08「长按恢复出厂」只是可绑定的功能键，绑定需二次确认（CLI 需 `--force`），与整机复位命令不同。
- 无设备侧多配置档，配置档以本地文件模拟。
- 多设备/HAL 为实验性：仅单真机 + fake/patched 验证（真机双设备时序未验证）；锁已按 serial/path 分设备（不同键盘可并行、同键盘串行），但 GUI 仍是单 active 门面；无 serial 设备重枚举会换锁；不自动 failover/选设备（active 拔出或选择失败→回首页卡片，用户自己点）；重复 serial 用路径限定 effective uid 隔离 profile/名称，但冲突出现/消失时身份会变化、历史共用数据无法拆分时保留（仅 warning）；无 serial 按 path、升级前已换过口可能反推不到旧 uid、旧/新目录冲突时旧不删不合并；NANO68 9 域 provider 已迁移（Phase 1），CanonicalState 已完整投影（Phase 2），但 backend 仍保留 legacy n68 fallback/旧 shim/路径回滚编排；nested canonical QML 全部 canonical-only（10 页 + shell）；Pro/Plus 仅实验性白名单且可写（官方 bundle 同 controller 证据，无真机验证；写入前备份；Ultra/LL 未白名单；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；QML 全部 canonical-only（10 页 + Main/DeviceLanding）（flat QML 层已移除；backend 内部仍有 current()/n68 残余）；剩余常量集中在 backend legacy 与 identity/family）；capabilities 已驱动 QML 门控但为静态声明非设备上报；设备丢失检测约 2 次 poll（≤5s，仅清空不自动切）；断连卡 TTL 按扫描次数。
- GUI 与 CLI 的设备级互斥只有 GUI 单实例锁 + 文档约束，仍可能与官方网页驱动/HID 工具抢占。
- 键盘测试页只捕获窗口前台的本机按键，键盘图为固定物理布局（不依赖设备连接）：部分按键可能由硬件处理或改键后无法被正常捕获；窗口失焦/切后台时按下态会自动清空；重进页面会清空上次统计。
- i18n 只做 zh_CN/en_US；选择当前语言直接忽略（无保存/无重启）；切换语言保存 uiLanguage 后立即自动重启（回到主页，不保留当前页；不现场 retranslate、配色字段保持；自动拉起失败时保留手动重启提示）；n68 CLI 仍为中文；backend 日志与缺失许可证兜底文案仍中文（非主 UI）；动态数量文案暂用 `key(s)`/`slot(s)` 简化；英文截图未入 docs（截图保持中文默认）。

## 发布前检查

- git 已初始化（基线提交 `5e9e50a`）；`git status` 不应包含本地材料：`archive/`（官方 bundle、探针脚本）、`backups/`（设备备份）、`captures/`（抓包）、`__pycache__/`、`*.bin`、`pre-cal-*.json`、`.cal-session.json`、可选官方产品图等（`.gitignore` 已覆盖）。
- 确认 LICENSE / NOTICE / THIRD_PARTY_NOTICES.md / licenses/ 齐全；分发包必须携带 `LICENSE`、`licenses/`、`THIRD_PARTY_NOTICES.md`。
- 运行 `python tests/run_tests.py`（435 项）、`python tests/i18n_check.py`（17 项）、`python tests/visual_check.py`（截图结构检查）与 `python -m app --selftest`（单真机）。
- （发布暂缓）若将来二进制分发，使用 PyInstaller `--onedir`，保留可替换的 Qt/PySide6 库文件（LGPLv3 要求），不要单文件隐藏 Qt；应用内关于页/「开源许可声明」窗口需可见 LGPL-3.0 声明（版权、许可证全文、源码获取方式），不得添加限制用户修改/替换 Qt 库或反向调试这些修改的条款。

## 许可证与合规

- 代码：**Apache License 2.0**（`LICENSE`）。
- 文档：**CC BY 4.0**（`docs/LICENSE-CC-BY-4.0.txt`）。
- 第三方组件：`THIRD_PARTY_NOTICES.md`、`licenses/`。
- PySide6/Qt 为 **LGPLv3**：PySide6 / shiboken6 提供 LGPL-3.0 / GPL-2.0 / GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 LGPL-3.0 并以动态链接方式使用，未静态链接；二进制分发必须使用可替换库文件的目录布局（onedir）、附带 LGPLv3 文本并允许用户替换 Qt 库；不使用 GPL-only 的 Qt 模块。应用内已在关于页给出醒目三选一许可声明（选择 LGPL-3.0），并在「开源许可声明」的 Qt/PySide6 条目中提供合规提示、著作权人说明（版权归各自的著作权人所有，详见其源码文件头部声明）与 LGPL/GPL-3.0/GPL-2.0 全文及源码获取链接。
- 本项目为非官方工具，与 Madlions（美加狮）无关联。
