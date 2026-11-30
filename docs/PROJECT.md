# LibreLions — NANO68 控制中心（v1.0.1，收尾版）

> 第三方、非官方、完全离线的 MADLIONS NANO68（USB `373B:1064`）本地驱动与配置软件。当前版本 **v1.0.1**；交接、设备状态与安全警告见 [HANDOFF.md](HANDOFF.md)，审计/路线见 [AUDIT.md](AUDIT.md) / [ROADMAP.md](ROADMAP.md)，多设备/HAL 设计见 [docs/MULTIDEVICE.md](MULTIDEVICE.md)。本文件只描述当前架构与现状，不记录逐版本变更。

## 项目定位

- 面向 NANO68 磁轴键盘的**本地**配置工具：改键/灯效/行程/高级键/宏/校准/多配置档，全部走 USB HID，不依赖官方网页驱动、不需要联网、不需要管理员权限。
- 两种入口：命令行 [n68.py](../n68.py)（仅标准库）与 PySide6 + QML 图形界面 [app/](../app)。
- 协议由官方 WebHID 驱动逆向并用实体键盘逐项验证；逆向记录见 [REPORT.md](REPORT.md)，协议细节与命令示例见 [README.md](../README.md)。
- 非官方项目，与 Madlions（美加狮）无关联；产品名仅用于说明兼容性。

## 技术栈

- **语言**：Python 3.10+（本机 Python 3.14.7）。
- **GUI**：PySide6（Qt for Python）6.11+，本机实测 6.12；PyHuskarUI 0.7（Ant Design for QML）+ HuskarUI；QML 自绘 68 键键盘图。
- **驱动核心**：[n68.py](../n68.py) 3156 行，仅 Python 标准库（ctypes 调用 Win32 HID）；CLI 29 个子命令、CMD 表 27 项；按物理设备的跨进程命名互斥锁；NANO68 家族白名单。
- **i18n**：Qt 标准 qsTr/QTranslator/lupdate/lrelease；[app/i18n.py](../app/i18n.py)（431 行）提供 `T()` 与 QML i18n 桥；当前仅 zh_CN / en_US。
- **测试**：[tests/run_tests.py](../tests/run_tests.py) 6100 行 450 项离线 check（自定义 checks，不是 pytest；含 async failure busy 回归）；[tests/i18n_check.py](../tests/i18n_check.py) 157 行 17 项；[tests/visual_check.py](../tests/visual_check.py) 186 行做 44 图/14 组亮暗对结构检查。

## 目录与关键文件

```text
nano68/
├─ app/                    PySide6 + QML GUI
│  ├─ main.py              入口/版本/单实例锁/QTranslator/主题/Nuitka 重启（frozen+Popen，GetModuleFileNameW 解析 exe）/--selftest/--shots（404 行）
│  ├─ backend.py           QML ↔ 驱动桥（5843 行；121 @Slot / 37 Signal / 13 @Property，含 _HidOpWorker 2/2）
│  ├─ devices/             HAL + NANO68 features/providers（4554 行）
│  ├─ qml/                 24 个 QML（Main 994 + 11 页 8176 + 12 组件 2809 + 2 qmldir 20 = 11999 行）
│  ├─ layout.json          68 键物理布局（16×5 单位，底行 SPACE 7u 等）
│  ├─ theme_bridge.py      强调色桥接与持久化（88 行）
│  ├─ ui_settings.py       ui-settings.json 读写（121 行）
│  ├─ i18n.py              语言持久化 + QTranslator + QML i18n 桥 + T()（431 行）
│  └─ translations/        librelions_en_US.ts（814 条/4558 行）/ .qm（99244 字节）
├─ n68.py                  驱动核心 + CLI（3156 行，仅标准库）
├─ tests/                  run_tests.py / i18n_check.py / visual_check.py
├─ tools/build_i18n.py     翻译提取/编译（lupdate + lrelease）
├─ tools/real_device_guard.py  只读真机状态守卫（119 行；校验 baseline/指纹/MT-DKS-TGL/orphan/monitor，默认不写设备）
├─ docs/                   界面截图（44 张 ui-*.png）、MULTIDEVICE.md、CC BY 4.0 文本
├─ licenses/               13 份第三方许可证文本
├─ README.md              使用 + 协议摘要
├─ PROJECT.md / HANDOFF.md / AUDIT.md / ROADMAP.md / REPORT.md
├─ THIRD_PARTY_NOTICES.md / LICENSE / NOTICE
└─ backups/ captures/ archive/   本地材料，不入库（.gitignore）
```

