# LibreLions / NANO68 项目审计（v1.0.1）

- 审计日期：2026-11-29；审计基线：**v1.0.1**。本轮修复 Nuitka 打包版切换语言自动重启失败（v1.116.2 `_is_frozen_runtime()`；v1.116.3 Popen；v1.0.1 `_restart_executable()` 用 GetModuleFileNameW/applicationFilePath/argv0 解析真实 exe，Popen 用真实 exe + workdir=其目录，启动日志记录 restart executable/target program/cwd，源码仍走 QProcess）；第二实例保持原生 MessageBoxW 提示；450 + 17 + visual 44/14 全 PASS。Nuitka standalone/portable + Inno Setup 6.7.3 安装包已验证；安装包未签名；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.1 tag）；CI `.github/workflows/ci.yml` 在 main push/PR 运行语法、450 检查、i18n、visual（当前通过）；CD `.github/workflows/release.yml` 仅 v* tag 构建并创建 DRAFT Release；安装包未签名；正式发布/自动更新仍未做。
- 审计对象：MADLIONS NANO68，VID:PID `373B:1064`，固件 1.10（build `Apr  7 2025,18:22:58`，真机验证）。
- 设备与安全基线：2026-11-27 经用户明确授权执行恢复出厂（0xEE）后，设备为**出厂默认状态**；新基准 `backups/BASELINE-FACTORY.json`（时间戳副本 `BASELINE-FACTORY-20261127.json` / `FULL-BACKUP7-20261127-202903.json`；本地材料、不入库），配置指纹 `e548b78f…1eb08f`，两次独立 dump 逐块一致，MT/TGL/DKS 孤儿槽位 0；2026-11-29 用户发现并手动删除后续真机测试残留的 MT A/B（已核对 `BASELINE-FACTORY`/`FULL-BACKUP7` 及 `FULL-BACKUP6`/`FACTORY before` 的 MT 块均为全 0，故非用户配置）；删除后 MT/DKS/TGL used 全 0、orphanReport 空、keymap advanced types 0，当前基准 `backups/BASELINE-CURRENT-20261129.json`、指纹 `5f43e0c7…9db65`；旧 8091 基线含该残留 MT，仅作历史/对照。只读真机状态守卫 `python tools/real_device_guard.py` 已 PASS：当前基线 `5f43e0c7…9db65`、MT/DKS/TGL used 0、orphan 0、monitor off；默认要求高级槽位全 0、不写设备。此前已由用户完成重启/拔插持久性验证（通过），配置在断电/重连后保持。校准数据固件不可读/不可备份；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68，采样 14 键全部 calibrated，随后 selftest 0 QML warning）；**未经用户明确同意不要 restore 旧备份**。完整备份/基线/风险见 [HANDOFF.md](HANDOFF.md)「当前设备状态与安全警告」§3。
- 文档定位：本文只描述**当前状态**，不是逐版本 changelog；已修复问题不再保留历史段落，也不引用已下线的历史文档。架构见 [PROJECT.md](PROJECT.md)，使用/协议见 [README.md](../README.md)，多设备/HAL 见 [docs/MULTIDEVICE.md](MULTIDEVICE.md)。

## 1. 审计范围与方法

**范围**：驱动与 CLI [n68.py](../n68.py)；GUI 入口/后端 [app/main.py](../app/main.py)、[app/backend.py](../app/backend.py)；HAL/功能抽象 [app/devices/](../app/devices)；QML [app/qml/](../app/qml)（24 个文件）；测试、文档与发布工程化。不审固件内部（本工具不提供固件升级）。

**方法**：

1. **静态**：逐文件核对数据流 `QML → backend → feature provider / adapter → n68`、写路径（回读/回滚）、设备身份与锁、CanonicalState/limits 契约、QML canonical-only 边界。
2. **动态（本机复跑）**：`python tests/run_tests.py` → **450 PASS**（0 FAIL/0 SKIP）；`python tests/i18n_check.py` → **17 PASS**；`python tests/visual_check.py` → **44 图/14 组亮暗对 PASS**。
3. **真机**：最近一次单真机 `python -m app --selftest` **0 QML warning**；`--shots` / `--shots-dark` 各 **14 页 0 warning**。真机写入/恢复/校验的历史结论来自设备基线记录，本轮审计不写设备。
4. **对比（仅定位参考，不移植代码）**：官方 WebHID 驱动 bundle 的公开字符串/逆向记录；VIA/Vial、Wootility、Keychron Launcher、libhmk/ReConf 等公开功能说明。

