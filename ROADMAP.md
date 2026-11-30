# LibreLions 路线图（v1.0.0，2026-11-29；Nuitka + Inno 安装包已验证；GitHub 仓库已公开、CI 通过、CD tag-only 创建 DRAFT Release；签名/正式发布/自动更新未做）

基于 [AUDIT.md](AUDIT.md) 的当前审计。只列当前优先级与验收标准，不记录逐版本历史；已完成项只保留「当前基线」（≤10 条）。架构见 [PROJECT.md](PROJECT.md)，设备状态/安全警告见 [HANDOFF.md](HANDOFF.md)：2026-11-27 经用户授权恢复出厂后为出厂默认配置；2026-11-29 经用户同意完成一次完整校准（本机 base NANO68，14 键采样全部 calibrated）；**未经用户明确同意不要 restore 旧备份**。

## 原则

1. **先不写坏、不丢配置**：写入前可备份、写后回读、失败回滚；危险操作二次确认；未验证协议不写入。
2. **只描述当前状态**：不把计划写成已完成；没有真机验证的能力不宣称已验证。
3. **单真机 + 离线测试是当前验证边界**：fake/patched 结果只作为离线证据，不代表真机。
4. **不提前扩大支持面**：第二型号、固件升级、跨平台在协议与真机条件具备前不做承诺。
5. **发布部分完成**：Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包已验证（当前用户/所有用户、静默安装卸载、运行中卸载检测、配置删除询问默认保留、按钮布局；向导简中+English；安装包未签名）；GitHub 仓库已公开（https://github.com/wmrasw/LibreLions，main + v1.0.0 tag）；CI 当前通过，CD 仅 v* tag 构建并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新仍未做。

## 已完成的当前基线（≤10 条）

1. 单台 NANO68（`373B:1064`，固件 1.10）日常配置闭环：设备信息、4 层改键、主灯/箱灯/逐键 RGB、行程/RT/死区、性能/防抖、高级键（MT/DKS/TGL/RS/OKS/SOCD）、宏、校准页、恢复出厂、本地配置档。
2. CanonicalState 完整投影 + limits 数据驱动（keys=68、matrixKeys=128、macroSlots=10、macroBytes=0x400、层数 4、灯效语义数组）；`to_qml()` 与旧扁平投影等价；**lazy `macros` 段**（canonical-only，readMacros/readMacrosQuiet 刷新，MacroPage 优先 canonical.macros）。
3. QML 设备状态 canonical-only：10 个配置页面 + Main + DeviceLanding；无 `property var dev` / `window.dev` / `backend.current()` 消费；静态守卫 `QML bridge has no flat dev consumer` + Remap/Advanced 重进 reset 行为测试。
4. HAL：discovery/identity/session + NANO68 9 域 features providers；多设备首页/选择/回滚/重枚举/身份迁移/重复 serial 隔离（实验性，fake/patched 验证）。
5. 数据安全：写入回读、CLI dry-run、restore pre-restore 快照 + 自动回滚 + VID/PID 校验、高级键事务化 + 孤儿槽位清理、GUI 单实例 + 按物理设备跨进程锁。
6. 恢复出厂：CLI/GUI 入口、两步确认、执行前自动备份；设备配置为出厂默认，基线备份已建立（见 HANDOFF）；2026-11-29 复位后完成一次完整校准（本机 base NANO68，14 键采样全部 calibrated，selftest 0 QML warning）；用户随后清理后续真机测试残留 MT A/B（出厂基线 MT 块均全 0，故非用户配置），当前基线 `BASELINE-CURRENT-20261129.json`、指纹 `5f43e0c7…9db65`，MT/DKS/TGL 全 0、无 orphan。
7. 实验性 Pro/Plus 白名单（Pro 7 个 PID + Plus `0x1101`，保持可写；无真机验证，写入前必须备份；Ultra/LL 不在白名单）。
8. 验证基线：450 主测试 + 17 i18n + visual 44 图/14 组亮暗对全 PASS（本轮新增 4 项动态 async 行为测试：applyLight pending/一次完成/busy 释放、applyLight 失败释放 busy、backupAsync 文件、restoreAsync 校验；另新增 async failure busy 回归：5 个写接口非法参数→worker 失败/busy 释放/无 long-op 残留；fake adapter + 等待 operationFinished）；单真机 selftest 与浅/暗截图 0 QML warning。
9. 产品基础：i18n zh_CN/en_US、亮/暗主题、本地配置档、日志只写本地不上传、完全离线；文档已按当前状态重写。
10. 架构补充：backend 边界部分收尾（直接 n68 引用 31 行→14 行/实际调用 27→8，身份/卡片元数据/local dump/pre-restore 迁 adapter/local_store，余 seam 见 P1-1）；**async read 切片 + lighting/remap/macro/advanced/perkey 异步写切片**（selectDeviceAsync/refreshAsync 复用单 QThread worker 做只读状态读取；applyLightAsync、setKeyAsync/resetKeyAsync、writeMacroAsync、bind*Async、setPerkeyManyAsync、fillPerkeyAsync、travel 7 个 apply*Async 把灯效/改键/宏/高级键/逐键 RGB/fill-clear/行程性能批量写入后台化；后端 backupAsync/restoreAsync 保留但无 QML 入口（本地配置导入/导出/应用覆盖完整 dump，应用即 restore(path)）；主线程 apply 并 emit 完成信号；旧后端同步 fallback，initial refresh/校准 begin-save-monitor 仍同步；**async read busy 修复**：完成前 immediate 清 busy 再发完成信号，避免首次进入配置页被残留遮罩遮住，长写保留最短 busy 动画（回归覆盖）；**高级键首开 orphanReport 只读检查已静默**（`_quiet_io=True` 不触发全局遮罩，仍正常读/失败返回；cleanOrphanSlots 写操作不静默））；model-aware 静态能力 profile/source（仍非设备上报）；8 文档版本/链接/测试数守卫（docs guard）。

