# 多键盘与硬件抽象层（实验性，v1.115.0）

> 状态：**实验性**。已用单台真机 + fake/patched 多设备测试验证；没有第二把实体键盘，
> 真机双设备并发/热插拔时序尚未验证。当前目标是先把单设备功能安全地放到多设备/HAL
> 骨架上，而不是一次性承诺所有型号全功能兼容。相关入口：README「多设备与硬件抽象层（HAL，实验性）」、PROJECT「架构与数据流」；本文件 113 行。

## 1. 为什么这样设计

参考 OpenRGB 的 Controller/Detector、Vial-GUI 的 discovery/protocol 分层，以及
pyhidapi 用 serial/path 区分同 VID:PID 设备的做法，项目把“设备发现与身份”和
“NANO68 具体功能”拆开：

```
QML（DeviceLanding / Main / Config 页面）
        │ devices / activeDeviceId / selectDevice
Backend（app/backend.py，QObject 门面）
        │ HAL registry / descriptor / adapter.open
app/devices/
  ├─ descriptor.py     DeviceDescriptor / DeviceCapabilities
  ├─ base.py           KeyboardAdapter ABC（matches/enumerate/probe/open）
  ├─ nano68_adapter.py NANO68 适配器（当前量产型号）
  ├─ registry.py       适配器注册表 + enumerate/probe/adapter_for
  └─ fake_adapter.py   离线 fake（测试/演示，不进入生产 registry）
        │
n68.py（NANO68 USB HID 协议、Nano68 会话、按设备 serial/path 的跨进程锁）
```

**HAL 当前统一的是 discovery / identity / session 边界**：适配器负责“这台设备是
谁、路径是什么、怎么打开会话”。remap/lighting/travel/advanced/macros/calibration 等
功能语义目前仍由 backend 针对 `n68.Nano68` 实现，因此**不能说“新模型无需改
backend 就能全功能支持”**；后续需要把功能层抽成 adapter feature facade，详见 §5。

## 2. 适配器接口

`app/devices/base.py` 的 `KeyboardAdapter`：

| 方法 | 作用 |
|---|---|
| `matches(vid, pid, product)` | 该 USB 设备是否属于本适配器 |
| `handles_path(path)` | 该 HID 路径是否归本适配器所有 |
| `enumerate()` | 返回当前接入的 `DeviceDescriptor` 列表；必须廉价，不打开配置会话 |
| `probe(path)` | 补全 serial/uid/model 等身份信息；不读整机配置、不占设备锁 |
| `open(path)` | 打开一个设备会话（上下文管理器）；退出关闭并释放锁 |

`DeviceDescriptor` 字段：`id`（进程内路径键）、`path`、`uid`、`adapter_id`、
`model`、`product`、`serial`、`firmware`、`connected`、`active`、
`capabilities`（remap/lighting/travel/advanced/macros/calibration/profiles/factory_reset）。
后端输出给 QML 的卡片使用 `{id, uid, name, model, adapter, path, serial, product,
connected, active, firmware, capabilities}`。

## 3. 多设备后端语义

- `Backend.devices`：所有已知设备的卡片（含已知但断连的卡）；`deviceCount` 是卡片数。
- `Backend.activeDeviceId`：当前配置目标，按 HID path 标识；所有读写/校准监控都绑定到它。
- `Backend.selectDevice(id)`：
  - busy / 长操作 / async worker / 实时监控 / 录制 / 校准中拒绝；
  - 先保存旧绑定，乐观切换；读状态失败会回滚到旧 active（旧设备也失效时按 failover 规则处理）；
  - 成功才发布 active/updated/profilesChanged；QML 只有 `ok===true` 才进入配置页。
- 扫描/探测：presence 定时器枚举所有适配器路径；probe 串号带缓存；扫描不拿设备锁，也不在
  busy 时 probe。
- 热插拔（v1.111.3）：active 消失 2 次 poll 后清空 active 并回首页，**不自动切到其它键盘**；
  同 serial 重枚举可 rebind，home/refresh 在无 active 时不自动选。用户点击卡片才 active。
- USB 重枚举：`_resolve_active_path` 用 serial（其次 uid）在枚举中重新找路径；
  applyPerf 回读重试、restore 重连等待会使用新路径；读状态发现 session path 变化会重绑 active。