**判定不变量**（审计标准）：

1. 写入前读旧值、写入后回读校验；失败有明确提示。
2. 协议字段范围校验；超限拒绝，不静默截断。
3. 危险/不可逆操作必须确认；冲突写入说明会覆盖什么。
4. UI 与设备实际状态一致；换页/换键不沿用未保存旧表单。
5. 备份/恢复失败不得把设备留在半写入状态，至少有 pre-restore 快照与回滚。
6. 同一物理键盘同一时间只允许一个写入者（跨进程锁；官方网页驱动不参与，见 P2）。

## 2. 当前规模与验证

| 项目 | 当前值 |
|---|---|
| [n68.py](../n68.py) | 3156 行，仅 Python 标准库（ctypes Win32 HID）；29 个 CLI 子命令、CMD 表 27 项；NANO68 家族白名单；按物理设备跨进程锁 |
| [app/backend.py](../app/backend.py) | 5843 行；Backend 119 @Slot / 35 Signal / 13 @Property + 内部 `_HidOpWorker` 2 @Slot / 2 Signal；canonicalState/capabilitiesSource Property；直接 n68 引用 31 行→14 行（实际调用 27→8） |
| [app/devices/](../app/devices) | HAL + features 4554 行（features/nano68 2687：api 717、catalogs 483、providers 1942、local_store 97）；adapter 暴露 family_metadata/device_uid 等平台边界 |
| [app/qml/](../app/qml) | 24 个 `.qml`，11999 行（Main 994 + 11 页 8176 + 12 组件 2809；另有 2 个 qmldir 20 行）；10 个配置页面 + Main + DeviceLanding canonical-only |
| [app/main.py](../app/main.py) | 404 行：单实例锁、QTranslator/语言切换自动重启（Nuitka 分支 QProcess→Popen）、`--selftest`/`--shots`/`--shots-dark`、teardown_qml |
| 测试 | [tests/run_tests.py](../tests/run_tests.py) 6100 行/450 项；[tests/i18n_check.py](../tests/i18n_check.py) 157 行/17 项；[tests/visual_check.py](../tests/visual_check.py) 186 行/44 图/14 对 |
| i18n | zh_CN/en_US；[app/i18n.py](../app/i18n.py) 431 行；TS 4558 行/814 条 0 unfinished；QM 99244 字节 |
| GUI/设备 | PySide6 6.11+（本机 6.12）+ PyHuskarUI 0.7；仅 Windows；基础 NANO68 `373B:1064`/固件 1.10 单真机，Pro/Plus 无真机 |

本次动态验证结果：450 项离线 check 全 PASS（0 FAIL/0 SKIP；本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished））；17 项 i18n 全 PASS；visual 44 图/14 组亮暗对全 PASS；单真机 selftest 与浅/暗截图均 0 QML warning。**2026-11-29 单真机 async 矩阵**：基础 NANO68 上完成同值 async 矩阵与 10 项真实写+回滚矩阵（非空宏保存/读回、改键/读回、MT 绑定/读回、行程改键/读回、fillPerkey/读回、bottomOptimize 翻转、backupAsync、restoreAsync、非法亮度失败、坏备份失败）；每项后恢复基线并校验，当时指纹 8091c5c8…b7c（清理残留 MT 前；删除后当前 5f43e0c7…9db65，MT/DKS/TGL 全 0、无 orphan），设备确认回到原状态；不含 Pro/Plus、双设备。另做校准只读/监控生命周期：cal status 无按键无 reports；startCalMonitor 两次 + stop 后 monitor 关闭、指纹不变；随后经用户明确同意完成**完整校准**（UI 全绿/保存成功/背光恢复；cal status --seconds 30 采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；关闭 GUI 后 selftest 0 QML warning；当时指纹 8091c5c8…b50b7c（清理残留 MT 前；删除后当前 5f43e0c7…9db65））。校准仅本机 base NANO68，不代表 Pro/Plus/双设备；校准数据不可读取/备份/枚举。**注意**：测试是自定义 check 脚本而不是 pytest，无覆盖率统计；visual 是结构 smoke 而非像素 golden（见 §6）。本轮另新增 async read busy 回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False），总检查 450（含 async failure busy 回归：setKey/writeMacro/bindMT/setPerkeyMany/fillPerkey 非法参数→worker 失败、busy 释放、无 long-op 残留）；高级键首开 orphanReport 只读检查已通过 `_quiet_io` 静默（不触发全局遮罩，仍正常读/失败返回，无新增测试数）。