- 关键入口：图形界面 [app/main.py](../app/main.py)、[run_app.py](../run_app.py)、[start.bat](../start.bat)；依赖安装 [install.bat](../install.bat)；CLI 见 `python n68.py -h`。
- 设备发现/身份/会话/平台数据边界：[app/devices/](../app/devices)（descriptor、base、nano68_adapter、registry、fake_adapter）+ [features/nano68/local_store.py](../app/devices/features/nano68/local_store.py)（dump/指纹/pre-restore）；adapter 暴露 default_name/family_metadata/family_pids/device_uid/legacy_device_uid。
- NANO68 功能实现：[app/devices/features/nano68/](../app/devices/features/nano68)（features facade、providers、catalogs）与 [app/devices/features/api.py](../app/devices/features/api.py)（CanonicalState/DeviceCapabilities）。

## 架构与数据流

```text
QML（Main.qml + 10 个页面 + DeviceLanding；canonical-only）
        │  canonical: backend.canonicalState（QVariantMap = CanonicalState.to_dict()）
Backend(QObject)  app/backend.py
        ├─ 多设备门面：devices / activeDeviceId / deviceCount / selectDevice / refreshDevices
        ├─ HAL session：registry.adapter_for(path).open(path) → Nano68Adapter → n68.Nano68
        ├─ features：Nano68Adapter.features(path) → Nano68Features（9 域 provider + catalogs）
        ├─ 本地 profile / pre-restore / 备份文件路径与策略
        └─ 长操作 + async read + lighting/remap/macro/advanced/perkey/travel apply：QThread + _HidOpWorker（applyPerfAsync / factoryResetAsync / selectDeviceAsync / refreshAsync / applyLightAsync / setKeyAsync / resetKeyAsync / writeMacroAsync / bind*Async / setPerkeyManyAsync / fillPerkeyAsync / travelBatch*Async）
        │
n68.py（Hid / Nano68 / 协议读写 / 按物理设备跨进程锁）
        │  USB HID 65 字节报告（0x55 写 / 0xAA 应答）
NANO68 键盘
```

