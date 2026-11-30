# LibreLions 交接说明（HANDOFF）

> 当前版本 **v1.0.0**（2026-11-29）：修复 Nuitka 打包版切换语言自动重启失败（v1.116.2 `_is_frozen_runtime()`；v1.116.3 Popen；v1.0.0 `_restart_executable()` 用 GetModuleFileNameW/applicationFilePath/argv0 解析真实 exe，Popen 用真实 exe + workdir）；第二实例保持原生 MessageBoxW 提示；测试 450 + i18n 17 + visual 44/14 全 PASS。已重新构建 Nuitka standalone + portable zip，并已验证 Inno Setup 6.7.3 安装包（未签名）；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.0 tag）；CI 当前通过，CD 仅 v* tag 触发并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新仍未做。不要 reset/clean 用户材料。先读本文件 + [README.md](README.md)；架构见 [PROJECT.md](PROJECT.md)，审计/路线见 [AUDIT.md](AUDIT.md) / [ROADMAP.md](ROADMAP.md)，多设备/HAL 设计见 [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)。

## 1. 当前版本与当前结论

- 版本入口：[app/main.py](app/main.py) 的 `setApplicationVersion("1.0.0")`（404 行）；项目名 LibreLions，代码 Apache-2.0、文档 CC BY 4.0。
- 架构现状：NANO68 状态读取先构建 [CanonicalState](app/devices/features/api.py)（完整投影 + **lazy `macros` 段**），`to_qml()` 生成旧扁平 compat 投影供 backend 内部/测试使用，`to_dict()` 经 `canonicalState` Property 给 QML；QML 设备状态全部 canonical-only：10 个页面（Lighting/PerKey/Remap/Keys/Performance/Advanced/Macro/Calibration/Config/Test）+ [Main.qml](app/qml/Main.qml) + [DeviceLanding.qml](app/qml/components/DeviceLanding.qml)，无 `property var dev` / `window.dev` / `backend.current()` 消费；[tests/run_tests.py](tests/run_tests.py) 有静态守卫 `QML bridge has no flat dev consumer`、Remap/Advanced 重进 reset 与 8 文档版本/链接守卫；能力来源为 model-aware 静态 profile/source（base=verified-base、Pro/Plus=bundle-evidence-experimental），仍非设备上报；canonical 缺失时只回退 NANO68 常量。
- 交付边界：backend 直接 n68 引用已由 **31 行→14 行（实际调用 27→8）**；身份/卡片元数据已走 [Nano68Adapter](app/devices/nano68_adapter.py)（default_name/family_metadata/family_pids/device_uid/legacy_device_uid），本地 dump/pre-restore 已走 [local_store.py](app/devices/features/nano68/local_store.py)。**仍保留 seam（不是 0）**：无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退；`backend.current()` 仅 backend 测试/CLI，不是 QML 契约。
- 当前设备：2026-11-27 经用户授权恢复出厂，现为出厂默认配置；2026-11-29 经用户同意完成完整校准（采样 14 键全部 calibrated）；**不要 restore 旧备份**。详见 §3。
- 验证：450 + 17 + 44/14 全 PASS（本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished））；单真机 selftest 0 QML warning；`--shots`/`--shots-dark` 各 14 页 0 warning。详见 §4。

## 2. 如何运行 / 测试

```bat
install.bat                       :: 一次性安装依赖（PySide6-Essentials / PyHuskarUI / loguru 等）
start.bat                         :: 启动 GUI（或 python run_app.py）
python -m app --selftest          :: 单真机只读自检（截图到 docs/ui-main.png）；需设备
python -m app --shots             :: 浅色 14 页截图到 docs/ui-*.png；需设备
python -m app --shots-dark        :: 暗色 14 页截图（*-dark.png）；需设备

python n68.py -h                  :: CLI 帮助（29 个子命令，写操作默认 dry-run）
python n68.py info                :: 设备版本/构建串
python n68.py dump --out backups/my.json        :: 整机备份（写设备前先做）
python n68.py restore-all backups/my.json --apply --yes   :: 整机还原（危险，先确认）
python n68.py clean-orphans       :: 只检测高级键孤儿槽位；--apply 才清理

python tests/run_tests.py         :: 450 项离线 check（无需设备）
python tests/i18n_check.py        :: 17 项 i18n 检查
python tests/visual_check.py      :: 44 图 / 14 组亮暗对结构检查（需已有 docs 截图）
python tools/build_i18n.py        :: 重建 .ts/.qm（--extract / --compile 可分开）
python tools/real_device_guard.py :: 只读真机状态守卫（默认高级槽位全 0、不写设备；--baseline/--expect-fingerprint/--allow-advanced-slots）
```