## 3. 验证通过的事实

### 3.1 数据安全与写路径

- **写入回读**：setKey/setKeyMany/applyKey/applyLight/applyPerf/bind*/macro/perkey/restore-all 等写操作均先读后写、写入后回读校验，失败报错；CLI 写命令默认 dry-run。
- **高级键事务化**：MT/DKS/TGL/PAIR 写入失败自动回滚旧 keymap/槽位/travel；回滚失败自动清理无引用孤儿槽位；提供 `orphan_slots()`/`clean-orphans`/`orphanReport()`/`cleanOrphanSlots()`。
- **备份/恢复**：restore 前保存 pre-restore 快照（保留最近 10 份），校验 VID/PID/家族，整盘回读，失败自动写回快照并再校验；恢复出厂先自动备份、GUI 两步确认。
- **并发保护**：GUI 单实例 QLockFile；第二实例在 Windows 下用原生 MessageBoxW 提示「LibreLions 已经在运行 / 请先关闭现有窗口」，打包无控制台也可见，源码运行同样生效。CLI/GUI 按物理设备的 Windows named mutex（serial 优先，无 serial 用 path hash；GUI 1.0s / CLI 4s，崩溃自动释放）。
- **危险操作**：危险 FN「长按恢复出厂」token 默认被后端拒绝，QML 只有显式确认才放行；弹窗先关闭再执行写入；忙碌遮罩覆盖整个窗口。

### 3.2 架构与 QML 契约