- 同路径换机：路径 absent→present 时清 identity 缓存并重 probe；读状态同步 descriptor/meta/card；
  长时间不在的非 active 卡按 TTL 清理。
- Profile/设备名/UID：按 `_device_uid` 分目录/命名；v1.111.2 起 UID serial 优先（`serial:<serial>`，换口/重枚举稳定），无 serial 用 `no-serial:<sha1(lower(path))[:12]>`（path 依赖）；`legacy_device_uid` 旧格式仅供迁移。首次识别 active 时自动迁移旧 profile 目录（`os.replace`，新目录已存在则保留新、旧不删）与 devices.json 名称（冲突保留新），每对每进程一次、重启后 no-op、失败不影响连接；
  配置页现有 `profileList/applyProfile` 不需要额外设备参数。

## 4. QML 多设备首页

- `DeviceLanding.qml` 由 `backend.devices` 驱动：0 台空状态；1 台保持 480×410 居中大卡；
  多台响应式 Flow（宽 2 列、窄 1 列，超出高度滚动）。
- `DeviceCard.qml` 展示名称、型号、固件/序列、连接状态、active 高亮；v1.111.3 起重复
  serial 卡片带 `identityWarning`/`identity_ambiguous`；点击非 active 卡先 `selectDevice(id)`，成功才 `enterRequested()`；失败 toast，留主页不进入配置。
- 配置页/profile 仍只针对 active 设备；切换设备后由 backend 的 `updated/profilesChanged`
  刷新现有页面。

## 5. 接入新键盘型号需要做什么

**Phase 2 状态**（v1.115.0，必须诚实）：NANO68 9 域功能已迁入 `app/devices/features/nano68/`（约 2544 行）；CanonicalState 已完整投影（to_qml 旧扁平键集/值/顺序等价；**nested 视图已迁移 10 页 + shell（Main/DeviceLanding）**（backend canonicalState → Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除；MacroPage/ConfigPage 本轮接入（范围有限）：Macro 取 canonical.status.ok/limits.macroSlots（dev 回退）、宏数据仍独立走 backend.readMacros（canonical 无 macros 段）；Config 取 canonical.status.ok/capabilities（dev 回退）、profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍未迁移、flat fallback 保留）；limits 含 keys=68、matrixKeys=128（校准索引空间）、macroSlots=10、limits.lighting 语义数组 mainForcedFullColor[1,5]/mainNoSpeed[2,3]/sideSpectrum[1]/sideUsesSpeed[0,1,3]/sideUsesColor[0,2,3]），QML 主要 limits/catalogs 已去硬编码（MacroPage/CalibrationPage/LightingPage 分别取 macroSlots/matrixKeys/lighting）；backend 的 n68.RATE_NAMES/decode_action 迁到 catalogs.rate_name/decode_action（直接 n68 引用 34→31）；
Pro/Plus 是 `NANO68_FAMILY` 实验性白名单（base 0x1064 + Pro 7 PID + Plus 0x1101，**无真机验证**，Ultra/LL 不加入）。新增并注册 `KeyboardAdapter` 后，主页可发现/选择/展示该型号并 open session，可参考 NANO68 provider 实现新协议；但第二型号全功能未完成，协议不同仍需自己实现 providers。需要继续做：

1. 参考 `features/nano68/` 为新型号实现 providers（state/keymap/lighting/travel/advanced/macro/
   calibration），由 adapter.features() 返回；NANO68 与 Pro/Plus 实验性白名单已完成（v1.113/v1.114），新协议型号仍需做；
2. `DeviceCapabilities` 已用于 QML 门控；后续把静态声明改为 provider 完整能力；
3. CanonicalState 已完整投影（v1.115，见 api.py）；10 页 + shell 已接 nested canonical（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config），DeviceLanding/Main shell 已迁移（Main 导航 caps/deviceReady/header、DeviceLanding 固件版本优先 canonical）；后续迁移 SettingsPage 等剩余页面，避免 raw func/keymap 结构泄漏到 UI；
4. uid 已 serial 优先并自动迁移（v1.111.2）；重复 serial 已路径限定（v1.111.3），仍待完善；
5. 为该型号补 fake adapter + 离线测试，再接真机（Pro/Plus 尚无真机验证，写入前备份）；第二型号全功能未完成。