- **QML 契约**：QML 设备状态全部 canonical-only。10 个页面（Lighting/PerKey/Remap/Keys/Performance/Advanced/Macro/Calibration/Config/Test）+ [Main.qml](../app/qml/Main.qml) + [DeviceLanding.qml](../app/qml/components/DeviceLanding.qml) 只消费 `backend.canonicalState` 的 nested 视图，无 `property var dev` / `window.dev` / `backend.current()` 消费；[tests/run_tests.py](../tests/run_tests.py) 有静态守卫 `QML bridge has no flat dev consumer`。canonical 缺失时只回退 NANO68 常量，QML 层已无 flat dev 数据源。
- **backend 边界**：state provider 先构建 [CanonicalState](../app/devices/features/api.py)（`to_dict()` 为 nested 视图，`to_qml()` 生成兼容旧 `info_map` 的扁平投影供 backend 内部/测试使用）；`_apply_read_state` 把最新 nested canonical 写入 `@Property("QVariantMap", notify=updated) canonicalState`，无 active/无状态时为空。`backend.current()` 扁平接口仍在，只供 backend 测试/CLI，不再是 QML 契约。
- **backend 的 n68 边界（已部分收尾）**：直接引用由 **31 行→14 行（实际调用 27→8）**；身份/卡片元数据/本地 dump/pre-restore 已改走 [Nano68Adapter](../app/devices/nano68_adapter.py)（`default_name`/`family_metadata`/`family_pids`/`device_uid`/`legacy_device_uid`）与 [local_store.py](../app/devices/features/nano68/local_store.py)（`load_dump`/`config_fingerprint`/`save_pre_restore`/`migrate`/`prune`/`is_family_dump`）。**仍保留的 seam（不是 0）**：无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 的安全回退；这些是下一步/测试兼容 seam。
- **写入安全**：所有写操作先读当前值 → 写入 → 回读校验，失败用消息提示；高级键绑定（MT/DKS/TGL/PAIR）失败自动回滚旧 keymap、槽位与 travel，回滚失败清理无引用孤儿槽位；restore 做 VID/PID 校验并自动回滚，写前保存 pre-restore 快照（保留最近 10 份）。
- **线程 / async read 切片**：applyPerf / factoryReset 走单 QThread + worker（`operationFinished` 收尾）；新增 `selectDeviceAsync(str)`/`refreshAsync()` 复用同一 `_HidOpWorker` 单 QThread——worker 仅调用 QObject-free `_read_state_data(path)`，主线程执行 `_apply_read_state`/`_set_active_path` 并 emit `deviceSwitchFinished`/`refreshFinished`；**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。DeviceLanding 卡片点击优先 async（旧后端同步 fallback，ok 才进入），Main/Lighting/Performance 刷新按钮优先 `refreshAsync`（旧后端 fallback）；**lighting + remap 异步写切片**：`applyLightAsync`/`applyLightRequested` 与 `setKeyAsync`/`resetKeyAsync`/`remapRequested` 复用 worker；`_apply_light_work`（校验/apply/回读/snapshot）与 `_remap_work`（校验/写键或恢复默认/回读/snapshot）在主线程 `_finish_long_op` apply + 完成信号（remap 额外 `updated`）；LightingPage 应用按钮、RemapPage 应用改键/危险确认/恢复默认键值优先异步（旧后端 fallback 同步），savePending 未保存离开仍同步 `applyLight`；**macro 异步写切片**：`writeMacroAsync` + `macroWriteRequested`，worker `_write_macro_work`（读宏区→合并→写→回读校验→canonical macros），主线程 `_finish_long_op` 更新 canonical macros + `operationFinished`；MacroPage「保存宏」优先异步，成功后以 canonical.macros 更新步骤基线（未保存离开 savePending 仍同步）；**advanced bind 异步写切片**：`bindMTAsync`/`bindDKSAsync`/`bindTGLAsync`/`bindPairAsync`/`bindMacroAsync` + `advancedBindRequested` 复用同一 worker，`_advanced_bind_work` 处理校验/写入/回读 snapshot；主线程 `_finish_long_op` apply snapshot + `updated` + `operationFinished`，消息与原同步一致；同步 bind* 保留并复用同一 work；AdvancedPage `doApplyBinding` 各分支优先 async（旧后端同步 fallback），冲突/危险确认流程不变，`applyingBinding` 防重入、`operationFinished` 复位；同步 `selectDevice()`/`refresh()`/`applyLight()`/`setKey()`/`resetKey()`/`writeMacro()`/bind* 保留；**perkey RGB 异步写切片**：`setPerkeyManyAsync` + `perkeyManyRequested` 复用同一 worker，新增 QObject-free `_perkey_many_work`（校验→provider write_perkey_many→回读→`_read_state_data` snapshot），主线程 `_finish_long_op`；PerKeyPage `applyKey` 优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `setPerkeyMany()` 保留；**fill/clear 批量异步写**：`fillPerkeyAsync` + `fillPerkeyRequested` 复用同一 worker，QObject-free `_fill_perkey_work`（全部键写入/回读/状态快照），`_finish_long_op` op=fillPerkey；PerKeyPage `fillAll`/`clearAll`（确认弹窗后）优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `fillPerkey()` 保留；**travel/perf 批量异步写**：`travelBatchRequested` + QObject-free `_travel_batch_work`；新增 async slots `applyKeyManyAsync`/`applyActuationAllAsync`/`applyRtAllAsync`/`applyDeadzoneAllAsync`/`applyShaftAsync`/`applyShaftManyAsync`/`setBottomOptimizeAsync`（7 个）；同步 7 槽保留并复用同一 work，命令/回读/文案不变；KeysPage 批量写入/全部应用/轴体/断触优化优先 async（旧后端 fallback），`applyingTravel`/`operationFinished` 复位，UI 结构不变；**完整备份/还原入口调整（v1.116.0→v1.116.1）**：v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因与本地配置重复已删除（fullBackupCard、备份/还原按钮、fullBackupDialog/fullRestoreDialog/fullRestoreConfirmDialog、QML 的 backupAsync/restoreAsync 调用）；本地配置已覆盖新建/保存当前/导入/导出/应用，应用配置底层即 `restore(path)`，导入/导出/应用覆盖完整 dump；后端 `backupAsync(path)`/`restoreAsync(path)` + `backupRequested`/`restoreRequested` 保留给测试/未来，但无 QML 入口；同步 backup/restore 保留；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换。（约 0.3–1s）；n68 observer 经队列信号回主线程。
- **设备锁**：n68 按物理设备生成 Windows named mutex（serial 优先；无 serial 用 path 的 sha1），不同键盘可并行、同一把串行；默认 4s 超时，GUI 进程设 `N68_DEVICE_LOCK_TIMEOUT=1.0`。官方网页驱动/其它 HID 工具不经过该锁，无法自动检测。

