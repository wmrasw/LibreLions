# 多键盘与硬件抽象层（实验性，v1.0.0；Nuitka + Inno 安装包已验证；GitHub 仓库公开、CI 通过、CD tag-only DRAFT Release；签名/正式发布/自动更新未做）

> 状态：**实验性**。单台真机 + fake/patched 多设备离线测试已验证；没有第二把实体键盘，真机双设备并发/热插拔时序尚未验证；Pro/Plus 无真机验证。相关入口：README「多设备与硬件抽象层（HAL）」、PROJECT「架构与数据流」。
>
> 真机安全：当前唯一真机为 2026-11-27 经用户授权恢复出厂后的出厂默认配置；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68，采样 14 键全部 calibrated）；用户随后发现并删除后续真机测试残留 MT A/B（出厂基线 MT 块均全 0，非用户配置），当前基线 `backups/BASELINE-CURRENT-20261129.json`、指纹 5f43e0c7…9db65，MT/DKS/TGL 全 0、无 orphan；校准数据仍不可读/备份/枚举，完整备份/基线见 HANDOFF §3，未经用户同意不要 restore 旧备份。

## 1. 设计目标与边界

参考 OpenRGB 的 Controller/Detector、Vial-GUI 的 discovery/protocol 分层，以及 pyhidapi 用 serial/path 区分同 VID:PID 设备的做法，把“设备发现与身份”和“NANO68 具体功能”拆开：

```text
QML（Main / DeviceLanding / 各配置页）
  │ devices / activeDeviceId / selectDevice / canonicalState
Backend（app/backend.py，QObject 门面）
  │ HAL registry / descriptor / adapter.open
app/devices/  descriptor.py / base.py / nano68_adapter.py / registry.py
  ├─ features/nano68/  NANO68 9 域 provider（stateless）
  └─ fake_adapter.py   离线 fake（测试/演示，不进入生产 registry）
  │
n68.py（NANO68 USB HID 协议、Nano68 会话、按设备 serial/path 的跨进程锁）
```

HAL 当前统一的是 **discovery / identity / session** 边界：适配器负责“这台设备是谁、路径是什么、怎么打开会话”；remap/lighting/travel/advanced/macros/calibration 等功能语义在 `app/devices/features/nano68/` 的 provider 中，backend 只做编排、回读/回滚、本地 profile。**不能说“新模型无需改 backend 就能全功能支持”**：新协议型号仍需实现自己的 providers。

## 2. 适配器接口

`app/devices/base.py` 的 `KeyboardAdapter`：

| 方法 | 作用 |
|---|---|
| `matches(vid, pid, product)` | 该 USB 设备是否属于本适配器 |
| `handles_path(path)` | 该 HID 路径是否归本适配器所有 |
| `enumerate()` | 返回当前接入的 `DeviceDescriptor` 列表；必须廉价，不打开配置会话 |
| `probe(path)` | 补全 serial/uid/model 等身份信息；不读整机配置、不占设备锁 |
| `open(path)` | 打开设备会话（上下文管理器）；退出关闭并释放锁 |

`DeviceDescriptor` 字段：`id`（进程内路径键）、`path`、`uid`、`adapter_id`、`model`、`product`、`serial`、`firmware`、`connected`、`active`、`capabilities`（remap/lighting/travel/advanced/macros/calibration/profiles/factory_reset）。后端输出给 QML 的卡片使用 `{id, uid, name, model, adapter, path, serial, product, connected, active, firmware, capabilities}`（重复 serial 的 identityWarning、实验性 experimental 字段另附）。

## 3. 后端多设备语义