- **CanonicalState 完整投影**：`identity / status / performance / lighting / travel / perkey / layout / board / catalogs / slots / limits / capabilities / extra`；`to_qml()` 与旧扁平投影键集/值/顺序等价（golden 测试固定），`to_dict()` 经 `canonicalState` Property 给 QML。**lazy `macros` 段**（canonical-only，`to_dict` 输出、`to_qml` 不输出）已加入：backend readMacros/readMacrosQuiet 成功后写入 canonical 并 emit updated，失败清空；writeMacro/clearMacro 用已校验回读刷新，bindMacro 不额外读；MacroPage 优先 canonical.macros，读取时仍触发真实设备读，返回列表仅兜底；state provider 不读宏。
- **limits 数据驱动**：keys=68、matrixKeys=128、macroSlots=10、macroBytes=0x400、层数 4；灯效语义数组 `mainForcedFullColor=[1,5]`、`mainNoSpeed=[2,3]`、`sideSpectrum=[1]`、`sideUsesSpeed=[0,1,3]`、`sideUsesColor=[0,2,3]`；QML 的层名/槽数/矩阵/灯效语义/滑杆范围已去硬编码。
- **QML canonical-only**：10 个配置页面（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config）+ [Main.qml](../app/qml/Main.qml) + [DeviceLanding.qml](../app/qml/components/DeviceLanding.qml) 只消费 `backend.canonicalState`；无 `property var dev` / `window.dev` / `backend.current()` 消费；静态守卫 `QML bridge has no flat dev consumer`；canonical 缺失时只回退 NANO68 常量。
- **backend.current()** 扁平接口保留，但只供 backend 测试/CLI，不是 QML 契约；backend 直接 n68 引用已由 **31 行→14 行（实际调用 27→8）**：身份/卡片元数据走 Nano68Adapter（default_name/family_metadata/family_pids/device_uid/legacy_device_uid），本地 dump/pre-restore 走 features/nano68/local_store.py；剩余 seam：无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退。
- **async read 切片**：backend 新增 `deviceSwitchFinished`/`refreshFinished` 信号与 `selectDeviceAsync(str)`/`refreshAsync()`，复用 `_HidOpWorker` 单 QThread（worker 仅调用 QObject-free `_read_state_data(path)`，主线程 `_apply_read_state`/`_set_active_path`/信号）；DeviceLanding 卡片点击优先 async（旧后端同步 fallback，ok 才进入），Main/Lighting/Performance 刷新按钮优先 `refreshAsync`（旧后端 fallback）；同步 `selectDevice()`/`refresh()` 保留；这是第一段异步读。**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。
- **lighting 异步写切片**：`applyLightAsync` + `applyLightRequested` 信号复用同一 worker，新增 QObject-free `_apply_light_work`（校验→provider apply_lighting→回读→`_read_state_data` snapshot），主线程 `_finish_long_op` 应用并 emit `operationFinished`；LightingPage 直接「应用灯效」优先 `applyLightAsync`，完成信号后清 dirty；未保存离开的 `savePending()` 仍用同步 `applyLight`；旧后端 fallback；同步 `applyLight()` 保留内部/CLI。**其他普通写仍未异步化**，启动 initial refresh、backup/restore 仍同步。
- **remap 异步写切片**：`setKeyAsync`/`resetKeyAsync` + `remapRequested` 复用同一 worker，新增 QObject-free `_remap_work`（校验→provider write_key/reset_key→回读→`_read_state_data` snapshot），主线程 `_finish_long_op` 应用 + `updated` + `operationFinished`；RemapPage 应用改键/危险确认/恢复默认键值优先 async（旧后端 fallback 同步）；同步 `setKey()`/`resetKey()` 保留。
- **macro 异步写切片**：`writeMacroAsync` + `macroWriteRequested` 复用同一 worker，新增 QObject-free `_write_macro_work`（读宏区→合并→写→回读校验→canonical macros），主线程 `_finish_long_op` 更新 canonical macros + `operationFinished`；MacroPage「保存宏」优先 async，成功后以 canonical.macros 更新步骤基线；未保存离开 savePending 仍同步 `writeMacro`；旧后端 fallback；同步 `writeMacro()` 保留。
- **advanced bind 异步写切片**：`bindMTAsync`/`bindDKSAsync`/`bindTGLAsync`/`bindPairAsync`/`bindMacroAsync` + `advancedBindRequested` 复用同一 worker，`_advanced_bind_work` 处理校验/写入/回读 snapshot；主线程 `_finish_long_op` apply snapshot + `updated` + `operationFinished`，消息与原同步一致；同步 bind* 保留并复用同一 work；AdvancedPage `doApplyBinding` 各分支优先 async（旧后端同步 fallback），冲突/危险确认流程不变，`applyingBinding` 防重入、`operationFinished` 复位。
- **perkey RGB 异步写切片**：`setPerkeyManyAsync` + `perkeyManyRequested` 复用同一 worker，新增 QObject-free `_perkey_many_work`（校验→provider write_perkey_many→回读→`_read_state_data` snapshot），主线程 `_finish_long_op`；PerKeyPage `applyKey` 优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `setPerkeyMany()` 保留。
- **fill/clear 批量异步写**：`fillPerkeyAsync` + `fillPerkeyRequested` 复用同一 worker，QObject-free `_fill_perkey_work`（全部键写入/回读/状态快照），`_finish_long_op` op=fillPerkey；PerKeyPage `fillAll`/`clearAll`（确认弹窗后）优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `fillPerkey()` 保留。
- **travel/perf 批量异步写**：`travelBatchRequested` + QObject-free `_travel_batch_work`；新增 async slots `applyKeyManyAsync`/`applyActuationAllAsync`/`applyRtAllAsync`/`applyDeadzoneAllAsync`/`applyShaftAsync`/`applyShaftManyAsync`/`setBottomOptimizeAsync`（7 个）；同步 7 槽保留并复用同一 work，命令/回读/文案不变；KeysPage 批量写入/全部应用/轴体/断触优化优先 async（旧后端 fallback），`applyingTravel`/`operationFinished` 复位，UI 结构不变。
- **完整备份/还原入口调整（v1.116.0→v1.116.1）**：v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因与本地配置重复已删除（fullBackupCard、按钮、3 个 dialog、QML 的 backupAsync/restoreAsync 调用）；本地配置已覆盖新建/保存当前/导入/导出/应用，应用配置底层即 restore(path)，覆盖完整 dump；后端 backupAsync/restoreAsync + worker 保留给测试/未来，但无 QML 入口；
- **HAL**：`app/devices/` 统一 discovery/identity/session；NANO68 9 域功能在 features providers；`adapter.features()` 返回真实 facade；多设备首页/profile/lock 语义可用（实验性，见 §7）。