## HAL 与多设备（实验性）

- **HAL**：[app/devices/](../app/devices) 统一 discovery / identity / session；生产 registry 目前只有一个 NANO68 adapter，[fake_adapter.py](../app/devices/fake_adapter.py) 供离线测试。`Nano68Adapter.features(path)` 返回真实 features facade（state/lighting/performance/remap/travel/advanced/macros/calibration/backup 共 9 域 provider + catalogs），provider 无状态、session 由 backend 传入。
- **多设备门面**：backend 仍是单 active 门面——`devices`/`activeDeviceId`/`deviceCount`/`selectDevice`/`refreshDevices`；0/1/多台分别渲染首页空状态/单卡/响应式 Flow。不自动选设备、不自动 failover：active 拔出（约 2 次 poll、≤5s）只清空并回首页，用户点卡片重选；选择失败回滚旧 active。
- **身份**：serial 非空时 uid=`serial:<serial>`（换口/重枚举稳定）；无 serial 时 `no-serial:<sha1(lower(path))[:12]>`（path 依赖）。重复 serial 用路径限定 effective uid 隔离 profile/设备名，但冲突出现/消失时身份可能变化，历史共用数据无法拆分时保留并提示。设备名与本地 profile 按 uid 独立。
- **NANO68 家族白名单**（[n68.py](../n68.py)）：基础 NANO68 VID/PID `373B:1064`，固件 1.10（build `Apr  7 2025,18:22:58`）已真机验证；Pro 7 个 PID（0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143）+ Plus 0x1101 **仅实验性白名单**，共用官方 bundle 的 Fire controller 证据、**无真机验证**；Ultra/LL 不在白名单。Pro/Plus 保持可写（9 域 facade 完整开放），**写入前必须备份**；设备卡常驻「实验性」角标，进入配置前有实验性提示（可勾选「不再提示」，按型号记录）。
- **capabilities**：**model-aware 静态声明**（base=`verified-base`、Pro/Plus=`bundle-evidence-experimental`，按 HID path PID 从独立 profile 解析；`DeviceCapabilities.to_qml_dict()` 提供粗键 + 点号细分键；8 键粗契约不变，`capability_source`/`capabilitiesSource` additive），**不是设备上报**；QML 导航/页面据此显隐；第二型号全功能未做——新增型号需先实现 adapter（matches/enumerate/probe/open/features）再补 provider。
- 设计/接口/限制详见 [docs/MULTIDEVICE.md](MULTIDEVICE.md)。

## CanonicalState