- `Backend.devices`：所有已知设备的卡片（含已知但断连的卡）；`deviceCount` 是卡片数；`activeDeviceId` 是当前 active 的 HID path。
- `selectDevice(id)`：busy / 长操作 / async worker / 实时监控 / 录制 / 校准中拒绝；先快照旧绑定，乐观切换，读状态失败回滚旧 active；旧设备也失效时清空 active 并回首页，**绝不自动切到其它键盘**。QML 只有 `ok===true` 才进入配置页。
- 扫描/探测：presence 定时器 2.5s 枚举所有适配器路径；probe 只读 serial/uid 且带缓存；扫描不打开配置会话、不拿设备锁，busy 时不 probe。
- 热插拔：active 消失 2 次 poll（约 ≤5s）后清空 active 并回首页；同 serial/uid 重枚举会 rebind 到同一把键盘。无 active 时 `refresh` / home polling / `refreshDevices` 都不自动选设备、不读任意键盘。
- USB 重枚举：`_resolve_active_path` 用 UID/serial 在枚举中重新找路径（重复 serial 时禁用 serial-only 匹配，只接受路径限定 UID 或精确 path）；`_rebind_active_path` 保留身份/状态，只更新 path；applyPerf 回读重试、restore 重连等待会跟随新 path。
- 同路径换机：path absent→present 时清 identity 缓存并重新 probe；断开卡保留为占位（不按 TTL 自动清理），用户点卡片关闭按钮 `dismissDevice` 移除，连接中的卡不可移除。
- GUI 仍是单 active 门面；多键盘并发写入需要应用层后续调度（见 §10）。

## 4. 设备身份 / UID / 重复 serial

- `_device_uid`：serial 非空 → `serial:<serial>`（换口/重枚举稳定）；无 serial → `no-serial:<sha1(lower(path))[:12]>`（path 依赖，换口会变）；`legacy_device_uid` 旧格式仅供迁移。
- profile 目录/设备名/阈值按 UID 分；首次识别 active 时自动迁移旧格式 profile 目录（`os.replace`）与 `devices.json` 名称：冲突保留新、旧不删不合并，每对每进程一次，重启后 no-op，失败只记日志。
- 重复 serial：HID serial 不保证唯一（真机 observed `2024-04-25` 像批次/日期）；多台 present 同 serial 时用路径限定 effective UID `serial:<serial>#p:<sha1(path)[:8]>`，卡片/名称/profile 互相隔离并显示 `identityWarning`；冲突出现/消失时 effective UID 会变，历史共用数据无法拆分时保留并 warning。
- 无 serial 设备按 path 识别（换口会变），这是 HID 层可用的唯一兜底。

## 5. 设备锁（跨进程）

- 按物理设备：serial 优先 `serial:<serial>`；无 serial 用 `path:<sha1("nano68-hid-path:"+lower(path))[:16]>`；锁名再由 key 哈希成 Windows 命名互斥量。
- 不同键盘可并行，同一把键盘的多个会话串行；同线程递归保留；崩溃 `WAIT_ABANDONED` 自动释放。
- 默认等待 4s 后 `DeviceBusyError`；`N68_DEVICE_LOCK_TIMEOUT` 可改；GUI 进程设 1.0s。`N68_DEVICE_LOCK_NAME` 可强制所有设备共用一把锁（测试/兼容）；`device_lock()` 默认产品级锁仅保留为 legacy/test helper。
- 官方网页驱动/其它 HID 工具不经过该锁，无法自动检测；HID 读独占，仍应只开一个驱动进程。

## 6. QML / CanonicalState 现状