**不建议**在没有第二套协议实现前声称“适配器即插即用全功能”。

## 6. 已知限制（v1.115.0）

1. **按物理设备的跨进程锁**（v1.111.1）：不同键盘（serial 优先；无 serial 时不同 path hash）可并行；
   同一把键盘的两个会话仍串行。`N68_DEVICE_LOCK_NAME` 可强制所有设备映射到同一锁（测试/兼容）；无 serial 设备重枚举会换锁（锁 key 由 path 派生）。GUI 仍是单 active 门面，多键盘并发写入需应用层后续调度。
2. **UID/迁移/重复 serial**（v1.111.2/3）：serial 设备 UID 稳定为 `serial:<serial>` 并首次识别自动迁移旧
   profile/名称；多设备 present 同 serial 时用路径限定 `serial:<serial>#p:<path hash>` 隔离（冲突出现/消失身份会变、历史共用数据无法拆分时保留）；无 serial 仍按 path（换口会变）；旧/新目录冲突时保留新且旧不删不合并。
3. **feature 层仍 NANO68-specific**（见 §5）；`_device_hid` 校准仍是 NANO68 0xA0 专用。
4. **无第二把真机**：多设备/热插拔/路径重枚举只是 fake/patched 验证，真机双设备时序待验证。
5. **能力位已用于 QML 门控**：为代码/适配器静态声明而非设备上报；缺失 map 全显示、缺细分回退粗根；守卫消息已 T()/英文翻译，能力守卫只对非 NANO68 fake 子集可见。**Pro/Plus 实验性**：只白名单同厂 PID（base+Pro+Plus），协议证据来自官方 bundle、无真机验证；写入前备份；Ultra/LL 未发布不加入；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；剩余常量集中在 backend legacy 与 identity/family；nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）、SettingsPage 等（DeviceLanding/Main shell 已迁移）待迁移。
6. **CanonicalState/QML limits（v1.115）**：canonical 完整投影（limits 含 keys=68/matrixKeys=128/macroSlots=10/lighting 语义数组）+ QML 主要 limits/catalogs 去硬编码（MacroPage/CalibrationPage/LightingPage 已数据驱动）；**nested 视图已迁移 10 页 + shell（Main/DeviceLanding）**（SettingsPage 等（DeviceLanding/Main shell 已迁移）仍扁平 dev、flat fallback 保留），backend 仍有 legacy n68 接触点；像素回归 14 页最大差异 0.036%。
6. **失败转移延迟**：2 次 presence poll（约 ≤5s）；切换读状态仍在主线程同步读取（沿用旧模型）。
7. 同 serial 的多把同型号设备无法区分；无 serial 设备只能按 path 兜底。
8. 已知断连卡按扫描次数 TTL 清理（非墙钟），频繁刷新会更快回收。

## 7. 测试

- `python tests/run_tests.py`：434 项离线测试（5824 行；含 HAL、fake 多设备、选择/失败回主页、duplicate serial 身份、per-device 锁、UID/迁移、Phase 0 契约/门控、Phase 1 provider/路由/golden、
  path 重枚举、同路径换机、cache TTL、profile 按 uid 独立）。
- `python tests/i18n_check.py`：17 项。
- `python tests/visual_check.py`：docs 截图 44 张（42 张单设备/状态证据 + 2 张多设备 fake 证据；均为 fake harness/常规截图流程，非真机双设备）。
- 真机单设备只读：`python -m app --selftest`（0 QML warning/0 ERROR）。没有第二把键盘，禁止把 fake 结果当作真机多设备验证。规模（v1.115.0）：n68.py 3156 行；backend 4439 行（89 @Slot / 25 Signal / 11 Property；直接 n68 引用 31）；app/devices/ 4265 行（features/nano68 2544、catalogs 483、api 708）；QML 11583 行（Main 991 + 11 页面 7824（LightingPage 678）+ 12 组件 2748 + qmldir 20）；tests/run_tests.py 5824 行/434 项；i18n_check 157/17；TS 4439/794、QM 96387。