- **分段**：`schema`（state/capabilities/canonical 三个 schema tag）、`identity`、`status`、`performance`、`lighting`、`travel`、`perkey`、`layout`、`board`、`catalogs`、`slots`、`limits`、`capabilities`、`extra`，以及 **lazy `macros` 段**（canonical-only，`to_dict` 输出、`to_qml` 不输出）：`[{number, steps:[{down,key,keyName,token,delay}]}]`。backend `readMacros/readMacrosQuiet` 成功后写入 canonical 并 emit updated，失败清空；`writeMacro/clearMacro` 用已校验回读刷新，`bindMacro` 不额外读；MacroPage 优先 `canonical.macros`，读取时仍触发真实设备读、返回列表仅作旧/延迟兜底；state provider 不读宏（正常状态读不付宏区成本）。
- **投影**：`to_qml()` 产生与旧扁平 dev map 键集/值/顺序一致的投影（仅供 backend 内部兼容/测试）；`to_dict()` 提供 nested 视图，经 `canonicalState` Property 给 QML；状态读取顺序是协议契约，由 golden 等价测试固定。
- **limits**：`keys=68`（layout 键数）、`matrixKeys=128`（校准矩阵索引空间，与 keys 不同、勿混用）、`macroSlots=10`、`macroBytes=0x400`、`layers=4`；`slots` 为 mt/dks/tgl 占用；灯效语义数组 `mainForcedFullColor=[1,5]`、`mainNoSpeed=[2,3]`、`sideSpectrum=[1]`、`sideUsesSpeed=[0,1,3]`、`sideUsesColor=[0,2,3]`，另有模式数/off 索引/侧灯模式数。
- **QML 使用**：页面从 canonical 读取 layout/board/limits/slots/catalogs/lighting/status/capabilities 与 `macros`；宏槽数取 `limits.macroSlots`、校准深度取 `limits.matrixKeys`、灯效语义取 `limits.lighting`；缺数据时回退 NANO68 常量。QML 行为测试含 Remap/Advanced 重进 reset（layer=0 / tabIndex=0），文档守卫检查 8 文档版本/测试数/链接；都在 [tests/run_tests.py](../tests/run_tests.py)。

## 测试与验证

```bat
python tests/run_tests.py          :: 450 项离线 check（无需设备）
python tests/i18n_check.py         :: 17 项 i18n 检查
python tests/visual_check.py       :: 44 图 / 14 组亮暗对结构检查（需已有截图）
python -m app --selftest           :: 单真机只读自检（截图到 docs/ui-main.png）；需设备
python -m app --shots              :: 浅色 14 页截图到 docs/ui-*.png；需设备
python -m app --shots-dark         :: 暗色 14 页截图（*-dark.png）；需设备
python tools/build_i18n.py         :: 重建 .ts/.qm（--extract / --compile 可分开）
python tools/real_device_guard.py   :: 只读真机状态守卫（默认要求高级槽位全 0、不写设备）
```

- 当前结果：run_tests **450 PASS**（本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished））；i18n_check **17 PASS**；visual_check **44 图/14 对 PASS**；单真机 selftest **0 QML warning**；`--shots` / `--shots-dark` 各 14 页 **0 warning**。另新增 async failure busy 回归（5 个写接口非法参数→worker 失败、busy 释放、无 long-op 残留）。**首次配置页加载遮罩已修复（两处来源）**：async read 完成前 immediate 清 busy 再发完成信号（回归 `async device switch clears busy before completion signal` 通过）；高级键首开 orphanReport 只读检查通过 `_quiet_io` 静默，不再触发「正在与设备通讯」遮罩（仍正常读 HID/失败返回，无新增测试数）。
- 测试性质：自定义 check（不是 pytest）；覆盖离线协议/后端逻辑、HAL/多设备/锁/UID/选择、CanonicalState golden（含 lazy macros 投影）、QML 静态守卫与 fake harness（含 Remap/Advanced 重进 reset）、async bridge contract（select/refresh/applyLightAsync/setKeyAsync/resetKeyAsync/writeMacroAsync/bind*Async/setPerkeyManyAsync/fillPerkeyAsync/travel 7 个 *Async/backupAsync/restoreAsync）、8 文档版本/链接守卫；QML 行为覆盖仍有限。visual 是结构 smoke（尺寸/非空白/亮暗差异），不是像素级 golden。
- 设备锁有同线程重入、跨进程争用超时、子进程退出后可获取 3 项离线回归；async 自动化覆盖限于 fake harness，真机端到端未验证。多设备仅单真机 + fake/patched 验证，双设备时序未验证。

## 已知限制