- QML 共 24 个文件（Main + 11 页面 + 12 组件）。**10 个配置页面 + Main + DeviceLanding 全部 canonical-only**（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 直接消费 `backend.canonicalState`）。
- QML 层无 `property var dev` / `window.dev` / `backend.current()` 消费；测试含静态守卫 `QML bridge has no flat dev consumer`、Remap/Advanced 重进 reset（layer=0 / tabIndex=0）与 8 文档版本/链接守卫；canonical 缺失时只回退 NANO68 常量。
- CanonicalState 完整投影：identity / status / performance / lighting / travel / perkey / layout / board / catalogs / slots / limits / capabilities / extra + **lazy `macros` 段**（canonical-only，`to_dict` 输出、`to_qml` 不输出：`[{number, steps:[{down,key,keyName,token,delay}]}]`；readMacros/readMacrosQuiet 成功后刷新、失败清空；MacroPage 优先 canonical.macros，读取仍触发真实设备读）。
- limits：keys=68、matrixKeys=128（校准索引空间，勿与 keys 混用）、macroSlots=10、macroBytes=0x400、层数 4；lighting 语义数组 mainForcedFullColor [1,5] / mainNoSpeed [2,3] / sideSpectrum [1] / sideUsesSpeed [0,1,3] / sideUsesColor [0,2,3]。
- shell：Main 绑定 canonical（导航 capabilities、home polling/deviceReady 用 status.ok、侧栏固件用 status.version）；DeviceLanding 用 canonical.status.version 兜底 active 固件，卡片仍来自 `backend.devices`。
- async read 切片：backend `selectDeviceAsync(str)`/`refreshAsync()` 复用 `_HidOpWorker` 单 QThread（worker 只做 QObject-free `_read_state_data(path)`，主线程 apply 并 emit `deviceSwitchFinished`/`refreshFinished`）；DeviceLanding 卡片点击优先 async（旧后端同步 fallback，ok 才进入），Main/Lighting/Performance 刷新按钮优先 `refreshAsync`（旧后端 fallback）；**async read busy 修复**：只读完成路径先 `_release_async_busy(immediate=True)` 立即清 `_busy`，再 emit `deviceSwitchFinished`/`refreshFinished`；长写仍保留最短 busy 动画（避免首次进入高级键页时短暂显示「正在读取设备配置…」遮罩）；回归 `async device switch clears busy before completion signal`（fake adapter + 等待信号，断言回调时 busy=False）。**高级键首开 orphan 检查已静默**：AdvancedPage 首次打开 `scheduleOrphanCheck` 在 canonical.slots 有占用时（当时本机 MT used=1；清理后当前 0）350ms 后调用只读 `orphanReport()`；该方法现在保存/恢复 `_quiet_io`，整个只读检查期间 `_quiet_io=True`，不触发全局 BusyOverlay，不再显示「正在与设备通讯」遮罩（仍正常读 HID、失败正常返回，可能短暂耗时但无遮罩）；`cleanOrphanSlots` 是写操作，不静默。这是 async read 修复之外的第二来源，不是回退；无新增测试数（仍 450）。同步 `selectDevice()/refresh()` 保留，其他普通写仍主线程同步。
- lighting 异步写切片：`applyLightAsync`/`applyLightRequested` 复用同一 worker，`_apply_light_work` 做校验/apply/回读/snapshot，主线程 `_finish_long_op` apply + `operationFinished`；LightingPage「应用灯效」优先异步、完成清 dirty；未保存离开 savePending 仍同步 `applyLight`；同步 `applyLight()` 保留内部/CLI。
- remap 异步写切片：`setKeyAsync`/`resetKeyAsync` + `remapRequested` 复用同一 worker，`_remap_work` 校验/写键或恢复默认/回读/snapshot，主线程 `_finish_long_op` apply + `updated` + `operationFinished`；RemapPage 应用改键/危险确认/恢复默认键值优先 async（旧后端 fallback 同步），同步 `setKey()`/`resetKey()` 保留。
- macro 异步写切片：`writeMacroAsync` + `macroWriteRequested` 复用同一 worker，`_write_macro_work` 读宏区→合并→写→回读校验→canonical macros，主线程 `_finish_long_op` 更新 canonical macros + `operationFinished`；MacroPage「保存宏」优先 async，成功后以 canonical.macros 更新步骤基线（未保存离开 savePending 仍同步），同步 `writeMacro()` 保留。
- advanced bind 异步写切片：`bindMTAsync`/`bindDKSAsync`/`bindTGLAsync`/`bindPairAsync`/`bindMacroAsync` + `advancedBindRequested` 复用同一 worker，`_advanced_bind_work` 校验/写入/回读 snapshot，主线程 `_finish_long_op` apply snapshot + `updated` + `operationFinished`；AdvancedPage 分支优先 async（旧后端 fallback，冲突/危险确认不变，applyingBinding 防重入）；同步 bind* 保留。
- perkey RGB 异步写切片：`setPerkeyManyAsync` + `perkeyManyRequested` 复用同一 worker，`_perkey_many_work` 校验/write_perkey_many/回读/snapshot，主线程 `_finish_long_op`；PerKeyPage `applyKey` 优先 async，成功后 operationFinished 再 syncModeAfterWrite。
- fill/clear 批量异步：`fillPerkeyAsync` + `fillPerkeyRequested` 复用同一 worker，`_fill_perkey_work` 做全部键写入/回读/快照，`_finish_long_op` op=fillPerkey；PerKeyPage `fillAll`/`clearAll`（确认后）优先 async，成功后 operationFinished 再 syncModeAfterWrite；同步 `fillPerkey()` 保留。
- travel/perf 批量异步：`travelBatchRequested` + `_travel_batch_work`，7 个 apply*Async（applyKeyManyAsync/applyActuationAllAsync/applyRtAllAsync/applyDeadzoneAllAsync/applyShaftAsync/applyShaftManyAsync/setBottomOptimizeAsync）；KeysPage 批量写入/全部应用/轴体/断触优化优先 async（旧后端 fallback，applyingTravel/operationFinished 复位）；同步 7 槽保留。
- 完整备份/还原入口调整：v1.116.0 的 ConfigPage「完整备份/还原」卡片在 v1.116.1 已删除（与本地配置重复）；本地配置新建/保存当前/导入/导出/应用覆盖完整 dump（应用即 restore(path)）；后端 `backupAsync`/`restoreAsync` 保留给测试/未来但无 QML 入口；同步 backup/restore 保留；**仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换**。
- backend 直接 n68 引用已由 **31 行→14 行（实际调用 27→8）**：身份/卡片元数据走 Nano68Adapter（default_name/family_metadata/family_pids/device_uid/legacy_device_uid），本地 dump/pre-restore 走 features/nano68/local_store.py（load_dump/config_fingerprint/save_pre_restore/migrate/prune/is_family_dump）。**仍保留 seam（不是 0）**：无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退。`backend.current()` 仅 backend 测试/CLI，**不是 QML 契约**。