- `--shots` / `--shots-dark` 只改运行期主题、不写用户 `ui-settings.json`；截图页共 14 个（设备选择 + 9 个配置页 + 键盘测试 + 设置/关于/许可）。
- `--selftest` / `--shots` 需要接真机；离线测试不需要设备。
- 测试是**自定义 checks，不是 pytest**；QML 行为覆盖有限（静态守卫 + fake offscreen harness），改 QML 后需手动跑 selftest/shots 看 warning。

## 3. 当前设备状态与安全警告（重要）

- **设备现状**：2026-11-27 按用户明确授权执行过一次恢复出厂（0xEE），设备配置为**出厂默认**；键位/灯效/宏/性能/高级键等配置已被重置。2026-11-29 经用户同意完成一次完整校准（详见下文）。除用户明确要求外，不要写入或还原任何旧配置。
- **复位前备份**：`backups/FACTORY-TEST-before-20261127-202317.json`（另有 after 对照 `FACTORY-TEST-after-20261127-202328.json`）；设备端 pre-restore 快照：`%LOCALAPPDATA%\LibreLions\pre-restore\pre-restore-20261127-202320-931.json`。**未经用户明确同意不要 restore 这些备份**。
- **当前基准（2026-11-29 用户清理残留 MT 后重建）**：`backups/BASELINE-CURRENT-20261129.json`（本地材料、不入库），当前整机指纹为 **5f43e0c7…9db65**；MT/DKS/TGL used 全 0、orphanReport 空、keymap advanced types 0、无失败；校准状态不受影响；亮度 60、固件 1.10、实时上报关闭。**历史基准**：`backups/BASELINE-FACTORY.json`（时间戳副本 `BASELINE-FACTORY-20261127.json` / `FULL-BACKUP7-20261127-202903.json`；指纹 `e548b78f…1eb08f`；MT/DKS/TGL 0/32）；旧 `8091c5c8…b50b7c` 是删除残留 MT 前状态，`nano68-write-rollback-base.json` 的 MT 块本身非零，属更早真机测试残留（非用户新设置）；已核对 `BASELINE-FACTORY`/`FULL-BACKUP7` 及 `FULL-BACKUP6`/`FACTORY before` 的 MT 块均为全 0，故该 MT A/B 是后续真机测试残留，不是用户配置。已由用户删除，仅作历史/对照。**校准数据不在此备份内，也无法读取/备份**。
- **只读守卫与持久性**：只读真机状态守卫 `python tools/real_device_guard.py` 已 PASS：当前基线 `5f43e0c7…9db65`、MT/DKS/TGL used 0、orphan 0、monitor off；默认要求高级槽位全 0、不写设备。此前已由用户完成重启/拔插持久性验证（通过），配置在断电/重连后保持。
- **校准状态（2026-11-29 已完成完整校准）**：2026-11-29 经用户明确同意并辅助完成一次完整校准：UI 所有键变绿、保存成功，保存后背光/实时上报恢复正常；校准后 `cal status --seconds 30` 采样 14 个键（A/D/F/S/Q/W/Z/I/L/O/U/1/ENTER/SCOLON）全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；随后关闭 GUI 跑 `--selftest` 成功、0 QML warning。校准当时整机指纹为 8091c5c8…b50b7c（清理残留 MT 前；删除后当前为 5f43e0c7…9db65，校准数据不在 dump，指纹变化来自删除残留 MT）；当前亮度 60、实时上报关闭、不在校准中。校准数据仍不可读取/备份/枚举；14 键采样不等于逐键证明所有键，但用户确认所有键完成且保存成功；完整校准只在本机 base NANO68 完成，不代表 Pro/Plus 或双设备。
- **不要为了“校验基线”直接 restore-all**；是否恢复配置由用户决定，只有用户明确要求时才写备份。历史基线 `backups/FULL-BACKUP6.json` 是复位前状态，不要拿它判断“当前设备应一致”。
- **固件**：基础 NANO68，VID:PID `373B:1064`，固件 1.10（build `Apr  7 2025,18:22:58`）已真机验证。恢复出厂（0xEE）是危险操作；固件刷写/回归固件不提供。FN 0x08「长按恢复出厂」只是可绑定功能键（CLI 需 `--force`），与整机复位不同。
- **并发**：同一时间只允许一个程序和键盘通信；官方网页驱动/其它 HID 工具不经过 LibreLions 的按设备锁，可能抢占设备（读超时/读到异常数据）。
- **本机数据**：`%LOCALAPPDATA%\LibreLions\ui-settings.json` 是用户本地设置（主题/配色/语言/实验性与固件提示记录），不要随意删除/覆盖；关于页「清空本地数据」会在两次危险确认后删除整个 `%LOCALAPPDATA%\LibreLions`（不碰键盘配置），下次启动前执行。