### 3.3 UI 与产品功能

- 设备信息、4 层改键、主灯/箱灯/逐键 RGB、行程/RT/死区、性能/防抖、MT/DKS/TGL/RS/OKS/SOCD、M1-M10 宏、校准页、恢复出厂、本地配置档（命名保存/应用/重命名/删除/导入导出）均可用。
- i18n zh_CN/en_US（保存后自动重启到主页生效）；亮/暗主题；灯效/宏未保存保护；统一 LModal 弹窗与忙碌遮罩；关于页/开源许可声明（LGPL 合规）；日志只写 `%LOCALAPPDATA%\LibreLions\logs`，不上传。
- `--shots`/`--shots-dark` 共 14 页（设备选择 + 9 配置页 + 键盘测试 + 设置/关于/许可），界面截图见 [docs/](.)。

## 4. 项目定位与横向对比（精简）

**定位**：NANO68 专用、完全离线、开源可审计（代码 Apache-2.0，文档 CC BY 4.0）的本地配置工具；CLI [n68.py](../n68.py) + GUI（PySide6/QML）。优势是 CLI 可脚本化、离线测试、全量备份/回滚、协议文档完整、DKS 掩码可定制、本地配置档；短板是不通用（仅 NANO68 家族）、无固件升级、仅 Windows、工程化未完成（已有 Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包，但安装包未签名；GitHub 仓库已公开、CI 通过，CD 仅 tag 触发 DRAFT Release，正式发布/自动更新仍未做）。

| 对比对象 | 其定位 | 与本项目的主要差异 |
|---|---|---|
| 官方 WebHID 驱动 | 浏览器免安装、多平台、含固件升级；配置档存浏览器侧 | 日常配置能力已覆盖；本项目无固件升级/多平台/官方支持，优势是离线、CLI、备份、协议文档 |
| VIA / Vial（QMK） | 通用改键/多层/宏/灯效，依赖 QMK 固件 | 磁轴 RT/校准不在 QMK 主线；本项目面向 NANO68 专有协议，不能移植到 QMK |
| Wootility（Wooting） | 官方闭源，逐键行程/RT/Tachyon、校准、配置档、固件升级、Win/Mac/Linux | 本项目磁轴编辑覆盖类似，但无固件升级/跨平台/官方支持 |
| Keychron Launcher / 国产 HE 官方 WebHID | 官方闭源配置工具，功能接近 | 本项目开源可审计、CLI/离线测试/备份更强，但功能广度与平台覆盖弱 |
| libhmk/ReConf 等开源 HE 工具 | 开源磁轴配置/DKS/DFU | 本项目补充 NANO68 专用协议文档、离线测试、备份安全；不提供 DFU/固件刷写 |

## 5. 当前问题与风险

### P1（优先处理，影响正确性/扩展性）

1. **backend 边界部分完成（继续收尾）**：直接引用已由 31 行→14 行（实际调用 27→8）；identity/卡片元数据/本地 dump/pre-restore 已迁 adapter/local_store；剩余 seam 为无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退；HAL 已统一 discovery/identity/session，但 legacy 路径/旧 shim 与 provider 路径并存，第二型号仍需改 backend。
2. **CanonicalState macros 已入 canonical（本轮完成）**：lazy 段随 readMacros/readMacrosQuiet 刷新、写/清用已校验回读；state provider 不读宏（正常状态读不付宏区成本）。
3. **capabilities 为 model-aware 静态声明**：base=`verified-base`、Pro/Plus=`bundle-evidence-experimental`，按 HID path PID 从独立 profile 解析；`capabilitiesSource` additive；**仍非设备上报**，为未来型号误开 QML 门控的风险仍在，靠 feature 守卫与缺失回退粗根缓解。
4. **I/O 异步部分完成（读路径 + lighting/remap/macro/advanced 写切片）**：selectDeviceAsync/refreshAsync（读）、applyLightAsync（灯效写）、setKeyAsync/resetKeyAsync（改键/恢复默认写）、writeMacroAsync（宏保存写）、bind*Async（高级键五类绑定写）、setPerkeyManyAsync（逐键 RGB 写）、fillPerkeyAsync（fill/clear 批量写）、travel/perf 7 个 apply*Async（行程/性能批量写）已后台化；后端 backupAsync/restoreAsync 保留但无 QML 入口；**仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换**；长操作只有阶段文案、不可取消。
5. **测试/真机覆盖缺口**：QML 行为自动化有限、无故障注入、无第二真机/Pro/Plus 真机（详见 §6/§7/§8）；这些是「未验证」而非「已知损坏」。