## 7. 多设备首页与选择

- `DeviceLanding.qml` 由 `backend.devices` 驱动：0 台空状态；1 台 480×410 居中大卡；多台响应式 Flow（宽 2 列、窄 1 列，超出高度滚动）。
- `DeviceCard.qml` 展示名称、型号、固件/序列、连接状态、active 高亮、实验性角标、重复 serial 的 `identityWarning`；点击非 active 卡先 `selectDevice(id)`，成功才 `enterRequested()`；失败 toast，留主页不进入配置。
- 配置页/profile 只针对 active 设备；切换后由 backend 的 `updated/profilesChanged` 刷新现有页面；Home 显示所有卡，不自动选。

## 8. NANO68 家族 / Pro / Plus（实验性）

- base `0x1064`（已验证量产，固件 1.10，build "Apr  7 2025,18:22:58"）；Pro 7 个 PID `0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143`（model NANO68 Pro）与 Plus `0x1101`（NANO68 Plus）仅为**实验性白名单**；Ultra/LL 不在白名单。
- Pro/Plus **保持可写**（9 域 feature facade 开放），但无真机验证、写入前必须备份；协议证据仅来自官方 bundle 同 controller。
- 卡片常驻「实验性」角标；进入配置前 LModal 警告（可勾选“不再提示”，按 model 记到 `ui-settings.json` 的 `experimentalAcknowledged`；角标不受 ack 影响）。