## P1：无硬件可做（代码/测试/文档）

| 编号 | 任务 | 验收标准 |
|---|---|---|
| P1-1 | **backend 边界收尾（部分完成，继续）**：直接引用已由 31 行→14 行（实际调用 27→8）；identity/卡片元数据/local dump/pre-restore 已迁 Nano68Adapter/local_store；继续收敛剩余 seam（无 adapter 首设备 `n68.Nano68()` 回退、`n68.Hid` raw HID 回退、`n68.set_io_observer` 安装/清除、无 adapter 时 family/uid/legacy uid 安全回退）；`current()` 仅测试/CLI；清理旧 shim | 不再直接调用 n68 协议实现（seam 除外）；450 测试与 CanonicalState golden 全通过；用户可见行为不变 |
| P1-2 | **异步 I/O 收尾（部分完成：读/灯效/改键/宏/高级键/逐键 RGB/fill-clear）**：selectDeviceAsync/refreshAsync（读）、applyLightAsync（灯效写）、setKeyAsync/resetKeyAsync（改键/恢复默认写）、writeMacroAsync（宏保存写）、bind*Async（高级键五类绑定写）、setPerkeyManyAsync（逐键 RGB 写）、fillPerkeyAsync（fill/clear 批量写）、travel 7 个 apply*Async（行程/性能批量写）已后台化；后端 backupAsync/restoreAsync 保留但无 QML 入口（本地配置导入/导出/应用覆盖完整 dump）；**仍同步：initial refresh、校准 begin/save/monitor、少量辅助模式切换**；async read 完成前 immediate 清 busy，首次配置页遮罩已修复（回归覆盖）；高级键首开 orphanReport 只读检查已静默（不触发全局遮罩）；下一步继续迁移校准/刷新 | 主线程无长时间阻塞；失败回滚可见；UI 与截图回归通过 |

已移入当前基线：macros 纳入 canonical（P1-2）、model-aware 能力来源（P1-3，仍非设备上报）、QML 重进行为测试（P1-5 首批）、文档一致性守卫（P1-6）。建议顺序：P1-1/P1-2 可并行，均不依赖真机；QML 行为/文档守卫后续继续扩展。

## P1：真机验证（需硬件与用户授权；写入前先整机备份）

| 编号 | 任务 | 验收标准 |
|---|---|---|
| P1-R1 | **Pro/Plus 真机验证**：只读识别 → 逐域对比 → 写入 → 回读，记录型号差异 | 至少一台 Pro/Plus 完成验证；未验证前保持「实验性」角标/警告；更新文档 |
| P1-R2 | **双设备真机**：选择/切换/拔出/重枚举/重复 serial/profile 隔离/写入串行时序 | 双设备并发与热插拔无错误数据；不自动选/不 failover 语义保持 |
| P1-R3 | **校准状态验证（已完成：2026-11-29，仅本机 base NANO68）**：复位后经用户同意完成完整校准；`cal status --seconds 30` 采样 14 键全部 calibrated(cnt=0xFF)，最大行程约 3.76mm；关闭 GUI 后 selftest 0 QML warning；当时指纹 8091c5c8…b50b7c（清理残留 MT 前；用户删除后续真机测试残留 MT A/B 后当前 5f43e0c7…9db65，MT/DKS/TGL 全 0、无 orphan） | 已记录结论；校准数据仍不可读/备份/枚举，不当作可从备份恢复；Pro/Plus/双设备未验证 |
| P1-R4 | **基线复验（可选）**：授权下重新 dump 并对比 `BASELINE-FACTORY` 指纹 | 逐块一致或差异有解释；优先只读 |

## P2：之后考虑

- **发布工程化**（部分完成）：Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包已验证（双语向导、图标分工、CloseApplications/共享互斥卸载检测、配置删除询问）；仍缺代码签名、正式发布 DRAFT Release、自动更新、clean-machine 安装验证、LGPL 合规（保持可替换 Qt/PySide6 库并携带许可文本）；GitHub 仓库已公开、CI 通过、CD tag-only 已配置；安装包未签名。
- **跨平台 HID 后端**（macOS/Linux）：当前仅 Windows；需把 Win32 HID/锁实现抽象掉。
- **固件升级 / bootloader**：风险最高；需要型号识别、bootloader 协议、校验与断电保护，当前明确不做。
- **功能扩展**：组合键改键、按键搜索、层复制/清空（先确认固件能力）、配置档按应用自动切换、宏/键盘测试页增强、英文截图。
- **多设备并发调度**：GUI 多 active 或后台写入队列，需先设计；官方网页驱动检测/互斥属外部工具，只能提示。
- **代码工程化**：lint/类型检查/CI、n68.py 模块拆分、backend 继续瘦身、诊断导出。

## 明确暂缓项

- **发布流程**：Nuitka standalone/portable 与 Inno Setup 6.7.3 安装包已验证；GitHub 仓库已公开（main + v1.0.0 tag），CI 通过，CD 仅 v* tag 构建并创建 DRAFT Release；安装包未签名，代码签名/正式发布/自动更新仍未做。
- **固件升级/刷写**：不做；bootloader 未研究，风险不可接受。
- **第二型号全功能**（NANO68 家族之外）：不做承诺；Pro/Plus 仍属实验性。
- **官方网页驱动参与设备锁**：外部工具不配合，无法实现；只在文档中提示并发风险。
- **日志上传/遥测**：不做；日志只写本地。
- **「Pro/Plus 已验证/全功能」表述**：真机验证前不写进任何发布说明或文档。