### P2（明确限制/设计取舍，影响体验或发布）

- **多设备**：GUI 单 active、不自动选/不 failover；重复 serial 用路径限定身份，但冲突出现/消失时身份会变，历史共用数据无法拆分；无 serial 设备换口会换 uid/锁。
- **锁边界**：按设备锁只覆盖 LibreLions CLI/GUI；官方网页驱动/其它 HID 工具不参与，同一键盘并发仍可能被抢占。
- **平台/i18n**：仅 Windows；仅 zh_CN/en_US，切换语言保存后自动重启到主页；Nuitka 打包版切换语言自动重启已修：`_is_frozen_runtime()` 识别 sys.frozen / globals().__compiled__；v1.116.3 打包分支由 QProcess.startDetached 改为 subprocess.Popen；v1.116.3 的 `subprocess.Popen([sys.executable])` 在 Nuitka 下仍可能 FileNotFoundError WinError 2（sys.executable 不一定是用户双击的 LibreLions.exe）；v1.0.1 新增 `_restart_executable()`：Windows 优先 `GetModuleFileNameW(None)` 取当前真实 exe，回退 `QCoreApplication.applicationFilePath()` → `sys.argv[0]` → `sys.executable`；Popen 使用真实 exe，workdir=其目录，启动日志记录 restart executable 与 restart target program/cwd。源码仍走 QProcess。CLI/后端日志/许可兜底等非主 UI 文案仍中文；英文截图未入 docs。
- **固件能力**：无固件升级/bootloader 刷写；无设备侧多配置档（固件不支持）；校准数据不可读/不可备份，恢复出厂可能再次清除校准；2026-11-29 本机 base NANO68 已完成一次完整校准（采样 14 键全部 calibrated；Pro/Plus/双设备未验证）。
- **产品化/诊断**：Inno Setup 6.7.3 安装包已验证：当前用户/所有用户模式、静默安装/卸载、卸载运行检测、删除 `%LOCALAPPDATA%\LibreLions` 配置询问（默认保留）、按钮布局；向导仅简体中文 + English（中文语言文件 `packaging/ChineseSimplified.isl`，维护者 Zhenghan Yang/Kira；自定义卸载消息双语化）；Setup.exe 用 Inno 默认安装图标，向导右上角小图/控制面板卸载项/软件本体/任务栏/标题栏用狮子；安装用 Inno CloseApplications（不再用 AppMutex 重复弹窗），卸载器用共享命名互斥量并在运行中提示 Abort/Retry/Ignore、静默卸载运行中会阻止。Nuitka 4.4 + Python 3.14 + PySide6 6.12 standalone + portable zip 已验证。GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.1 tag）；CI `.github/workflows/ci.yml` 在 main push/PR 运行语法、450 检查、i18n、visual（当前通过）；CD `.github/workflows/release.yml` 仅 v* tag 构建并创建 DRAFT Release；安装包未签名；正式发布/自动更新仍未做。无 clean-machine 安装验证；日志只能打开文件夹，无诊断导出。

### P3（低风险/收尾；文档漂移已在本轮解决）