## 4. 当前验证结果

- `python tests/run_tests.py`：**450 PASS**（含多设备/HAL/锁/UID/选择、Phase 0/1 功能抽象、家族/实验性、CanonicalState golden（含 lazy macros）、QML canonical-only 静态守卫、Remap/Advanced 重进 reset、async bridge contract（select/refresh/applyLightAsync/setKeyAsync/resetKeyAsync/writeMacroAsync/bind*Async/setPerkeyManyAsync/fillPerkeyAsync/travel 7 个 *Async/backupAsync/restoreAsync）、8 文档版本/链接守卫、收尾功能、QML fake harness；`async device switch clears busy before completion signal` 回归通过；另新增 async failure busy 回归（5 个写接口非法参数→worker 失败、busy 释放、无 long-op 残留））。
- `python tests/i18n_check.py`：**17 PASS**（TS 完整性/非中文、QML CJK 全部 qsTr、同语言 no-op、切换保留 accent 等）。
- `python tests/visual_check.py`：**44 图 / 14 组亮暗对 PASS**（尺寸/非空白/亮暗差异）；这是结构 smoke，不是像素级 golden。
- `python -m app --selftest`（单真机）：**0 QML warning**；`--shots` / `--shots-dark`：各 **14 页 0 warning**。
- **2026-11-29 单真机 async 验证**：现有基础 NANO68（固件 1.10）上先做同值矩阵（refreshAsync/backupAsync/applyLightAsync/setKeyAsync/setPerkeyManyAsync/空宏 writeMacroAsync/applyKeyManyAsync/restoreAsync，指纹一致）；随后完成 10 项**真实写 + 回滚矩阵**（非空宏保存并读回、改键后读回、MT 绑定后读回、行程改单键后读回、fillPerkey 填充后读回、bottomOptimize 翻转、backupAsync、restoreAsync、非法亮度失败、坏备份失败）；每项成功后恢复基线并校验，当时最终指纹为 8091c5c8…b7c（清理残留 MT 前）；用户随后删除旧基线残留 MT A/B，当前指纹为 5f43e0c7…9db65，MT/DKS/TGL used 全 0、orphanReport 空。该矩阵仅覆盖单台基础设备，不代表 Pro/Plus 或双设备；完整校准另见下一条。
- **2026-11-29 校准生命周期与完整校准**：先做 `cal status --seconds 3` 只读/监控生命周期验证（无按键无 debug reports；startCalMonitor 两次、stop 后 monitor 关闭、亮度/固件/指纹不变；错误前置条件正确拒绝）。随后经用户明确同意并辅助完成一次**完整校准**：UI 所有键变绿、保存成功，保存后背光/实时上报恢复正常；`cal status --seconds 30` 采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；关闭 GUI 后 `--selftest` 成功、0 QML warning；当时指纹 8091c5c8…b50b7c（清理残留 MT 前；删除后当前 5f43e0c7…9db65，校准不在 dump）。校准数据不可读取/备份/枚举；14 键采样不等于逐键证明所有键（用户确认所有键完成且保存成功）；仅本机 base NANO68，不代表 Pro/Plus/双设备。
- 已知未验证：无第二把真机、无 Pro/Plus 真机，双设备真机时序未验证；async 自动化覆盖仍以 fake harness 为主，真机只做了上述受控矩阵；校准仅本机 base NANO68 完成（校准数据不可读/备份/枚举，14 键采样非逐键证明）；首次配置页加载遮罩已修复（两处来源：async read immediate busy 回归覆盖；高级键首开 orphanReport 只读检查已静默）；设备锁只有 3 项离线回归（同线程重入/跨进程争用超时/子进程退出后可获取）；像素级 UI 回归未做。