## 9. 接入新键盘型号

新增并注册 `KeyboardAdapter` 后，主页可发现/选择/展示该型号并打开 session；但第二型号**全功能未完成**，仍需：

1. 参考 `features/nano68/` 为新协议实现 providers（state/keymap/lighting/travel/advanced/macro/calibration/backup 等），由 `adapter.features()` 返回；
2. 用 `DeviceCapabilities` 做 QML 门控（当前为适配器/代码静态声明，后续改为 provider 完整能力；缺失细分回退粗根）；
3. 为该型号补 fake adapter + 离线测试，再接真机（Pro/Plus 无真机验证，写入前备份）。

**不建议**在只有 NANO68 一套协议实现时声称“适配器即插即用全功能支持”。

## 10. 已知限制

- 无第二把真机 / 无 Pro/Plus 真机：双设备并发、热插拔时序、Pro/Plus 协议差异都只经过离线测试或 bundle 证据。
- GUI 单 active，不自动选设备、不 failover；多键盘并发写入需应用层后续调度。
- capabilities 是 **model-aware 静态声明**（base=`verified-base`、Pro/Plus=`bundle-evidence-experimental`，按 HID path PID 解析；`capabilitiesSource` additive），**不是设备上报**；QML 门控只对非 NANO68 fake 子集可见。
- 大部分配置写已异步化；仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换；完整 dump 的导入/导出/应用由本地配置覆盖（后端 backupAsync/restoreAsync 无 QML 入口）。
- 仅 Windows；仅 zh_CN/en_US，切换语言自动重启到主页；无固件升级；无设备侧配置档；官方网页驱动不参与设备锁；日志只本地、不上传。
- 重复 serial 的冲突身份会随设备出现/消失变化，历史共用数据无法拆分；无 serial 设备换口 UID 会变。
- 产品化：Nuitka 4.4/Python 3.14/PySide6 6.12 standalone + portable zip 已验证；Inno Setup 6.7.3 安装包已验证（当前用户/所有用户、静默安装卸载、运行中卸载检测、配置删除询问默认保留、按钮布局；向导简中+English；安装包未签名）；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.0 tag）；CI 当前通过，CD 仅 v* tag 构建并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新仍未做；v1.0.0 `_restart_executable()` 用 GetModuleFileNameW/applicationFilePath/argv0 解析真实 exe。
- 当前唯一真机为 2026-11-27 授权恢复出厂后的出厂默认配置；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68，采样 14 键全部 calibrated；校准数据不可读/备份，Pro/Plus/双设备未验证）；完整备份/基线见 HANDOFF §3，未经用户同意不要 restore 旧备份。

## 11. 测试与验证

- `python tests/run_tests.py`：**450** 项离线 check（本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验（fake adapter + 等待 operationFinished）；自定义 checks，非 pytest），含 HAL、fake 多设备、选择/回滚/回主页、重复 serial 身份、per-device 锁、UID/迁移、CanonicalState/QML canonical-only、静态守卫 `QML bridge has no flat dev consumer`、CanonicalState lazy macros、model-aware 能力来源、Remap/Advanced 重进 reset、async bridge contract、8 文档版本/链接守卫、path 重枚举、同路径换机、断连卡 dismiss、async device switch clears busy before completion signal（信号回调时 busy=False）、async failure busy（5 个写接口非法参数→worker 失败/busy 释放/无 long-op 残留）等；全部 PASS。
- `python tests/i18n_check.py`：17 项 PASS。
- `python tests/visual_check.py`：44 图 / 14 组亮暗对 PASS；这是结构 smoke（尺寸/非空白/差异），不是像素 golden。
- 单真机 `python -m app --selftest`：0 QML warning；`--shots` / `--shots-dark`：14 页 0 warning。
- QML 行为覆盖有限；fake/patched 结果不能当作真机多设备验证。规模与精确行数见 PROJECT.md。