- **文档漂移：本轮已重写解决**。AUDIT/ROADMAP 改为只描述当前状态，删除旧版逐版本章节、旧测试数/旧行数与已修复问题段落，不再引用已下线的历史文档；README/PROJECT/HANDOFF/MULTIDEVICE 本轮同步重写。建议加自动守卫防再次漂移（ROADMAP P1-6）。
- **协议未知项**：func[11]/func[13] 在本机型无可见效果；calibraCntMax 单位未解（不影响使用）；0xA8 开始校准未捕获应答、0xA9 结束应答含义部分未定；0xAA GetCalibration 固件未实现；AppDefine 字段未逐项解析；配置档 1 区域全 0。当前不写入/不影响功能。
- **功能缺口（非阻塞）**：组合键改键、按键搜索、层复制/清空、配置档按应用自动切换、宏/键盘测试页增强、英文截图。
- **代码卫生**：n68.py 单文件承担协议/CLI/存储/锁（3156 行）；backend 5843 行仍含旧 shim/编排；无 lint/类型检查/CI；[SettingsPage.qml](../app/qml/pages/SettingsPage.qml) 的 `githubUrl` 硬编码待确认。

## 6. 测试覆盖不足

现状：450 + 17 + 44/14 全通过，但都由自定义 check 脚本运行（不是 pytest），也没有覆盖率统计；重心在离线协议/后端逻辑/纯函数/golden，不覆盖真实 GUI 交互与真机异常时序。

- **QML 行为**：只有 1 个 offscreen fake harness（导航/能力门控/发布弹窗/设置控件存在性）+ 1 个静态守卫 `QML bridge has no flat dev consumer`；无页面切换、弹窗按钮、未保存保护、拖拽排序、主题切换、焦点/键盘操作等交互测试。
- **视觉**：[tests/visual_check.py](../tests/visual_check.py) 只检查尺寸/非空白/亮暗差异，属结构 smoke，不是像素 golden；样式回归仍依赖人工看截图。
- **写路径故障注入**：无写入中断、回读不一致、USB 重枚举竞态、断电/拔线等故障注入；restore 自动回滚只有离线/CLI 路径，GUI 无入口故无端到端。
- **异步/长操作**：async bridge contract 覆盖 select/refresh/applyLightAsync/setKeyAsync/resetKeyAsync/writeMacroAsync/bind*Async/setPerkeyManyAsync/fillPerkeyAsync/travel 7 个 *Async 的接口与 fallback；后端 backupAsync/restoreAsync 保留但无 QML 入口；applyPerf/factoryReset 的 fake harness 覆盖有限，无真机端到端；其他普通写仍同步；完整 dump 导入/导出/应用由本地配置覆盖。
- **多设备/HAL**：fake/patched 覆盖选择/回滚/重枚举/UID/迁移/锁，但无第二真机；双设备并发/热插拔时序未验证；设备锁仅 3 项离线回归（同线程重入/跨进程争用超时/子进程退出后可获取）。
- **CLI**：keyOptions token 解析/round-trip/fuzz 有覆盖；CLI 端到端（dry-run/确认/回读输出）覆盖少，无 HID mock 全链路。
- **文档/发布**：已有 8 文档一致性守卫、Nuitka standalone/portable、Inno Setup 6.7.3 安装包、公开 GitHub 仓库与 CI/CD（CI 通过；CD tag-only 创建 DRAFT Release）；仍无正式发布、自动更新与 clean-machine 安装测试。

建议补充（对应 ROADMAP P1）：QML 交互 harness；写路径故障注入；本地配置导入/导出/应用端到端；双设备 fake 时序→真机；文档守卫；CLI smoke。

## 7. 多设备 / HAL（实验性）

- **现状**：HAL 统一 discovery/identity/session，NANO68 9 域 providers 已迁移；多设备首页（0/1/多台响应式）、每设备 profile/名称、per-device 跨进程锁、serial 优先 UID + 旧数据迁移、重复 serial 路径限定、select 失败回滚、active 拔出清空并回首页（不自动切）均已实现并有 fake/patched 离线测试。
- **已验证**：fake/patched 多设备、选择/回滚/回主页、path 重枚举、同路径换机、UID/迁移、重复 serial 身份、per-device 锁（含 3 项跨进程回归）、CanonicalState/QML 门控。
- **未验证**：没有第二把真机；真机双设备并发写入、热插拔时序、重复 serial 实际形态、Pro/Plus 差异均未验证；GUI 仍单 active，不自动选/不 failover；官方网页驱动不参与锁。
- 设计/接口/限制详见 [docs/MULTIDEVICE.md](MULTIDEVICE.md)。下一步见 [ROADMAP.md](ROADMAP.md) 的 P1 真机项。

## 8. Pro / Plus（实验性白名单）