## 5. 已知风险

- **线程 / async read 切片**：新增 `selectDeviceAsync`/`refreshAsync`（复用单 QThread `_HidOpWorker`：worker 只做 QObject-free `_read_state_data(path)`，主线程 apply 并 emit `deviceSwitchFinished`/`refreshFinished`）；**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。DeviceLanding 卡片点击优先 async（旧后端同步 fallback，ok 才进入），Main/Lighting/Performance 刷新按钮优先 `refreshAsync`（旧后端 fallback）；**lighting + remap 异步写切片**：`applyLightAsync`/`applyLightRequested` 与 `setKeyAsync`/`resetKeyAsync`/`remapRequested` 复用 worker；`_apply_light_work` 与 `_remap_work`（校验/写键或恢复默认/回读/snapshot）在主线程 `_finish_long_op` apply + 完成信号（remap 额外 `updated`）；LightingPage 应用按钮、RemapPage 应用改键/危险确认/恢复默认键值优先异步（旧后端 fallback 同步），savePending 未保存离开仍同步 `applyLight`；**macro 异步写切片**：`writeMacroAsync` + `macroWriteRequested`，worker `_write_macro_work`（读宏区→合并→写→回读校验→canonical macros），主线程 `_finish_long_op` 更新 canonical macros + `operationFinished`；MacroPage「保存宏」优先异步，成功后以 canonical.macros 更新步骤基线（未保存离开 savePending 仍同步）；**advanced bind 异步写切片**：`bindMTAsync`/`bindDKSAsync`/`bindTGLAsync`/`bindPairAsync`/`bindMacroAsync` + `advancedBindRequested` 复用同一 worker，`_advanced_bind_work` 处理校验/写入/回读 snapshot；主线程 `_finish_long_op` apply snapshot + `updated` + `operationFinished`，消息与原同步一致；同步 bind* 保留并复用同一 work；AdvancedPage `doApplyBinding` 各分支优先 async（旧后端同步 fallback），冲突/危险确认流程不变，`applyingBinding` 防重入、`operationFinished` 复位；同步 `selectDevice()`/`refresh()`/`applyLight()`/`setKey()`/`resetKey()`/`writeMacro()`/bind* 保留；**perkey RGB 异步写切片**：`setPerkeyManyAsync` + `perkeyManyRequested` 复用同一 worker，新增 QObject-free `_perkey_many_work`（校验→provider write_perkey_many→回读→`_read_state_data` snapshot），主线程 `_finish_long_op`；PerKeyPage `applyKey` 优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `setPerkeyMany()` 保留；**fill/clear 批量异步写**：`fillPerkeyAsync` + `fillPerkeyRequested` 复用同一 worker，QObject-free `_fill_perkey_work`（全部键写入/回读/状态快照），`_finish_long_op` op=fillPerkey；PerKeyPage `fillAll`/`clearAll`（确认弹窗后）优先 async，成功后 `operationFinished` 再 `syncModeAfterWrite`；旧后端 fallback；同步 `fillPerkey()` 保留；**travel/perf 批量异步写**：`travelBatchRequested` + QObject-free `_travel_batch_work`；新增 async slots `applyKeyManyAsync`/`applyActuationAllAsync`/`applyRtAllAsync`/`applyDeadzoneAllAsync`/`applyShaftAsync`/`applyShaftManyAsync`/`setBottomOptimizeAsync`（7 个）；同步 7 槽保留并复用同一 work，命令/回读/文案不变；KeysPage 批量写入/全部应用/轴体/断触优化优先 async（旧后端 fallback），`applyingTravel`/`operationFinished` 复位，UI 结构不变；**完整备份/还原入口调整（v1.116.0→v1.116.1）**：v1.116.0 曾在 ConfigPage 加「完整备份与还原」卡片，v1.116.1 因与本地配置重复已删除（fullBackupCard、备份/还原按钮、fullBackupDialog/fullRestoreDialog/fullRestoreConfirmDialog、QML 的 backupAsync/restoreAsync 调用）；本地配置已覆盖新建/保存当前/导入/导出/应用，应用配置底层即 `restore(path)`，导入/导出/应用覆盖完整 dump；后端 `backupAsync(path)`/`restoreAsync(path)` + `backupRequested`/`restoreRequested` 保留给测试/未来，但无 QML 入口；同步 backup/restore 保留；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换。（0.3–1s）；applyPerf/factoryReset 仍后台化。
- **设备锁边界**：锁只覆盖 LibreLions CLI/GUI，官方网页驱动/其它 HID 工具不参与；同键盘并发可能损坏读写。
- **多设备**：GUI 仍单 active，不自动选设备、不自动 failover；active 拔出约 2 次 poll（≤5s）后清空并回首页，用户自己重选；无 serial 设备重枚举会换锁/换 uid；重复 serial 用路径限定 effective uid 隔离 profile/名称，但冲突出现/消失时身份会变化，历史共用数据无法拆分时保留（仅 warning）。
- **实验性型号**：Pro（7 个 PID）+ Plus 0x1101 仅实验性白名单且**保持可写**，共用官方 bundle 的 Fire controller 证据、无真机验证；**写入前必须备份**；Ultra/LL 不在白名单；第二型号全功能未做（新 adapter + provider 都需补）。
- **能力声明**：capabilities 是 **model-aware 静态声明**（base=`verified-base`、Pro/Plus=`bundle-evidence-experimental`，按 HID path PID 从独立 profile 解析；`capabilitiesSource` additive），**不是设备上报**，只用于 QML 显隐/守卫，不代表设备实际能力；缺失细分键时回退粗根。
- **i18n**：仅 zh_CN / en_US；切换语言保存后立即自动重启（回主页、不现场 retranslate、不保留当前页；拉起失败保留手动重启提示）；Nuitka 打包版切换语言自动重启修复分两步：v1.116.2 加 `_is_frozen_runtime()` 识别 sys.frozen / `__compiled__`；v1.116.3 修复 Nuitka 打包分支 `QProcess.startDetached` 返回 False，改用 `subprocess.Popen([sys.executable], cwd=exe 目录, creationflags=DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP, stdin/stdout/stderr=DEVNULL)` 并记录 pid/program/cwd；源码运行仍走 QProcess。v1.116.3 的 `subprocess.Popen([sys.executable])` 在 Nuitka 下仍可能 FileNotFoundError WinError 2（sys.executable 不一定是用户双击的 LibreLions.exe）；v1.0.0 新增 `_restart_executable()`：Windows 优先 `GetModuleFileNameW(None)` 取当前真实 exe，回退 `QCoreApplication.applicationFilePath()` → `sys.argv[0]` → `sys.executable`；Popen 使用真实 exe，workdir=其目录，启动日志记录 restart executable 与 restart target program/cwd。第二实例原生 MessageBoxW 提示保留。n68 CLI/后端日志/许可兜底文案仍中文；英文截图未入 docs。
- **产品化**：打包：Nuitka 4.4 standalone + portable zip 已验证；Inno Setup 6.7.3 安装包已验证（当前用户/所有用户模式、静默安装/卸载、卸载运行检测、删除 `%LOCALAPPDATA%\LibreLions` 配置询问默认保留、按钮布局）。安装向导仅简体中文 + English（中文语言文件 `packaging/ChineseSimplified.isl`，维护者 Zhenghan Yang/Kira；自定义卸载消息已双语化）；Setup.exe 用 Inno 默认安装图标，向导右上角小图/控制面板卸载项/软件本体/任务栏/标题栏用狮子；安装用 Inno CloseApplications（不再用 AppMutex 重复弹窗），卸载器用共享命名互斥量并在运行时提示 Abort/Retry/Ignore、静默卸载运行中会阻止。发布状态：GitHub 仓库已创建并公开 https://github.com/wmrasw/LibreLions（默认分支 main，已推送 v1.0.0 tag）；CI `.github/workflows/ci.yml` 在 main push/PR 运行语法检查、450 离线检查、i18n、visual（当前通过）；CD `.github/workflows/release.yml` 仅 `v*` tag 触发，Windows runner 构建 Nuitka/portable/Inno installer；`v1.0.0` 已作为 **unsigned preview（公开 pre-release）** 发布，安装包未签名，正式签名稳定版/代码签名/自动更新仍未做。日志只写本地、不上传；官方网页驱动不参与设备锁；Windows 下第二实例用原生 MessageBoxW 提示。若将来发布需保持可替换 Qt/PySide6 库并携带 LGPL 文本。
- **文档/发布**：[SettingsPage.qml](app/qml/pages/SettingsPage.qml) 的 `githubUrl` 为 `https://github.com/wmrasw/LibreLions`，与已创建仓库一致；仓库已公开、默认分支 main、已推送 v1.0.0 tag。
- **设备安全**：恢复出厂会清空配置并可能清除校准；校准不可读/不可备份，误校准只能重校；不要并发操作同一把键盘；不要 restore 未确认的备份。