- 仅 Windows；协议基于固件 1.10，其它固件字段可能不同；无固件升级功能（bootloader 刷写不提供）。
- 大部分配置写已异步化（灯效/改键/宏/高级键/逐键 RGB/fill-clear/行程性能批量；后端 backup/restore async 保留但无 QML 入口）；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换；完整 dump 的导入/导出/应用由本地配置覆盖（应用即 restore(path)）。**首次配置页加载遮罩残留已修复（两处来源）**：async read 完成前 immediate 清 busy（长写保留最短 busy 动画；回归测试覆盖）；高级键首开 orphanReport 只读检查已静默（`_quiet_io`，不触发全局遮罩；仍正常读/失败返回）。
- 无设备侧多配置档（固件不支持），配置档用本地 JSON 文件模拟；校准数据固件不可读/不可备份，误校准只能重校；恢复出厂会清空配置并可能清除校准。2026-11-29 经用户明确同意并辅助完成一次完整校准：UI 所有键变绿、保存成功，保存后背光/实时上报恢复正常；校准后 `cal status --seconds 30` 采样 14 个键（A/D/F/S/Q/W/Z/I/L/O/U/1/ENTER/SCOLON）全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；随后关闭 GUI 跑 `--selftest` 成功、0 QML warning。用户随后发现并手动删除了旧基线中残留的 MT A/B 绑定（旧 `nano68-write-rollback-base.json` 的 MT 块本身非零，属更早真机测试残留、非新设置；已核对 `BASELINE-FACTORY`/`FULL-BACKUP7` 及 `FULL-BACKUP6`/`FACTORY before` 的 MT 块均为全 0，故该 MT A/B 是后续真机测试残留，不是用户配置。）；删除后 MT/DKS/TGL used 全 0、orphanReport 空、keymap advanced types 0、无失败，校准状态不受影响；新整机 dump 已保存到本地 `backups/BASELINE-CURRENT-20261129.json`（本地材料、不入库），当前整机指纹为 **5f43e0c7…9db65**；亮度 60、固件 1.10、实时上报关闭。旧 `8091c5c8…b50b7c` 是删除残留 MT 前状态（含残留 MT），仅作历史/对照，不再是当前基线。校准数据不在 dump，指纹变化来自删除残留 MT，不是校准。校准数据仍不可读取/备份/枚举；14 键采样不等于逐键证明所有键，但用户确认所有键完成且保存成功；完整校准只在本机 base NANO68 完成，不代表 Pro/Plus 或双设备。
- 跨进程锁只覆盖 LibreLions CLI/GUI；官方网页驱动/其它 HID 工具可抢占同一把键盘；多设备 GUI 单 active、不自动选/不 failover；重复 serial 的身份在冲突出现/消失时可能变化。
- Pro/Plus 仅实验性白名单且可写，无真机验证，写入前必须备份；Ultra/LL 不支持；第二型号全功能未做；capabilities 为 model-aware 静态声明非设备上报。
- i18n 仅 zh_CN/en_US；切换语言保存后自动重启（不现场 retranslate、不保留当前页，失败保留手动重启提示）；Nuitka 打包版切换语言自动重启修复分两步：v1.116.2 加 `_is_frozen_runtime()` 识别 sys.frozen / `__compiled__`；v1.116.3 修复 Nuitka 打包分支 `QProcess.startDetached` 返回 False，改用 `subprocess.Popen([sys.executable], cwd=exe 目录, creationflags=DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP, stdin/stdout/stderr=DEVNULL)` 并记录 pid/program/cwd；源码运行仍走 QProcess。v1.116.3 的 `subprocess.Popen([sys.executable])` 在 Nuitka 下仍可能 FileNotFoundError WinError 2（sys.executable 不一定是用户双击的 LibreLions.exe）；v1.0.1 新增 `_restart_executable()`：Windows 优先 `GetModuleFileNameW(None)` 取当前真实 exe，回退 `QCoreApplication.applicationFilePath()` → `sys.argv[0]` → `sys.executable`；Popen 使用真实 exe，workdir=其目录，启动日志记录 restart executable 与 restart target program/cwd。第二实例原生 MessageBoxW 提示保留。CLI/后端日志等非主 UI 文案仍中文。
- 打包：Nuitka 4.4 standalone + portable zip 已验证；Inno Setup 6.7.3 安装包已验证（当前用户/所有用户模式、静默安装/卸载、卸载运行检测、删除 `%LOCALAPPDATA%\LibreLions` 配置询问默认保留、按钮布局）。安装向导仅简体中文 + English（中文语言文件 `packaging/ChineseSimplified.isl`，维护者 Zhenghan Yang/Kira；自定义卸载消息已双语化）；Setup.exe 用 Inno 默认安装图标，向导右上角小图/控制面板卸载项/软件本体/任务栏/标题栏用狮子；安装用 Inno CloseApplications（不再用 AppMutex 重复弹窗），卸载器用共享命名互斥量并在运行时提示 Abort/Retry/Ignore、静默卸载运行中会阻止。发布状态：GitHub 仓库已创建并公开 https://github.com/wmrasw/LibreLions（默认分支 main，已推送 v1.0.1 tag）；CI `.github/workflows/ci.yml` 在 main push/PR 运行语法检查、450 离线检查、i18n、visual（当前通过）；CD `.github/workflows/release.yml` 仅 `v*` tag 触发，Windows runner 构建 Nuitka/portable/Inno installer 并创建 **DRAFT** GitHub Release；安装包仍未签名；正式发布/自动更新仍未做。
- 日志只写本地、不上传；官方网页驱动不参与设备锁；Windows 下第二实例用原生 MessageBoxW 提示「LibreLions 已经在运行 / 请先关闭现有窗口」，打包版无控制台也可见，源码运行同样生效。
- 视觉检查非像素 golden；QML 行为自动化覆盖有限；无第二把真机（Pro/Plus 也无真机）。
- 设备当前为 2026-11-27 经授权恢复出厂后的默认配置；**未获明确同意不要 restore 旧备份**。2026-11-29 经用户明确同意并辅助完成一次完整校准：UI 所有键变绿、保存成功，保存后背光/实时上报恢复正常；校准后 `cal status --seconds 30` 采样 14 个键（A/D/F/S/Q/W/Z/I/L/O/U/1/ENTER/SCOLON）全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；随后关闭 GUI 跑 `--selftest` 成功、0 QML warning。用户随后发现并手动删除了旧基线中残留的 MT A/B 绑定（旧 `nano68-write-rollback-base.json` 的 MT 块本身非零，属更早真机测试残留、非新设置；已核对 `BASELINE-FACTORY`/`FULL-BACKUP7` 及 `FULL-BACKUP6`/`FACTORY before` 的 MT 块均为全 0，故该 MT A/B 是后续真机测试残留，不是用户配置。）；删除后 MT/DKS/TGL used 全 0、orphanReport 空、keymap advanced types 0、无失败，校准状态不受影响；新整机 dump 已保存到本地 `backups/BASELINE-CURRENT-20261129.json`（本地材料、不入库），当前整机指纹为 **5f43e0c7…9db65**；亮度 60、固件 1.10、实时上报关闭。旧 `8091c5c8…b50b7c` 是删除残留 MT 前状态（含残留 MT），仅作历史/对照，不再是当前基线。校准数据不在 dump，指纹变化来自删除残留 MT，不是校准。校准数据仍不可读取/备份/枚举；14 键采样不等于逐键证明所有键，但用户确认所有键完成且保存成功；完整校准只在本机 base NANO68 完成，不代表 Pro/Plus 或双设备。此前已由用户完成重启/拔插持久性验证（通过），配置在断电/重连后保持。**只读真机状态守卫** `python tools/real_device_guard.py`（119 行）：打开设备→只读 dump→校验 baseline/指纹、MT/DKS/TGL used、orphan、monitor/calibrating；默认要求高级槽位全 0、不写设备，可 `--baseline`/`--expect-fingerprint`/`--allow-advanced-slots`；刚运行 PASS（当前基线 `5f43e0c7…9db65`、MT/DKS/TGL 0、orphan 0、monitor off）。详见 [HANDOFF.md](HANDOFF.md) 的设备状态章节。

## 许可证

- 代码：[LICENSE](../LICENSE) **Apache License 2.0**；文档：[docs/LICENSE-CC-BY-4.0.txt](LICENSE-CC-BY-4.0.txt) **CC BY 4.0**；第三方组件：[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) / [licenses/](../licenses)。
- PySide6/Qt 为 LGPLv3：PySide6/shiboken6 提供 LGPL-3.0 / GPL-2.0 / GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 **LGPL-3.0 动态链接**，不使用 GPL-only 模块；若将来二进制分发，需保持可替换的 Qt/PySide6 库并携带 LGPL 文本；当前 Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包已构建验证，但安装包未签名；GitHub 仓库已公开、CI/CD 已配置（CI 通过；CD 仅 tag 触发且 DRAFT Release），正式发布/自动更新仍未做。
- 应用内关于页提供许可声明与「开源许可声明」窗口（Qt/PySide6 合规提示 + LGPL/GPL 全文）；本项目为非官方工具，与 Madlions（美加狮）无关联。