- **白名单**：基础 `0x1064` 已真机验证；Pro 7 个 PID（`0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143`）+ Plus `0x1101` 仅实验性；Ultra/LL 不在白名单。
- **行为**：Pro/Plus 保持可写（9 域 feature facade 开放）；卡片有「实验性」角标，进入配置前弹警告（可勾选「不再提示」，按型号记录）；默认名 model-aware；`firmware_tested` 为空，不启用固件提示。
- **依据**：仅官方 WebHID bundle 中同属 Fire controller / Nano68Profile 的字符串与 PID 证据；无 Pro/Plus 真机。
- **风险**：写入无真机验证，必须先备份、风险自负；轴体/主题/灯效等型号差异未逐项验证；dump/restore 接受家族 PID，但无真机基线。
- **明确不声称**：Pro/Plus「已验证」或「全功能支持」；第二型号全功能未做。

## 9. 发布就绪度

- **已具备**：版本统一 v1.0.1；450 + 17 + visual 44/14 全 PASS；单真机 selftest 0 QML warning；离线运行、日志本地不上传；LICENSE/NOTICE/THIRD_PARTY_NOTICES 与 13 份许可证文本齐全，关于页有 LGPL 声明/许可窗口；i18n zh/en；文档按当前状态重写；只读真机守卫 PASS（当前基线 5f43e0c7…9db65、MT/DKS/TGL 0、orphan 0、monitor off）；持久性用户已验证（重启/拔插通过）；Nuitka 打包语言重启/单实例原生提示已修；Nuitka 4.4 + Python 3.14 + PySide6 6.12 standalone/portable zip 与 Inno Setup 6.7.3 安装包已验证；GitHub 仓库已公开（main + v1.0.1 tag），CI 已通过，CD 仅 v* tag 创建 DRAFT Release；安装包未签名；正式发布/自动更新仍未做。；首次配置页加载遮罩已修复（两处来源：async read 完成前 immediate 清 busy 回归覆盖；高级键首开 orphanReport 只读检查 `_quiet_io` 静默）。
- **未具备**：无正式发布/自动更新（已有 Nuitka standalone/portable + Inno Setup 6.7.3 安装包，安装包未签名；GitHub 仓库公开、CI 通过、CD tag-only 创建 DRAFT Release）；无 clean-machine 安装验证；仅 Windows；无固件升级；无诊断导出；[SettingsPage.qml](../app/qml/pages/SettingsPage.qml) 的 GitHub URL 已对应公开仓库；Pro/Plus 仍实验性。
- **若将来发布，最小阻塞项**：正式发布 DRAFT Release、自动更新、clean-machine 安装验证、LGPL 合规（保持可替换 Qt/PySide6 库、携带许可文本）；GitHub 仓库、CI/CD 与安装包本身已验证；不要宣称固件升级或多型号全功能。

## 10. 结论

- 单台 NANO68 的日常配置已可用：写入回读/回滚/备份安全链路、危险操作确认、canonical-only QML 契约、HAL/providers 与 limits 数据驱动均已完成；离线测试 450 项、i18n 17 项、visual 44 图/14 对全 PASS。
- 仍不是可发布产品：已有 Nuitka standalone/portable + Inno Setup 6.7.3 安装包，但安装包未签名，无正式发布/自动更新（GitHub 仓库已公开、CI 通过、CD tag-only 创建 DRAFT Release）；仅 Windows，无第二真机/Pro+Plus 真机验证；backend 边界部分完成（直接引用 31 行→14 行/实际调用 27→8，仍有 adapter/hid/io-observer 安全回退 seam）、capabilities 仍为 model-aware 静态声明（非设备上报）、异步 I/O 部分完成（select/refresh 读与 lighting/remap/macro/advanced/perkey/fill-clear/travel-perf/完整 backup+restore 写已异步，initial refresh、校准 begin/save/monitor 等仍同步）；macros 已 lazy 入 canonical、QML 行为测试与文档守卫已补，但 QML/多设备行为覆盖仍有限。
- 审计判断：当前无已知 P0；最高风险是 P1 的架构边界/宏契约/能力来源/异步 I/O 与真机验证缺口；文档漂移本轮已消除，后续按 [ROADMAP.md](ROADMAP.md) 执行。