## 6. 下一步建议

1. **真机**：找第二把 NANO68 验证多设备并发/热插拔时序；Pro/Plus 真机验证前先整机备份，验证后回读比对。基础 NANO68 的完整校准已于 2026-11-29 完成（仅本机；校准不可读/备份，Pro/Plus/双设备未验证）。
2. **backend 边界（部分完成，继续收尾）**：直接引用已由 31 行→14 行（实际调用 27→8），身份/卡片元数据/local dump/pre-restore 已迁 adapter/local_store；剩余 seam：无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退；`current()` 仅测试/CLI。继续目标不变：backend 只留编排；保持 CanonicalState golden 与 450 项测试通过。
3. **macros（本轮已完成）**：CanonicalState 增加 lazy `macros` 段，backend readMacros/readMacrosQuiet 成功后写入 canonical 并 emit updated、失败清空；writeMacro/clearMacro 用已校验回读刷新、bindMacro 不额外读；MacroPage 优先 canonical.macros（读取仍触发真实设备读，返回列表仅兜底）；state provider 不读宏。
4. **capability（部分完成）**：已实现 model-aware 静态 profile/source（base=verified-base、Pro/Plus=bundle-evidence-experimental，按 HID path PID 解析）；仍非设备上报，下一步是设备可上报/动态探测，并补第二型号的 adapter + 全功能 provider。
5. **async（部分完成：读路径 + lighting/remap/macro/advanced/perkey 写切片）**：selectDeviceAsync/refreshAsync（读）、applyLightAsync（灯效写）、setKeyAsync/resetKeyAsync（改键/恢复默认写）、writeMacroAsync（宏保存写）、bind*Async（高级键五类绑定写）、setPerkeyManyAsync（逐键 RGB 写）、fillPerkeyAsync（fill/clear 批量写）、travel/perf 7 个 apply*Async（行程/性能批量写）；后端 backupAsync/restoreAsync 保留但无 QML 入口（完整 dump 导入/导出/应用由本地配置覆盖）；**仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换**；下一步继续迁移校准/刷新并保留忙碌遮罩/设备锁/回读校验语义。
6. **发布（部分完成）**：Nuitka standalone + portable zip 与 Inno Setup 6.7.3 安装包已验证；GitHub 仓库已公开（main + v1.0.0 tag），CI 已通过，CD 仅 v* tag 触发，已发布 v1.0.0 unsigned preview（公开 pre-release）；安装包未签名，正式签名稳定版/代码签名/自动更新仍未做；分发保持 LGPL 可替换库、许可声明可见、日志本地不上传。

- **干净环境验证（2026-11-30）**：Windows 10 专业版 22H2 VMware VM（4 GB RAM、VMware SVGA 3D、已配置 USB 直通）：安装向导、程序启动、卸载均正常；但 NANO68 未在 VM 的设备列表/设备管理器中被枚举，因此未在该 VM 验证真机 HID 功能。
7. **文档/验证**：改 QML 后跑 450 + 17 + visual + selftest/shots；新增用户可见文案补 qsTr/T() 并重建 .ts/.qm；同步 README/PROJECT/HANDOFF 与 docs 截图。

## 7. 文件导航

| 路径 | 内容 |
|---|---|
| [app/main.py](app/main.py) | 入口（404 行）：版本/单实例锁/QTranslator/主题/语言切换自动重启（Nuitka 分支 frozen+Popen、GetModuleFileNameW 解析 exe）/`--selftest`/`--shots`/teardown_qml |
| [app/backend.py](app/backend.py) | QML ↔ 驱动桥（5843 行；121 @Slot/37 Signal/13 @Property，含 _HidOpWorker 2/2）：canonicalState、多设备门面、feature 守卫、异步 worker、本地 profile/备份策略、legacy n68 接触点 |
| [app/devices/](app/devices/) | HAL（4554 行）：descriptor/base/registry/nano68_adapter(257)/fake_adapter + features（api 717；nano68 2687，providers 1942/catalogs 483/local_store 97） |
| [app/qml/](app/qml/) | 24 个 QML / 11999 行：Main 994、11 页 8176、12 组件 2809 |
| [app/layout.json](app/layout.json) | 68 键物理布局（16×5 单位；底行 SPACE 7u、RAlt/@FN/RCtrl x10/11/12、方向键 x13/14/15） |
| [app/i18n.py](app/i18n.py) / [app/ui_settings.py](app/ui_settings.py) / [app/theme_bridge.py](app/theme_bridge.py) | i18n 431 行；ui-settings 121 行；强调色桥 88 行 |
| [app/translations/](app/translations/) | `librelions_en_US.ts`（814 条/4558 行）、`.qm`（99244 字节） |
| [n68.py](n68.py) | 驱动核心 + CLI（3156 行，仅标准库）：HID/协议/Nano68 会话、按设备锁、家族白名单、dump/restore/factory-reset |
| [tests/run_tests.py](tests/run_tests.py) / [i18n_check.py](tests/i18n_check.py) / [visual_check.py](tests/visual_check.py) | 6100 行 450 项（含 async failure busy 回归）；157 行 17 项；186 行 44 图/14 对 |
| [tools/build_i18n.py](tools/build_i18n.py) | 翻译提取/编译（326 行） |
| [tools/real_device_guard.py](tools/real_device_guard.py) | 只读真机状态守卫（119 行）：baseline/指纹/MT-DKS-TGL/孤儿/monitor 校验，默认不写设备 |
| [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md) | 多设备/HAL 设计、接口、接入步骤、限制（实验性） |
| [docs/](docs/) | 44 张 `ui-*.png` 截图 + CC BY 4.0 文本 |
| [README.md](README.md) / [PROJECT.md](PROJECT.md) | 使用 + 协议摘要；架构与现状（PROJECT 已按 v1.0.0 重写） |
| [AUDIT.md](AUDIT.md) / [ROADMAP.md](ROADMAP.md) / [REPORT.md](REPORT.md) | 审计；路线；逆向记录 |
| [LICENSE](LICENSE) / [NOTICE](NOTICE) / [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) / [licenses/](licenses/) | Apache-2.0；归属声明；第三方组件；13 份许可证文本（含 LGPL-3.0/GPL 全文与 Inno Setup 构建工具许可） |
| `backups/` / `captures/` / `archive/` | 本地设备备份/抓包/历史材料，不入库；§3 的备份都在 `backups/` |

## 8. 新对话开场建议

> 先读 HANDOFF.md（尤其 §3 设备状态与安全）、README.md、PROJECT.md 和要改的 QML/Python 文件。当前设备配置为 2026-11-27 授权恢复出厂后的出厂默认，**未经用户同意不要 restore 任何备份**；2026-11-29 已完成一次完整校准（本机 base NANO68），校准数据仍不可读/备份，是否重校由用户决定；固件刷写不提供。改动前跑 `python tests/run_tests.py`（450）+ `python tests/i18n_check.py`（17）建立基线，改 QML 后跑 `visual_check.py` 与 `--selftest`/`--shots`；不要改无关代码，不要 reset/clean 工作树中的用户材料。
