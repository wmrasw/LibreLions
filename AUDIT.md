# LibreLions / NANO68 项目审计（v1.115.0）

审计日期：2026-11-25（v1.80），2026-11-28 同步到 v1.115.0
设备：Madlions NANO68，VID:PID 373B:1064，固件 1.10（build Apr  7 2025,18:22:58）
基线：**2026-11-27 按用户授权执行恢复出厂设置（0xEE）后已建立新基准** `backups/BASELINE-FACTORY.json`（时间戳副本 `BASELINE-FACTORY-20261127.json` / `FULL-BACKUP7-20261127-202903.json`），配置指纹 `e548b78f3bc5723765c9504beacbb196e1569dd4bc03a505f0b4bd240e1eb08f`；两次独立 dump 逐块一致，MT/TGL/DKS 孤儿槽位为 0。校准数据不在此备份内；复位后校准状态未验证（0xAA 不可读，`cal status` 需按键采样）。复位前历史基线 FULL-BACKUP6 及孤儿槽位清理记录见 HANDOFF §5。

## 1. 审计方法

### 1.1 先定义不变量

1. 任何写入前先读旧值，写入后必须回读校验。
2. 协议字段必须在合法范围内；超出范围直接拒绝，不静默截断。
3. 危险/不可逆操作必须有确认；冲突操作必须提示会覆盖什么。
4. 设备实际状态与界面显示必须一致；换页/换键后不能沿用未保存的旧表单。
5. 备份/恢复失败不能把设备留在半写入状态；至少要有可自动恢复的快照。
6. 同一时间只允许一个进程操作 HID。

### 1.2 证据来源

- 静态审计：n68.py、app/backend.py、QML 页面、CLI 参数、测试。
- 动态审计：python tests/run_tests.py（435 项，含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能）、python tests/i18n_check.py（17 项）、python tests/visual_check.py（44 图/14 组亮暗对）、python -m app --shots / --shots-dark、单真机 --selftest（0 QML warning/0 ERROR）、真实鼠标拖拽与弹窗操作。
- 设备审计：全量 dump 比对、写后回读、restore-all 回基线。
- 功能对比：官方 bundle、Wootility / Keychron Launcher / VIA / Vial 的公开功能说明。

### 1.3 审计顺序

协议正确性 → 写路径安全 → 数据备份/恢复 → UI 状态同步 → 主题/焦点/拖拽 → 发布工程化 → 功能差距。

## 2. 当前规模

| 项目 | 数值 |
|---|---|
| n68.py | 3156 行，Python 标准库；29 个 CLI 子命令（CMD 表 27 项）；v1.114 NANO68_FAMILY 白名单（base 0x1064 + Pro/Plus 实验性，Ultra/LL 排除）；v1.115 family firmware_tested/default_name 元数据 |
| app/backend.py | 4439 行，89 个 @Slot / 25 个 Signal / 11 个 @Property；v1.113 provider 迁移；v1.114 family/实验性；v1.115 canonicalState Property（10 页 + Main/DeviceLanding 全部 QML canonical-only）/commitHash/清空本地数据/固件提示 ack/model-aware 默认名；保留编排与 legacy shim；用户可见文案包 T() |
| app/devices/ | HAL 实验性，共 4265 行：base 131 / descriptor 208 / nano68_adapter 133 / registry 194 / fake_adapter 231 / __init__ 59 + features/（api 708 +init 57；nano68/ 2544：providers 1896 + catalogs 483 + features/init 165） |
| app/main.py | 323 行（入口、启动按 uiLanguage 安装 QTranslator、语言切换自动重启 handler、aboutToQuit 的 teardown_qml（先销毁 QML 引擎再 shutdown）、单实例锁、--selftest / --shots / --shots-dark；GUI 设 N68_DEVICE_LOCK_TIMEOUT=1.0） |
| QML | 11533 行：设备选择页 + 7 个主导航页 + 设置层 + 键盘测试覆盖层；11 个页面文件 7795 行（v1.115 limits 去硬编码 + 10 页 nested canonical；LightingPage 678）+ 12 个组件 2743 行（DeviceLanding 748）+ Main.qml 975 行 + qmldir 20 行；app/layout.json 447 行 |
| 离线测试 | tests/run_tests.py 5839 行，435 项 check（含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + 35 项 CanonicalState/QML canonical-only/收尾功能/QML 发布自检 + 静态守卫 QML bridge has no flat dev consumer）；tests/i18n_check.py 157 行，17 项；tests/visual_check.py 186 行（44 图/14 组亮暗对结构检查） |
| i18n | app/i18n.py 431 行（T() + QML i18n 桥 + QTranslator + restartApplication；v1.115 首次启动按 QLocale）；tools/build_i18n.py 326 行；app/translations/librelions_en_US.ts 4439 行/794 条（0 unfinished）、.qm 96387 字节；v1.115 新增固件提示/清空本地数据/提交哈希等 |
| GUI | PySide6 6.11+（实测 6.12）+ PyHuskarUI 0.7 |

## 3. 已核对的结果

- 写入函数清点：setKey/applyKey/applyLight/applyPerf/bind*/macro/perkey/restore 等均走写入后回读；restore 有整盘校验。
- 危险写保护：FN 0x08 恢复出厂确认、配对解绑搭档恢复、死区 1.00mm 上限、MT 10-1000ms、高级键冲突/搭档冲突提示均已实现。
- UI 状态：弹窗确认/取消会关闭；SOCD 优先级下拉显式同步；换键按需重读；拖拽行排序松手立即同步；拖拽时列表不滚动。
- 主题：键灯页亮色模式白底白字已修复；当前 QML 启动无警告。
- 基线：多轮测试后 restore-all 回基线。

## 4. 发现

> 本节保留 v1.80 审计时的原始发现；其中「恢复失败无自动回滚」「无配置档管理」「无单实例锁」「无批量确认」等已在 v1.80 前修复，v1.81 又修了 6 项缺陷、v1.82 完成高级键绑定事务化与孤儿槽位工具、v1.83 完成键盘测试页与孤儿清理 GUI 入口、v1.84 将键盘测试页重构为本地按键事件版（见 §8/§9/§10/§11 与 HANDOFF.md），历史条目不再逐条改写，状态以 §8~§11 为准。

### P0

- **已发现并修复一个“假修复”**：改键页危险 FN“长按恢复出厂”的守卫字符串写成了旧名「fn:恢复出厂」，而实际选项是「fn:长按恢复出厂」，确认框永远不触发；后端也没有兜底。现已改为后端统一识别危险 token，setKey/setKeyMany 默认拒绝，只有显式确认参数才允许，并加了离线回归测试。
- GUI 已增加单实例锁；CLI、官方网页驱动与 GUI 仍可能同时抢 HID，目前靠文档约束。

### P1

1. 恢复失败无自动回滚。restore 会保存 pre-restore 快照并整盘校验，但校验失败后不会自动把快照写回，需要用户手动恢复。
2. HID I/O 在 GUI 主线程。备份、恢复、轮询率切换、整盘读取时界面会冻结（v1.82 已用连续遮罩 + 阶段文案缓解观感，线程化优先级下调）。
3. 没有配置档管理。只有整份备份文件，没有命名配置档/快速应用/对比。
4. 没有全键盘测试页（P1-3）。v1.83 已实现独立「键盘测试」页，v1.84 因原 0xA0 实时上报方案卡顿/方向不合适，重构为本地 Qt 按键事件版：键帽按下缩小（scale 0.93）/松开回弹、三态、统计（当前/最大同时/累计/已测试 N/67/最近按键/APM/清空），不产生设备 I/O、不与键盘通信；v1.85 细节调整：键盘图改为固定物理布局（`backend.testLayout()` 读 app/layout.json，@FN 显示「FN」，无设备也可用、可测键固定 67），APM 窗口改 3 秒；v1.86 入口移至主页右下角（设置齿轮左侧 12px）、重进清空统计、三行提示文案、标题右移 14px；GUI 入口与 --shots 截图均已就绪。
5. 没有打包/CI/GUI 自动化。只有源码运行和离线协议测试（打包暂缓：用户明确暂不考虑发布打包）。
6. 亮色模式未系统回归（P1-6，部分完成）。v1.81 只修了键灯页；v1.82 已修键盘图参数小字/悬停提示、行程图例、warning 文字 token 与搭档键黄框，亮色 + 暗色逐页截图回归仍未做。
7. 文档版本漂移。v1.81 已同步 README / PROJECT / AUDIT / ROADMAP / HANDOFF；REVIEW.md 保留 v0.38 历史正文，文末新增 §13 修复状态。
8. 选择逻辑在 KeysPage / RemapPage / PerKeyPage 各有一份，容易再次出现行为不一致。
9. 高级键写入非事务性、孤儿槽位无自动清理（P1-8）。v1.82 已完成后端：bindMT/bindDKS/bindTGL/bindPair 失败自动回滚旧 keymap/槽位/travel，回滚失败自动清理无引用槽位；n68.py 提供 `orphan_slots()` / `clean-orphans`，backend 提供 `orphanReport()` / `cleanOrphanSlots()`；v1.83 完成 GUI 入口（高级键页检测 warning +「清理」按钮，确认后调用 cleanOrphanSlots()）。

### P2

- 固件升级（高风险，需要 bootloader、签名/校验、断电保护，不应先做）。
- 热插拔自动重连、CLI/官方驱动级互斥。
- 组合键改键、按键搜索、层复制/清空、配置档按应用自动切换。
- QML 组件抽取、i18n、跨平台、代码静态检查接入 CI。

## 5. 建议补的测试

- 写路径故障注入：写入中断、回读不一致、USB 重枚举。
- restore 失败回滚测试：故意损坏一个块，确认能自动恢复 pre-restore。
- parser fuzz：随机 64 字节帧/调试帧不得崩溃。
- patch_entry ↔ unpack_entry 全范围 round-trip。
- QML 亮色/暗色、最小 1120x720、空设备、拖拽、弹窗截图回归。
- 单实例锁与 CLI/GUI 并发提示。

## 6. 子代理交叉审计补充

### 已修复

- 窄窗口侧栏：行程/高级键右栏自适应宽度、左键盘显式分配宽度、标题省略、深度/动作控件弹性；1120×720 不再互相遮挡。
- 设备选择页与返回导航；主导航重组为 7 页，自定义键灯并入灯效、性能并入行程；默认进入改键。
- 页面控件显式同步：灯效滑条/开关/取色器、行程页参数控件/RT 开关/轴体下拉、性能页下拉框。
- 行程页右栏可滚动；宏步骤列响应式压缩，1120×720 可用。
- 行程图/胶囊图随明暗主题切换重绘，亮色模式使用更深的高对比色。
- loguru 文件日志（%LOCALAPPDATA%/LibreLions/logs）。
- 全局忙碌遮罩 + GUI 单实例锁：首次读取/写入期间背景变暗并显示加载浮窗，拦截重复点击。
- 批量写入确认：多键行程、键灯全部填充/全部关闭都走确认框。
- restore 增加设备 VID/PID 校验；失败自动回滚到 pre-restore 快照。
- PGDN 选项 token 无法解析：用户选 PgDn 会抛未捕获 SystemExit；已改为 PGDOWN，并新增“所有 keyOptions token 必须可解析”测试。
- restore-all 最后写 func 时设备重枚举可能无应答，之前会被当成整体失败；write_all 现容忍该异常，由后续逐块回读校验决定成败。
- 开启实时上报失败时可能把键盘留在 debugMode=1、背光=0；startCalMonitor 现在失败会尝试恢复 func 快照。

### 仍待处理（P1，已进入 ROADMAP）

- 宏步骤数组每次整体替换，长宏编辑会重置行控件焦点/滚动；拖到视口外没有自动滚动。
- 高级键“ESC 取消”文案不实；图标按钮无 tooltip；诊断导出还未做（日志已有）。单键快速读取已不弹全屏遮罩。
- dump schema 校验已在 v1.82 完成（schema=1，旧备份兼容、未来 schema 拒绝）；应答 cmd/addr 匹配、HID 主线程化仍未做；当前 restore 已校验 VID/PID 并会自动回滚。

## 7. 结论

单机日常配置已经可用，数据写入有回读保护；v1.82 补上高级键事务化回滚、孤儿槽位工具、dump schema 与配置档原子写后，数据安全一项明显改善；v1.83 补上键盘测试页与孤儿清理 GUI 入口，ROADMAP 的 P1-3/P1-8 均已关闭；v1.84 将键盘测试页重构为本地按键事件实现（放弃 0xA0 实时上报方案，不再产生设备 I/O）；v1.85 又对测试页做固定布局/无设备可用/统计与文案细节调整；v1.86 调整测试页入口位置、重进清空、提示文案与标题排版；v1.87 修复数字键改键 token 被当作十进制键码的 bug（裸数字 0-9 → KC_0..KC_9，55→59 项离线测试）；v1.89 为灯效/宏页加入未保存修改保护（进入重置、离开拦截、保存并离开）；v1.90 将宏页进入重读改为静默读取（不闪全屏加载遮罩，显式重新读取仍显示加载）；v1.91 统一全软件弹窗外壳（LModal：tone 图标/description 副标题/按钮顺序/NoFocus，16 个弹窗迁移）；v1.92 修复「保存并离开」弹窗与忙碌遮罩重叠（LModal.closeForWork + 确认后先关闭再执行写入，10 个确认弹窗统一该模式）；v1.93 将忙碌遮罩改为 Overlay 层 Popup，覆盖整个窗口（含自绘标题栏）并拦截标题栏 QML 点击；v1.94 新增关于页「开源许可声明」窗口与 backend 只读 licenseCatalog()（离线读取仓库许可证文本，无设备 IO）；v1.95 按 LGPLv3 §4 要点补齐 Qt/PySide6 动态链接合规标注（关于页声明、许可窗口合规提示块、THIRD_PARTY_NOTICES 分发要点）；v1.96 补充 PySide6/shiboken6 三选一许可说明（LGPL-3.0/GPL-2.0/GPL-3.0，本项目选 LGPL-3.0），许可窗口附 LGPL/GPL-3.0/GPL-2.0 全文并新增 GPL-2.0.txt；v1.97 修正版权措辞为「版权归各自的著作权人所有」、精简许可列表 license 字段并给许可文本区加右键菜单（复制/全选）；v1.98 微调许可文本区选中文字与边框配色（亮色选中文字 #ffffff、暗色保持主题默认，边框恒为主题灰色）；v1.99 修复许可文本滚动后切换条目显示不全/空白（复位内部 ScrollView contentY、同文本不同条目也复位、首项从顶部展示，但真实窗口仍复现）；v1.100 改为切换条目时用 Loader 销毁并重建 HusTextArea（新实例 contentY=0、无滚动/渲染残留），彻底修复白屏；v1.101 为重建加「加载中…」占位（≥80ms）与 160ms OutCubic 淡入（代次校验丢弃旧 Timer），消除重建白闪/空白；v1.102 审计 16 个下拉框清除规则（8 保留 × / 8 clearEnabled:false）并修复 AdvancedPage 下拉绑定断开，设置页主题/配色改为 HusSegmented 分段选择器；v1.103 加 LSelect 清除命中区、去掉 DKS 区间常驻外框、宏页进入重置 M1、分段选择器改用 LSegmented 配色；v1.104 恢复 DKS 浅灰底、配色改 3 段（默认紫/跟随系统/自定义，default 模式 #722ED1）、取色器关闭后提交、主题/配色切换加「应用中…」遮罩；v1.105 修正 BusyOverlay 转圈范围（仅「应用中…」无转圈，常规设备忙碌与初始加载保留转圈）；v1.106 修复宏页最小窗口拖拽（固定命中层）、拖拽后定位插入点、清空列表只清编辑不写设备；v1.107 优化「清空列表」toast 文案（「已清空编辑列表（未写入设备），点「保存宏」后生效」），语义不变；v1.108 新增恢复出厂设置（协议 0xEE：CLI 默认 dry-run/--apply 先备份；backend factoryReset；GUI 危险操作卡 danger 二次确认）并完成一次授权真机验证，确认配置被重置；校准状态未验证（`cal status` 需按键采样）；v1.108.1 调整恢复出厂 UI（普通卡片、固定红 #E5484D、两步确认，第二弹明确校准不可从备份应用）；v1.108.2 微调卡片透明背景与小号全称按钮；v1.109.0 完成 P1 工程化：HID 长操作后台线程化（单 QThread + worker、applyPerfAsync/factoryResetAsync、operation signals）、跨进程设备锁（命名 mutex，原 P2 提前做；GUI 设 1.0s 锁超时）、离线测试 59→102（含 3 项锁回归）、亮/暗各 14 页截图 + visual_check 结构检查；v1.109.1 修正键盘底行布局（SPACE 7u、16 列无洞）与设备页空状态提示上移 24px；v1.110.0 新增 English i18n（设置页语言下拉 zh_CN/en_US、uiLanguage 持久化、Qt qsTr/QTranslator、QML 493 处 qsTr + backend 426 处 T()、TS 762 条 0 unfinished、tools/build_i18n.py、tests/i18n_check.py 15 项）；v1.110.1 修复英文 Travel/Remap 布局与语言切换自动重启（释放单实例锁 + 新进程，失败保留手动提示）；v1.110.2 修正退出/重启顺序（先销毁 QML 引擎再 shutdown backend，关闭期 QML null 警告降 DEBUG，日志不再刷 WARNING）；v1.110.3 修复同语言重复选择的无谓动作与切换语言误把「默认紫」变「自定义」（切换只保存+重启、不现场 retranslate，i18n_check 15→17）；v1.110.4 修复最小窗口下灯效页重进保留旧滚动位置（onVisibleChanged 重置 pageFlick.contentY=0）；v1.111.0 新增实验性多设备与 HAL（多设备首页/DeviceCard、每设备 profile、app/devices 适配器、failover/回滚/path 重枚举；fake/patched 验证，无第二把真机；feature 层仍 NANO68-specific）。v1.111.1 按设备 per-device 锁（serial 优先、无 serial 用 path；不同键盘并行、同键盘串行）；v1.111.2 稳定 serial UID（serial:<serial>；无 serial 用 no-serial:<path hash>）并在首次识别时自动迁移旧 profile 目录与 devices.json 名称（冲突保留新、旧不删、失败不阻塞；207 项测试）。v1.111.3 移除自动 failover/自动选设备（拔出/选择失败回首页由用户点卡片），并按重复 serial 使用路径限定 effective uid 隔离 profile/名称（237 项测试）；v1.112.0 完成功能抽象 Phase 0（features 契约骨架、DeviceCapabilities detail/门控、backend capabilities/47 槽守卫、QML 按 caps 显隐）；v1.113.0 完成 Phase 1：NANO68 9 域 provider 迁入 app/devices/features/nano68（backend 4837→4270，保留编排/legacy shim），QML identityWarning、守卫消息 i18n；v1.114.0 新增 NANO68 家族实验性白名单（base 0x1064 + Pro 7 PID + Plus 0x1101；Ultra/LL 排除）、卡片实验性角标与可持久化 ack 提示；v1.115.0 完成 CanonicalState 完整投影（to_qml 旧扁平键集/值/顺序等价）与 QML limits 去硬编码（像素回归 14 页最大差异 0.036%），并补齐固件提示参数化/清空本地数据/提交哈希/首次启动默认值/输入 blocker/型号默认名等收尾功能（435 项测试、visual 44 图/14 对）。下一阶段重点为真机验证（Pro/Plus/双设备）、CanonicalState nested 上 QML、backend 残余 n68 接触点清理与打包等暂缓项（P1-5 打包/CI 仍暂缓）。详细排期见 [ROADMAP.md](ROADMAP.md)。

## 8. v1.81 变更（2026-11-26）

- 文档同步：README / PROJECT / AUDIT / ROADMAP / HANDOFF / REVIEW 统一到 v1.81；规模数字、页面清单、速度公式、keymap 类型、cal 命令与安全说明按代码修正。
- 6 项已验证缺陷修复：高级键切换按键时表单残留上一键 MT/DKS 参数；设备已连接仍显示「未识别到设备？请点击刷新设备」；改键页「恢复出厂」实为单键默认值（文案改为「恢复默认键值」并加确认框）；灯效/性能页「重新读取」未真正读设备；校准保存回读校验亮度/debugMode；配置页操作失败后端与页面各弹一次 toast 造成重复。
- git 仓库初始化：基线提交 `5e9e50a`；`.gitignore` 覆盖 archive/、backups/、captures/、`__pycache__`、`*.bin`、`pre-cal-*.json`、`.cal-session.json`、可选官方产品图等本地材料。
- 设备维护（2026-11-26）：清理 MT 0/1、TGL 0 三个无 keymap 引用的孤儿槽位（清理前整机备份 + 写后逐块校验），清理后整机与 FULL-BACKUP6 完全一致；成因定位为 v0.62 前 CLI 改键/重绑路径未释放旧高级键槽位（已修复）。残余风险：绑定/还原写入非事务性，失败仍可能留下孤儿槽位且无自动清理（v1.82 已解决，见 §9）。
- 离线测试保持全通过。
- 仍未做：全键盘测试页、HID I/O 后台线程、打包/CI、亮色模式两套逐页回归（本轮未做两套主题）。

## 9. v1.82 变更（2026-11-26）

- 高级键绑定事务化：bindMT / bindDKS / bindTGL / bindPair 写入失败自动回滚旧 keymap、旧槽位、旧 travel；回滚失败时自动清理无引用孤儿槽位，失败信息附「已回滚／回滚失败」提示。
- 孤儿槽位工具：n68.py 新增纯函数 `orphan_slots()` 与 CLI 子命令 `clean-orphans`（默认 dry-run，`--apply` 写 0 并回读校验）；app/backend.py 新增 `orphanReport()` / `cleanOrphanSlots()` 两个 Slot（GUI 一键清理入口待做）。
- restore / applyPerf 忙碌遮罩全程连续、不再闪断，新增阶段文案（读取当前配置 / 保存 pre-restore 快照 / 写入设备 / 等待设备重连 / 回读校验 / 回滚）；阶段间泵事件保持动画，不引入线程。
- 数据安全：本地配置档 JSON 原子写（临时文件 + `os.replace`）；dump 新增 `schema=1`（旧备份兼容、未来 schema 被拒绝）；后端用 loguru 记录写失败/回滚/清理。
- 主题对比度（P1-6 部分完成）：键盘图参数小字/悬停提示补亮暗两套；行程页预览图例色与图表一致；warning 文字改用成对 token（亮色 `colorWarningText` / 暗色 `colorWarning`，涉及灯效/行程/键灯/高级键/宏页）；搭档键黄框成对色。
- 55 项离线测试全通过（新增孤儿槽位检测 4 项、dump schema 4 项）；版本入口 1.82.0。
- 仍未做：GUI 孤儿槽位一键清理入口、全键盘测试页、HID I/O 后台线程、亮色/暗色逐页截图回归；打包与 CI 暂缓（用户明确暂不考虑发布打包）。

## 10. v1.83 变更（2026-11-26）

- 新增独立「键盘测试」页 `app/qml/pages/TestPage.qml`（562 行）：0xA0 实时调试帧驱动全键盘热力图与实时统计（已按下键数 / 最大行程 / 最近按键）；实时上报复用 startCalMonitor / stopCalMonitor（测试期间临时关背光，离开页面自动恢复），只读不写，不改动任何键盘配置。（该实现已于 v1.84 重构为本地按键事件版，见 §11）
- 入口与导航：主页左下角（设置齿轮左侧）新增「键盘测试」pill 按钮；页面为独立全屏覆盖层（不占侧栏），面包屑「首页 › 键盘测试」可返回，Esc 关闭；与设置层互斥；Main.qml 接入 testOpen，标题栏首页按钮在测试页时关闭测试页。（v1.84 起移除 Esc Shortcut，改为点「首页」面包屑或标题栏首页按钮关闭；v1.86 起入口移至主页右下角、设置齿轮左侧 12px）
- `python -m app --shots` 增加 test 页，现共 11 页截图（新增 `docs/ui-test.png`，其余 10 张同步重生成）。
- 高级键页新增孤儿槽位检测/清理入口：检测到无 keymap 引用的 MT/TGL/DKS 槽位时显示 warning +「清理」按钮（确认弹窗后调用 `backend.cleanOrphanSlots()`，无孤儿时隐藏）；ROADMAP P1-8（后端+GUI）完成。
- 规模：QML 8034 行（11 个页面文件 5581 行 + 8 个组件 1743 行 + Main.qml 694 行 + qmldir 16 行）。
- 55 项离线测试保持全通过；版本入口 1.83.0。
- 仍未做：HID I/O 后台线程、亮色/暗色逐页截图回归（P1-6 仍为部分完成）、应答 cmd/addr 匹配；打包与 CI 暂缓（用户明确暂不考虑发布打包）。

## 11. v1.84 变更（2026-11-26）

- 重构原因：v1.83 的键盘测试页依赖 0xA0 设备实时上报（临时关背光、复用校准监视），实测卡顿且方向不合适，用户否定该方案。
- 范围：TestPage.qml 重写为本地 Qt 按键事件捕获（不产生设备 I/O、不与键盘通信）；KeyboardView.qml 新增可选 `testPressed` / `testTested` 三态可视化参数（按下缩放 scale 0.93 / 松开回弹），不传参数时其它页面外观与交互完全不变。
- 交互与统计：键位三态（按下 / 已释放 / 未测试）；本地实时统计当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键、APM（10 秒）与「清空」；焦点丢失 / 窗口切后台时自动清空按下态，避免卡键。（v1.85 已调整：标题改「统计」、删除说明段，APM 改为 3 秒窗口）
- 提示与限制：Fn 键由键盘硬件处理无法捕获；需窗口在前台；测试只读本地按键。入口与页面位置不变（主页左下 / 独立覆盖层 / 与设置层互斥）。（v1.86 起提示改三行文案、入口移至主页右下角齿轮左侧）
- 修复：移除 Esc Shortcut（会与按键测试冲突，Esc 无法被测试）；页面关闭改为点左上角「首页」面包屑或标题栏首页按钮，Esc 作为可测试按键会被捕获并计入统计。
- 规模：QML 8456 行（11 个页面文件 5962 行 + 8 个组件 1782 行 + Main.qml 696 行 + qmldir 16 行）；app/backend.py 2897 行、app/main.py 184 行（python 端本轮仅版本号变更）。（v1.85 规模见 §12）
- `--shots` 仍 11 页，docs/ui-test.png 及相关截图重新生成；55 项离线测试保持全通过；版本入口 1.84.0。
- 未做不变：HID I/O 后台线程、亮色/暗色逐页截图回归（P1-6 部分完成）、应答 cmd/addr 匹配；打包与 CI 暂缓（用户明确暂不考虑发布打包）。
- 注：v1.85 对键盘测试页做了细节调整（固定布局、统计/APM 3 秒、副标题与按钮等），见 §12；v1.86 又调整入口位置、重进清空与提示文案，见 §13。

## 12. v1.85 变更（2026-11-26）

- 页面副标题改为精确文案「按下键盘上的按键进行测试。」；删除页面右上角「返回首页」按钮，退出仍为左上角「首页」面包屑或标题栏首页按钮（Esc 不退出，作为可测按键被捕获并计入统计，提示块保留说明）。（v1.86 起提示块替换为新三行文案）
- 统计区：「本地统计」标题改为「统计」，并删除其下方说明文字（不再有「数据全部来自本机按键事件…」段落）。
- 键盘图改为固定内容：新增 backend 只读静态布局槽 `testLayout()`（来源 app/layout.json，每项 {match, display, x, y, w}），不再从设备 keymap / labels 读取；@FN 显示为「FN」；未连接设备也能正常显示并使用测试页（可测键固定 67）；dev.layout 不再用于本页。
- APM 时间窗口 10s → 3s：显示「APM（3 秒）」，值 = 最近 3 秒按下次数 × 20；刷新 Timer 1000ms → 500ms，空闲 3 秒归 0。
- 其余（本地按键事件、按下缩小/回弹、三态、清空、失焦清空、主题等）不变。
- 规模：TestPage.qml 918 行；app/backend.py 2912 行、69 个 @Slot（新增 testLayout 只读 Slot）；QML 8470 行（11 个页面文件 5976 行 + 8 个组件 1782 行 + Main.qml 696 行 + qmldir 16 行）；app/main.py 184 行。（v1.86 规模见 §13）
- `--shots` 仍 11 页，docs/ui-test.png 等相关截图重新生成；55 项离线测试保持全通过；版本入口 1.85.0。
- 未做不变：HID I/O 后台线程、亮色/暗色逐页截图回归（P1-6 部分完成）、应答 cmd/addr 匹配；打包与 CI 暂缓（用户明确暂不考虑发布打包）。
- 注：v1.86 又调整测试页入口位置、重进清空、提示文案与标题排版，见 §13。

## 13. v1.86 变更（2026-11-26）

- 测试页主标题「键盘测试」+ 副标题「按下键盘上的按键进行测试。」整体右移 14px（与面包屑视觉对齐），仅排版变化。
- 每次重新进入测试页会清空上次测试内容：当前按下、最大同时、累计次数、已测试键、最近按键、APM 全部归零（复用 clearAll）；隐藏时仍只清按下防卡键；页面内焦点变化不会误清空。
- 主页「键盘测试」入口从原来左下角移到右下角：与设置齿轮同一行、位于齿轮左侧 12px，pill 样式不变（1120×720 不重叠）。
- 黄色提示文案改为三行：「部分按键可能由硬件处理，这些按键无法被捕获。」「如果您更改过某个按键的绑定，该按键可能无法被正常捕获。」「测试时需窗口在前台，本页只读本地按键，不与键盘通信。」（删除旧的 Fn / Esc 退出长说明）。
- 其余（固定布局/无设备可用、本地按键事件、按下缩小/回弹、三态、统计、清空、关闭方式、主题等）不变。
- 规模：TestPage.qml 923 行；QML 8476 行（11 个页面文件 5981 行 + 8 个组件 1783 行 + Main.qml 696 行 + qmldir 16 行）；app/backend.py 2912 行、69 个 @Slot；app/main.py 184 行。
- `--shots` 仍 11 页，docs/ui-test.png 等相关截图重新生成；55 项离线测试保持全通过；版本入口 1.86.0。
- 未做不变：HID I/O 后台线程、亮色/暗色逐页截图回归（P1-6 部分完成）、应答 cmd/addr 匹配；打包与 CI 暂缓（用户明确暂不考虑发布打包）。

## 14. v1.87 变更（2026-11-26）

- 修复数字键改键被写成字母：用户反馈在改键页把 O 改成 4，实际写成了 A。
- 根因：n68.py 的 `resolve_key()` 先判断 `t.isdigit()` 并返回十进制整数，再做 KC_* 名字匹配；GUI 键值网格「数字」组的 token 是裸数字 "0".."9"，于是 "4" 被当作十进制键码 4（= KC_A），写入 0x04 → 键变成 A。同类受影响：0→KC_NO（禁用）、1→KC_ROLL_OVER、2→KC_POST_FAIL、3→KC_UNDEFINED、5→B、6→C、7→D、8→E、9→F；CLI 的 remap / bind-* 等裸数字参数同样受影响。
- 修复：`resolve_key()` 改为「KC 名字优先、十进制回退在后」；裸数字 "4" 正确解析为 KC_4（0x21）、"0"→KC_0（0x27）；原始键码仍可用 0x04 这类 0x 前缀写法。GUI 数字键 / CLI 数字键参数均已修复。
- 回归测试：新增 4 项（digit token 4→0x21、digit token 0→0x27、全部 0-9 与 KC_ 名字一致、0x 原始键码不受影响），离线测试 55→59 项全通过。
- 规模：n68.py 2519 行；tests/run_tests.py 311 行、59 项 check；其余（backend 2912 行、QML 8476 行等）不变。
- 本轮仅代码与测试，未写入/改动设备配置；设备键位仍与 FULL-BACKUP6 一致。
- 版本入口 1.87.0。

## 15. v1.88 变更（2026-11-26）

- 改键页「扩展」分组选项「重置（无功能）」（网格短名 Reset，token NONE）容易误解为「恢复默认」，改名为：完整名「写空键（无功能）」、网格短名「写空键」。
- token 仍为 NONE，行为不变：写入 keymap 条目 FF 00 00（type 0xFF 空键），该键不输出任何功能；与「恢复默认键值」按钮不同——后者读取设备出厂默认恢复该层默认键。
- 纯 UI 文案调整，不涉及协议/设备写入逻辑；59 项离线测试保持全通过；版本入口 1.88.0。

## 16. v1.89 变更（2026-11-27）

- 灯效页、宏页每次进入都重置为设备当前状态（丢弃该页未保存编辑）：灯效从最新 dev 快照 `syncFromDev`；宏调用 `backend.readMacros()` 重新读取并重置选中宏步骤；进入时都不主动 refresh（不弹「已连接」提示）。（v1.90 起宏页进入改为 `readMacrosQuiet()` 静默读取，见 §17）
- 未保存修改拦截：有未写入修改时尝试离开页面，弹「配置未保存」对话框（标题/说明按现有风格），三按钮「留在此页」「放弃并离开」「保存并离开」（保存为主色）。
- 拦截时记录用户本来要去的目标（侧栏目标页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位 M1-M10 切换）；保存/放弃后执行该目标；留在此页则关闭对话框并保留修改。
- 「保存并离开」调用页面 savePending（灯效 `backend.applyLight` / 宏 `backend.writeMacro`），成功才跳转；失败留在当前页、保留编辑与 dirty，用现有 toast 提示。
- 其它：点当前页/同宏槽位不弹窗；设备断开自动回首页不弹窗；应用/保存成功清 dirty；显式「重新读取/刷新」按钮仍为原有直接重置语义（本次未纳入 guard）。
- 规模：QML 8842 行（11 个页面文件 6182 行 + 8 个组件 1783 行 + Main.qml 861 行 + qmldir 16 行）；其余（n68.py 2519 行、backend 2912 行、app/main.py 184 行）不变；tests/run_tests.py 311 行、59 项 check。
- 59 项离线测试保持全通过；版本入口 1.89.0。

## 17. v1.90 变更（2026-11-27）

- 问题：v1.89 后每次点开宏页会闪一下全屏加载提示——进入时自动重置为设备状态需要真实读取设备宏区，触发了全局忙碌遮罩。
- 修复：新增 backend.readMacrosQuiet()（静默读取，不显示全屏遮罩；仍真实读取并重置页面，读取失败处理不变）；宏页进入时改用 loadMacros(true) → readMacrosQuiet()。
- 显式「重新读取」按钮仍走普通 readMacros()（用户主动读取，保留加载提示）。
- 灯效页进入本来就用缓存快照，无此问题；其它未保存保护行为不变。
- 规模：app/backend.py 2926 行、70 个 @Slot（新增 readMacrosQuiet Slot）；MacroPage.qml 791 行；QML 8843 行（11 个页面文件 6183 行 + 8 个组件 1783 行 + Main.qml 861 行 + qmldir 16 行）；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.90.0。

## 18. v1.91 变更（2026-11-27）

- 新增通用组件 `app/qml/components/LModal.qml`（继承 HusModal，全项目唯一弹窗外壳），注册到 `components/qmldir`。
- 图标规则（tone）：none=无图标；info=InfoCircleFilled + colorInfo；warning=ExclamationCircleFilled + colorWarning；danger=CloseCircleFilled + colorError；图标在标题左侧并与标题垂直居中。
- 副标题统一用 `description` 属性渲染（沿用 HusModal 主题默认字号/颜色/行高，不再自绘 body 文案；bodyDelegate 只放输入控件等特殊内容）；有图标时副标题与标题文字左对齐。
- 底部按钮顺序统一为 [取消 Type_Default] [次操作 Type_Default] [确认 Type_Primary]，取消在左、主操作在右且主色高亮；三按钮弹窗用于「配置未保存」：留在此页 / 放弃并离开 / 保存并离开。
- 16 个 HusModal 全部迁移为 LModal：none 3（设备名称、新建配置、重命名配置）、info 3（清理孤儿槽位、批量写入行程、恢复默认键值）、warning 8（配置未保存、高级键冲突、应用配置、应用到全部行程/死区/RT、开始录制宏清空步骤、逐键全部填充/关闭）、danger 2（删除配置、危险绑定长按恢复出厂）；输入型弹窗说明文字移入 description，body 只留输入控件。
- 所有弹窗按钮统一 `focusPolicy: Qt.NoFocus`；既有 objectName（nameDialog / unsavedGuardDialog / applyProfileDialog / orphanCleanDialog 及 unsaved 三按钮）保留。
- 规模：components/LModal.qml 178 行；components 9 个文件 1961 行；QML 8989 行（Main.qml 818 行 + 11 个页面文件 6193 行 + 9 个组件 1961 行 + qmldir 17 行）；其余（n68.py 2519 行、backend 2926 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.91.0。

## 19. v1.92 变更（2026-11-27）

- 问题：用户反馈「配置未保存」弹窗点「保存并离开」时，弹窗与后台「正在保存」的全局忙碌遮罩重叠。
- 根因：确认回调直接执行设备写入，弹窗关闭动画与忙碌遮罩同屏；ConfigPage 已有 dismissForWork 先关后写的既有模式，其余弹窗未统一。
- 修复：LModal 新增 `closeForWork()`（暂存 animationEnabled → 置 false → close() → 恢复动画）；Main.saveUnsavedAndNavigate 改为先 closeForWork 再 Qt.callLater 执行 savePending，成功再跳转、失败留页 + toast。
- 统一范围：RemapPage resetKeyConfirm/factoryBindConfirm、AdvancedPage conflictConfirm/orphanCleanConfirm、KeysPage multiTravelConfirm/allTravelConfirm/allDeadzoneConfirm/allRtConfirm、MacroPage recordConfirm、PerKeyPage bulkConfirm 均改为「确认后先无动画关闭弹窗，再在事件循环下一拍执行设备写入」；ConfigPage 原本已用该模式；AdvancedPage 冗余私有 dismissForWork 删除，统一用 LModal.closeForWork。
- 规模：components/LModal.qml 188 行；components 9 个文件 1971 行；QML 9026 行（Main.qml 822 行 + 11 个页面文件 6216 行 + 9 个组件 1971 行 + qmldir 17 行）；其余（n68.py 2519 行、backend 2926 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.92.0。

## 20. v1.93 变更（2026-11-27）

- 问题：弹窗遮罩覆盖整个窗口（含自绘标题栏），但忙碌灰遮罩只覆盖内容区、不盖标题栏，两者不一致，忙碌时标题栏按钮仍可被点击。
- 修复：BusyOverlay 由 Main content 内的普通 Item 改为 Overlay 层 `T.Popup`（parent: T.Overlay.overlay，尺寸跟随窗口），遮罩 Rectangle + 全屏 MouseArea + 居中忙碌卡片全部覆盖整个窗口（含标题栏）；忙碌期间标题栏/窗口按钮的 QML 点击被拦截。
- Main 中去掉 BusyOverlay 的 anchors.fill/z；forceVisible / textOverride / backend.busy 行为、颜色主题、旋转图标与文案保持不变；初始加载（forceVisible）也覆盖整窗。
- 验证：忙碌时标题栏像素变为遮罩混色、标题栏「首页/最大化」点击无效（idle 时有效对照）、窗口 resize 跟随、快速开关不卡、offscreen selftest / tests 通过。
- 已知限制：HusWindow 原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口（QML Overlay 拦不到原生命中），按钮点击已被拦截。
- 规模：components/BusyOverlay.qml 114 行；components 9 个文件 2023 行；QML 9077 行（Main.qml 821 行 + 11 个页面文件 6216 行 + 9 个组件 2023 行 + qmldir 17 行）；其余（n68.py 2519 行、backend 2926 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.93.0。

## 21. v1.94 变更（2026-11-27）

- 关于页版权卡文案「Apache-2.0」改为「项目许可证：Apache License 2.0」。
- 关于页按钮行新增「开源许可声明」按钮；点击打开独立 LModal（tone info，标题「开源许可声明」，约 940 宽，左侧 9 个第三方项目列表、右侧只读等宽许可证全文，可滚动，单按钮「关闭」），复用统一弹窗规范与亮/暗主题。
- 数据：backend 新增只读 Slot `licenseCatalog()`（无设备 IO），从仓库文件读取并返回 9 项：LibreLions 本项目（Apache-2.0）、PySide6/Qt for Python（LGPL-3.0，附 GPL-3.0 引用文本）、PyHuskarUI（Apache-2.0）、HuskarUI（MIT）、loguru（MIT）、colorama（BSD-3-Clause）、win32-setctime（MIT）、Python（PSF License）、LibreLions 文档（CC BY 4.0）；版本尽量用 importlib.metadata 检测，文件缺失时给提示不抛错。
- 文件：新增 `licenses/colorama-BSD-3-Clause.txt`、`licenses/win32-setctime-MIT.txt`、`licenses/Python-PSF-LICENSE.txt`（licenses/ 现共 8 份文本）；THIRD_PARTY_NOTICES.md 增加 colorama 条目、补齐 win32/Python 文件引用，并注明应用内许可窗口展示这些文本。
- 取舍：调研过网上现成 Qt/QML 许可展示组件，未找到许可兼容（MIT/Apache/BSD）且可直接嵌入、无 KDE/Silica/WebEngine 依赖的项目（最接近的 Mozilla VPN 为 MPL-2.0 且需重写其自研组件），因此采用最小实现：Qt/HuskarUI 现有组件 + 仓库许可证文本。
- 规模：app/backend.py 3003 行、71 个 @Slot（新增 licenseCatalog）；SettingsPage.qml 534 行；QML 9249 行（Main.qml 821 行 + 11 个页面文件 6388 行 + 9 个组件 2023 行 + qmldir 17 行）；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.94.0。

## 22. v1.95 变更（2026-11-27）

- 关于页（SettingsPage aboutCard）新增醒目声明：「本软件使用 Qt / PySide6（© The Qt Company Ltd. 及贡献者，LGPL-3.0，动态链接）。随包分发的 Qt/PySide6 共享库保持为独立可替换文件，可用接口兼容版本替换；完整许可证全文与源码获取方式见「开源许可声明」。」
- 开源许可声明的 Qt/PySide6 条目正文前增加「合规提示（LGPL-3.0 动态链接）」块：库及其使用受 LGPL-3.0 约束、共享库独立可替换、The Qt Company Ltd. 及贡献者版权声明、LGPL-3.0+GPL-3.0 全文、Qt 许可与源码获取链接（qt.io/qt-licensing、code.qt.io）；对应 LGPLv3 §4 的 a/b/c/d1 要点（非法律意见）。
- THIRD_PARTY_NOTICES.md §1 合规要点扩充：分发包需带 LICENSE/licenses/THIRD_PARTY_NOTICES；onedir 不用 onefile；应用内需有醒目声明与版权/许可/源码指引；不得加限制修改/替换 Qt 库或反向调试的条款。
- 其它许可条目不变；无设备 IO。
- 规模：app/backend.py 3017 行（71 个 @Slot）；SettingsPage.qml 542 行；QML 9257 行（Main.qml 821 行 + 11 个页面文件 6396 行 + 9 个组件 2023 行 + qmldir 17 行）；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行、licenses/ 8 份）不变。
- 59 项离线测试保持全通过；版本入口 1.95.0。

## 23. v1.96 变更（2026-11-27）

- 背景：用户指出 PySide6 自身开放三种许可选项，本项目需明确说明。已核实本机 PySide6-Essentials 6.12.0 与 shiboken6 6.12.0 的 METADATA 许可字段均为「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」（另有 Qt 商业许可）。
- 关于页 LGPL 声明更新为：PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 LGPL-3.0 并按动态链接使用；Qt 库按 LGPL-3.0 使用；共享库独立可替换；完整全文与源码指引见许可窗口。
- 开源许可窗口 Qt/PySide6 条目正文前的合规提示块列出三种选项（LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only）与本项目选择（LGPL-3.0），并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文；catalog 许可字段显示「LGPL-3.0 / GPL-2.0 / GPL-3.0（选 LGPL-3.0）」。
- 新增 `licenses/GPL-2.0.txt`（官方 SPDX GPL-2.0-only 文本，17,337 字符）；licenses/ 现有 9 份文本。
- THIRD_PARTY_NOTICES §1：许可证行改为三选一列表（说明本项目选 LGPL-3.0），随附文件补 GPL-2.0，合规要点第 1 条注明三选一选择；其余不变。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 542 行；QML 9257 行（Main.qml 821 行 + 11 个页面文件 6396 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.96.0。

## 24. v1.97 变更（2026-11-27）

- 版权措辞：Qt/PySide6 版权结构复杂，不再写「归 The Qt Company Ltd. 及贡献者所有」；关于页声明、许可窗口 Qt 条目正文、THIRD_PARTY_NOTICES 均改为「PySide6 / Qt for Python 及所使用的 Qt 库的版权归各自的著作权人所有，详见其源码文件头部声明」。
- 许可列表 license 字段精简：Qt 条目由「LGPL-3.0 / GPL-2.0 / GPL-3.0（选 LGPL-3.0）」改为「LGPL-3.0 / GPL-2.0 / GPL-3.0」，选择说明只保留在右侧正文合规块（避免列表行显示不全）。
- 许可窗口右侧文本区新增右键上下文菜单：直接用 PyHuskarUI 自带 HusContextMenu（未自绘 UI，默认小号样式）；右键弹出「复制 / 全选」；无选中时复制置灰，已是全选状态时只显示「复制」；复制写入剪贴板、全选可用；菜单夹取在文本区内；左侧框选/滚动/Esc 关闭不受影响（persistentSelection 保持选区）。
- 无设备 IO；其它行为不变。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 607 行；QML 9322 行（Main.qml 821 行 + 11 个页面文件 6461 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.97.0。

## 25. v1.98 变更（2026-11-27）

- 许可窗口右侧文本选中文字：亮色模式反转为白色 #ffffff（叠在品牌主色 60% 选区上提高可读性）；暗色模式保持主题默认选中文字色（#f3f3f3，非纯白）。绑定：`colorSelectedText: HusTheme.isDark ? licenseTextArea.themeSource.colorTextSelected : "#ffffff"`。
- 文本区边框：始终为对应亮/暗主题的灰色（亮 #26000000、暗 #26f3f3f3，即 `HusTheme.Primary.colorBorder`），hover/focus/选中文本时不再变主题主色；覆盖 `borderBg` 为 `HusBorder { color: HusTheme.Primary.colorBorder }`。
- 选区底色、右键菜单（复制/全选/全选后仅复制）、左键框选、滚动、Esc 均不变；验证：亮色选中文字纯白像素 / 暗色 0 纯白、亮暗 border 前后一致且 ≠ colorPrimary、右键菜单回归正常。
- 无设备 IO；其它行为不变。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 615 行；QML 9330 行（Main.qml 821 行 + 11 个页面文件 6469 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.98.0。

## 26. v1.99 变更（2026-11-27）

- 问题：许可窗口右侧文本区向下滚动后，点击左侧另一许可证条目，右侧显示不全或空白。
- 根因：`HusTextArea.scrollToBeginning()` 只把内部 TextArea 的 cursorPosition 设为 0，不会重置其内部 T.ScrollView/Flickable 的 contentY；旧滚动偏移残留，换文本后视口停在旧位置/内容之外。另有 text === body 早退：两个条目文本完全相同时（本项目 Apache 与 PyHuskarUI Apache 文本相同）直接跳过，连光标都不复位。
- 修复（仅 SettingsPage licenseBody）：1) shownEntryIndex 守卫——同一条目重复调用跳过（不把用户手动滚动拉回），不同条目即使文本相同也照常切换；2) resetTextScroll() 从 licenseTextArea.textArea 沿 parent 链（最多 8 层）找到带 contentY 的 ScrollView/Flickable 并置 0；3) showEntry 顺序：先复位旧文本滚动 → 清空+赋新文本 → scrollToBeginning → Qt.callLater 布局完成后再复位一次兜底；4) applyCatalog 打开时 shownEntryIndex=-1，保证首项从顶部展示。
- 验证：长→短、短→长、同长度条目、连续切换、真实点击左侧行、重开弹窗后 contentY 均为 0 且首行渲染；切换后 1 秒内手动滚动不被拉回；右键菜单/复制/全选/左键框选/亮暗选中文字/灰边框回归正常；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 已知限制：offscreen 软件渲染偶见一帧不重绘（数据正确），真实 GPU 窗口预期正常。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 648 行；QML 9363 行（Main.qml 821 行 + 11 个页面文件 6502 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.99.0。

## 27. v1.100 变更（2026-11-27）

- 问题：v1.99 在用户真机仍复现白屏（librelions 拉到底立刻切 PyHuskarUI 白屏；PyHuskarUI 滚一点切 HuskarUI 同样），本轮彻底修复。
- v1.99 根因修正：真实 Windows 窗口诊断发现 HusTextArea 内部结构是 T.ScrollView → contentItem 才是 QQuickFlickable；T.TextArea 的直接 parent 是 ScrollView，真正的 Flickable 不在 parent 链上，所以 resetTextScroll 沿 parent 链找 contentY 实际是空操作（offscreen 偶发 contentY=0 是内容高度变化自动 clamp 的假象）；且「滚动态换 text」在 Qt 渲染层不可靠，即使 contentY=0 旧实例仍可能保留白屏帧。
- 修复方案（仅 SettingsPage，最小可靠）：每次切换条目用 Loader 销毁并重建 HusTextArea（切换 active=false → Qt.callLater active=true，新实例 text 绑定 pendingText），新实例天然 contentY=0、无 flick/滚动/渲染残留；同一条目重复调用跳过（保留用户滚动），不同条目即使文本相同也重建；打开弹窗首项同样重建。右键菜单/复制/全选改从当前 Loader.item.textArea 取；亮色白字/暗色默认/灰边框/左键框选/滚动/Esc 全部保留。
- 真实 Windows 窗口验证（非 offscreen）：用户两个复现场景均从白屏变为正常显示（右侧文本像素 1058/1484，contentY=0、首行在顶部）；长→短、短→长、连续 0→8→2→5→1 切换均 PASS；右键菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 说明：重建瞬间可能有短暂空白/一帧过渡，实测很快恢复；如仍有明显闪烁可再优化。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 648 行；QML 9363 行（Main.qml 821 行 + 11 个页面文件 6502 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.100.0。

## 28. v1.101 变更（2026-11-27）

- 问题：长许可证切换重建时加载稍慢，会看到白闪/空白。
- 加载占位：文本区中间无边框、无背景卡片的小号「加载中…」（HusIcon.LoadingOutlined 18px 主色旋转 + HusText 12px colorTextTertiary），占位在重建期间显示，至少 80ms（避免一闪而过）。
- 淡入：新 HusTextArea 查看器 opacity 0→1，160ms OutCubic（HusTheme.animationEnabled 时；关闭动画直接显示）；旧实例先销毁、新实例淡入，避免双影。
- 状态机：loading / viewerOpacity / fadeIn / loadGeneration；快速连续切换用代次校验丢弃旧 Timer；showText 立即隐藏旧文本、显示占位。
- 保留每次切换重建查看器、同条目跳过、不同条目即使同文本也重建、右键菜单/复制/全选、亮色白字/暗色默认/灰边框、左键框选/滚动/Esc。
- 真实 Windows 窗口验证：场景1 librelions 拉到底→PyHuskarUI：t0/t50ms 占位可见、viewerOpacity=0、非底色像素约 62；t300ms 占位隐藏、opacity=1、darkPx=2469、contentY=0；场景2 同理 PASS；长→短/短→长（qt 9.5 万字符重建约 0.1s）/连续切换均 PASS；菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。占位+淡入总过渡约 0.24–0.34s。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 733 行；QML 9448 行（Main.qml 821 行 + 11 个页面文件 6587 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.101.0。

## 29. v1.102 变更（2026-11-27）

- 下拉框清除审计：全项目 16 个 HusSelect（此前 grep 的 18 行含 README 两处描述），按「空状态是否合法」分类：
  - 保留 ×（8 个，空/未选是合法状态，业务有 -1/空处理）：AdvancedPage 的 MT 单击目标、MT 按住目标、DKS 动作 0-3（4 个，placeholder 空）、TGL 切换目标、MacroPage 的宏步骤按键；
  - clearEnabled:false（8 个，禁用后组件只显示向下箭头，不再出现 ×）：AdvancedPage 高级键类型、SOCD 模式、宏编号 M1-M10；KeysPage 轴体型号；MacroPage 步骤方向；PerformancePage 轮询率、防抖等级；SettingsPage 语言（仅简体中文）。
- 额外修复：HusSelect 用户点选/清除后 currentIndex 绑定会断开，切换按键时下拉框不再跟随页面状态；AdvancedPage 新增 id 与 syncFormSelects()，在 refreshSelected 末尾命令式回写（配合原有守卫，不反触发保存/死循环）。
- SettingsPage 界面设置：删除原 5 个 HusButton（主题：浅色/深色/跟随系统；配色：跟随系统/自定义），改为两个 HusSegmented：主题 3 段（宽 330，value 0/1/2）、配色 2 段（宽 240，system/custom），均 block:true 让每段等宽铺满控件；currentIndex 与 HusTheme.darkMode / themeBridge.accentMode 双向同步（外部标题栏/系统主题变化回写选中态且不重复保存；用户点击才调用 saveThemeMode/setAccentMode 一次）；LColorPicker 保留在配色段右侧，仅自定义模式可用；语言下拉保留并 clearEnabled:false。
- 验证：16 个控件 8/8 分类；组件级真窗验证禁用后 indicator 一直是 DownOutlined、启用时出现 × 且清除后状态同步；Settings 分段选择器用 offscreen harness 实测点击主题中段→currentIndex=1、saveThemeMode(1)，点击配色右段→currentIndex=1、setAccentMode('custom')，外部状态变化能回写选中态；qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；未写设备。注：ui-settings.json 已确认恢复为 themeMode=0/custom/#722ed1。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 776 行、AdvancedPage.qml 1192 行；QML 9530 行（Main.qml 821 行 + 11 个页面文件 6669 行 + 9 个组件 2023 行 + qmldir 17 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.102.0。

## 30. v1.103 变更（2026-11-27）

- 清除 × 命中区加大（LSelect）：新增 components/LSelect.qml（继承 HusSelect），在控件右侧加透明命中层（整行高度、宽约 30px/按控件宽度自适应），仅在有值且悬停时生效，点击行为与原清除一致（currentIndex=-1 + clickClear）；已替换 8 个可清除下拉（AdvancedPage MT 单击/按住、DKS 动作 0-3、TGL 目标；MacroPage 步骤按键）。8 个不可清除下拉保持 clearEnabled:false 只显示箭头。
- AdvancedPage DKS 区间 1-4 格删除常驻外框：未选中透明（无 border/无灰底），选中或拖选时显示主色块 + 白色数字；拖选逻辑不变。
- MacroPage 每次进入页面时先把选中槽位重置为 M1，再做进入时的静默重读/重置步骤；返回宏页不再停留在上次选中的 M2-M10。
- 分段选择器配色（LSegmented）：新增 components/LSegmented.qml（继承 HusSegmented）：轨道背景用 colorFillSecondary（亮色比卡片深一点的灰，暗色为淡灰），选中胶囊用主题强调色 colorPrimary、文字白色；SettingsPage 的主题/配色两个分段选择器改用 LSegmented，交互/双向同步不变。
- 验证：qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；真实 Windows 窗口 harness 验证 LSelect：hover 后右侧 30px 命中层出现，点击控件右侧 12px 处 currentIndex 变 -1 且 clickClear 触发 1 次；LSegmented 亮/暗截图显示灰色轨道 + 紫色选中胶囊，点击/外部同步正常；无设备 IO。
- 规模：app/backend.py 3028 行（71 个 @Slot）；SettingsPage.qml 776 行、AdvancedPage.qml 1189 行、MacroPage.qml 801 行；components 11 个文件 2125 行（新增 LSelect 43 行、LSegmented 59 行）；QML 9632 行（Main.qml 821 行 + 11 个页面文件 6667 行 + 11 个组件 2125 行 + qmldir 19 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.103.0。

## 31. v1.104 变更（2026-11-27）

- DKS 区间 1-4 格恢复浅灰底（colorFillQuaternary），只去掉常驻边框（border.width=0）；选中/拖选仍是主色块 + 白字。
- 配色分段选择器从 2 段改为 3 段：默认紫 / 跟随系统 / 自定义。选「默认紫」把主色设为 #722ED1（ThemeBridge 新增 default 模式并持久化到 ui-settings.json 的 accentMode="default"；ui_settings 校验允许 default）；选「跟随系统」= system；选「自定义」= custom 且颜色选择器可用。
- 自定义取色器改为「关闭后提交」：LColorPicker 新增 committed(color) 信号（仅 popup 关闭时发出）；拖动只改面板不重算主题，关闭取色器后才调用 themeBridge.setCustomAccent，避免拖动一下界面就卡。
- 主题/配色切换加「应用中…」遮罩：Main 新增 applyAppearance(action)——先显示 BusyOverlay（showSpinner=false、textOverride="应用中…"、全窗遮罩），30ms 让遮罩绘制后执行 HusTheme.darkMode / setAccentMode / setCustomAccent 等重算，40ms 后关闭；SettingsPage 主题/配色及标题栏主题按钮都改走该路径，避免应用主题时界面像卡死；初始加载仍保留转圈。
- 验证：qmllint 0 syntax（Main/BusyOverlay/LColorPicker/Settings/AdvancedPage）；tests 59 PASS；offscreen selftest 通过；ThemeBridge default 模式单测（临时 LOCALAPPDATA）：default→#722ed1 且持久化 accentMode=default，system/custom 切换正常；真实 ui-settings.json 未被测试修改（仍 themeMode=0、custom/#722ed1）；无设备 IO。
- 规模：app/backend.py 3028 行（71 个 @Slot）；Main.qml 861 行、SettingsPage.qml 799 行、AdvancedPage.qml 1190 行；components 11 个文件 2138 行；QML 9709 行（Main.qml 861 行 + 11 个页面文件 6691 行 + 11 个组件 2138 行 + qmldir 19 行）；theme_bridge.py 88 行、ui_settings.py 80 行；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.104.0。

## 32. v1.105 变更（2026-11-27）

- 回归原因：v1.104 的 BusyOverlay showSpinner 绑定为 window.initialLoading，导致除初始加载外的所有忙碌遮罩（设备读取/写入等）都丢失转圈。
- 修复：Main.qml 中 BusyOverlay 改为 showSpinner: !window.applyingAppearance || window.initialLoading，即：主题/配色「应用中…」→ 无转圈（applyingAppearance 且非 initialLoading）；设备读写等常规忙碌 → 有转圈（applyingAppearance=false）；初始加载「正在读取设备配置…」→ 有转圈（initialLoading=true）。
- 其余遮罩样式/文案/全窗覆盖/点击拦截不变。验证：qmllint Main 0 syntax、tests 59 PASS、offscreen selftest 通过；无设备 IO。
- 规模：app/backend.py 3028 行（71 个 @Slot）；Main.qml 862 行；QML 9710 行（Main.qml 862 行 + 11 个页面文件 6691 行 + 11 个组件 2138 行 + qmldir 19 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.105.0。

## 33. v1.106 变更（2026-11-27）

- 最小窗口拖拽修复：原实现把拖拽 MouseArea 放在每行 delegate 的拖动列里，小窗口自动滚动时该行 delegate 会被 ListView 回收/裁剪，MouseArea 随之 canceled。改为 ListView 外包 Item，在列表视口左侧拖动列加固定透明命中层（不随 delegate 回收），按下时按 contentY + mouse.y（行高 44）计算行号，移动/释放都由该层处理；自动滚动/拖拽 ghost 逻辑不变。
- 拖拽后定位：finishStepDrag 记录插入下标，model 更新/forceLayout 后 Qt.callLater 调 stepList.positionViewAtIndex(insertedIndex, ListView.Center)，定位到插入位置附近而不是回到顶部。
- 「清空该宏」改为「清空列表」：只清空当前编辑列表（steps=[]、refreshDirty），不调用 backend.clearMacro；toast 提示「列表已清空，要保存再点一下」；保存宏时才真正写设备。
- 验证：qmllint MacroPage 0 syntax；tests 59 PASS；offscreen selftest 通过；临时 harness（MacroPage + fake backend，30 步，1120×720）验证 finishStepDrag 后 contentY=782（列表高 538，定位到插入点而非 0）、clearMacro 后 steps=0 且 dirty=true；无设备 IO。
- 规模：app/backend.py 3028 行（71 个 @Slot）；MacroPage.qml 834 行；QML 9743 行（Main.qml 862 行 + 11 个页面文件 6724 行 + 11 个组件 2138 行 + qmldir 19 行）；licenses/ 9 份；其余（n68.py 2519 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.106.0。

## 34. v1.107 变更（2026-11-27）

- 优化宏页「清空列表」toast 文案：旧「列表已清空，要保存再点一下」→ 新「已清空编辑列表（未写入设备），点「保存宏」后生效」。
- 语义不变：仍只清空本地编辑列表、不写设备；点「保存宏」后才写入设备。
- 无设备 IO；无其他行为变化。
- 59 项离线测试保持全通过；版本入口 1.107.0。

## 35. v1.108 变更（2026-11-27）

- 协议来源：官方 webdriver bundle 中 FactoryDataReset 命令 = 0xEE，空 payload；已用 n68 帧格式验证 55 EE 00 00 ...（checksum 正确），无需 USB 抓包（本机无 USBPcap/Wireshark，官方 bundle 已足够）。
- 实现：CLI python n68.py factory-reset 默认 dry-run；--apply 会先读取完整配置并保存 pre-restore 备份，再发送 0xEE。backend 新增 factoryReset slot（先备份、再发送、等待设备恢复、刷新状态，返回 saved 路径）。GUI 配置页底部新增「危险操作」卡片（红色标题），「恢复出厂设置」按钮只在设备连接时可用；点击弹 danger LModal 二次确认，文案说明会清空全部配置并可能清除校准数据、不可撤销、执行前自动备份。（v1.108.1 起卡片改为普通底色、正常标题、固定红色强调与两步确认，见 §36）
- 真机验证（用户明确授权发送一次）：设备回复 aa ee ...；复位后 func（灯效等）与 travel 块、macro 块被重置，info 仍正常；复位前 cal status 显示 19 个键 calibrated；复位后 cal_get 无回复（固件 0xAA 本就不支持读取），而 cal status 的 debug reports 只在按键时产生，本次采样未按键，不能据此判断校准是否被清除；校准状态未验证；配置可备份还原，但校准数据不可读不可备份。
- 复位前完整备份：backups/FACTORY-TEST-before-20261127-202317.json，以及设备端 pre-restore 备份 %LOCALAPPDATA%/LibreLions/pre-restore/pre-restore-*.json；当前设备处于出厂默认状态，待用户决定是否恢复配置/重新校准。
- 规模：app/backend.py 3066 行（72 个 @Slot，新增 factoryReset）；n68.py 2557 行（29 个 CLI 子命令，新增 factory-reset）；ConfigPage.qml 599 行；QML 9809 行（Main.qml 862 行 + 11 个页面文件 6790 行 + 11 个组件 2138 行 + qmldir 19 行）；licenses/ 9 份；其余（app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.108.0。

## 36. v1.108.1 变更（2026-11-27）

- 卡片：背景从灰底 colorFillQuaternary 改为普通卡片色（亮色 #ffffff、暗色 colorBgContainer），保留细边框；主标题从「危险操作」/主题红改为「恢复出厂」、正常标题色 colorTextPrimary；说明文案改为「恢复出厂会清空键盘全部配置…并清除校准数据；操作不可撤销。执行前会自动保存一份完整配置备份到本机。」（v1.108.2 起卡片改透明背景、按钮改小号全称「恢复出厂设置」，见 §37）
- 强调色固定红：恢复出厂按钮、两个确认弹窗的图标和确认按钮都用固定 #E5484D（hover #F06A6A / active #C93C42，白字），不跟随主题强调色。
- 两步确认：点卡片按钮先弹「恢复出厂设置」说明弹窗（红色「继续」/「取消」）；点继续再弹第二个弹窗，标题「二次确认」，说明「清空之后，校准数据不可从备份中应用，是否真的要恢复出厂？」，按钮为红色「确认恢复」/「取消」；只有第二步确认才调用 backend.factoryReset。
- 验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过；临时 QML harness 实际打开页面并点按钮验证：卡片白色、按钮/图标/确认按钮均为 #E5484D、第一弹窗出现、继续后第二弹窗标题/文案正确；无设备 IO。
- 规模：ConfigPage.qml 680 行；QML 9890 行（Main.qml 862 行 + 11 个页面文件 6871 行 + 11 个组件 2138 行 + qmldir 19 行）；其余（n68.py 2557 行、app/backend.py 3066 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.108.1。

## 37. v1.108.2 变更（2026-11-27）

- 卡片背景由普通卡片色改成 transparent（保留 colorBorder 细边框）。
- 卡片按钮改 sizeHint: "small"，按钮文案改为全称「恢复出厂设置」（原来短文案「恢复出厂」）；红色固定强调不变。
- 其余两步确认/弹窗/红色强调逻辑不变；验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过。
- 规模：ConfigPage.qml 681 行；QML 9891 行（Main.qml 862 行 + 11 个页面文件 6872 行 + 11 个组件 2138 行 + qmldir 19 行）；其余（n68.py 2557 行、app/backend.py 3066 行、app/main.py 184 行、tests 311 行）不变。
- 59 项离线测试保持全通过；版本入口 1.108.2。

## 38. v1.109.0 变更（2026-11-27）

- HID 长操作后台线程化（P1-4）：app/backend.py 新增单 QThread + worker QObject（_HidOpWorker），把 applyPerf / factoryReset 的阻塞 HID 体（写轮询率等待重枚举、恢复出厂备份+0xEE+等待+回读）放到后台线程；新增 applyPerfAsync / factoryResetAsync（立即返回 pending）、operationStarted / operationFinished 信号；QML PerformancePage 改调 applyPerfAsync，ConfigPage.doFactoryReset 改调 factoryResetAsync 并用 operationFinished 收尾；主线程 busy 遮罩/阶段文案持续更新，n68 observer 跨线程用 ioActivityChanged 队列信号转主线程；同步 applyPerf/factoryReset 保留兼容；backup/restore 仍同步（GUI 未调用）。验证：fake 慢操作 1.86s/2.66s 期间主线程 40/57 次心跳、最大间隔 <60ms，失败/重复触发/关闭线程均通过，无跨线程 Qt 警告；评审后加固：worker 结果 dict/emit 异常也回传失败结果不卡死、shutdown 清理在途 async/busy 状态、移除未使用的 asyncStageChanged 死信号。
- 跨进程设备锁（原 P2 提前做）：n68.py 新增 Windows 命名 mutex（Global\LibreLions-NANO68-DeviceLock-v1，env 可覆盖；Hid 与 Nano68 会话获取/释放，默认 4s 超时抛 DeviceBusyError，崩溃自动 abandoned 释放，同线程可重入）；CLI/GUI 同时操作时后者等待/超时并给明确提示（官方网页驱动不经过本锁，无法自动检测）。验证：跨进程超时 0.7/8.6s、崩溃 0.08s 释放、同进程重入、CLI info 失败信息清晰；GUI 进程设 N68_DEVICE_LOCK_TIMEOUT=1.0（避免主线程无遮罩冻结 4s，CLI 默认 4s）；离线测试新增 3 项锁回归；未写设备。
- P1-C 回归：tests/run_tests.py 新增 40 项（parse_reply/parse_debug_frame fuzz、build_frame 边界、load_dump 12 项、orphan_slots 5 项、collect_all 5 项）与 3 项设备锁自动回归（同线程重入、跨进程争用超时、子进程退出后可获取），总 59→102 PASS；app/main.py 新增 --shots-dark，--shots 增加设置页/关于/许可（现浅色 14 页 + 暗色 14 页）；新增 tests/visual_check.py（37 图/14 对，检查尺寸/非空白/亮暗差异，PASS）；docs/ui-*.png 已更新（含 settings/about/license 与 dark 版本），ui-main.png 已用最新 UI 重新生成；shots 不写用户 ui-settings.json（当前仍 custom/#722ed1/themeMode0）。
- 规模：n68.py 2800 行；app/backend.py 3390 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 243 行；QML 9904 行（Main 862 + 11 页面 6885 + 11 组件 2138 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/visual_check.py 186 行；docs/ui-*.png 37 张（14 浅 + 14 暗 + 状态图）；licenses/ 9 份。
- 已知剩余：P1-5 打包/CI 暂缓；普通 HID 读写（非长操作）仍在主线程；backup/restore 仍同步（GUI 无入口）；官方网页驱动不参与设备锁；async 自动化覆盖仍限于 fake harness（设备锁有 3 项离线回归）；视觉检查为结构级 smoke 而非 golden；设备仍为手动恢复后状态，BASELINE-FACTORY 与校准未验证结论不变。
- 102 项离线测试全通过；版本入口 1.109.0。

## 39. v1.109.1 变更（2026-11-27）

- 键盘底部行真实排列不留空：app/layout.json 中 SPACE 宽度 6u→7u，RAlt x9→10、@FN x10→11、RCtrl x11→12，方向键保持 13/14/15；底行 16 列全部覆盖、无空洞。所有键盘形象（KeysPage/RemapPage/TestPage/DeviceLanding）均由该 layout 驱动，统一生效。
- 设备页空状态（未找到兼容键盘）内容整体上移：DeviceLanding 空状态 ColumnLayout 增加 anchors.verticalCenterOffset: -24，使连接提示视觉居中（键盘图形偏重）。已知：设备在线时无法进入空状态，空状态具体像素未截图验证；布局数据已校验 16 列无洞。
- 截图已按新布局重新生成：--shots 浅色 14 页（含设置/关于/许可）、--shots-dark 暗色 14 页，ui-main.png 也已用 --selftest 重生成；visual_check 37 图/14 对仍 PASS。
- 用户 ui-settings.json 保持 custom/#722ed1/themeMode=0（截图/自检不写盘；期间观察到一次 themeMode 异常后已恢复 0，以当前文件为准）。
- 规模：app/layout.json 447 行；DeviceLanding.qml 502 行；components 11 个文件 2140 行；QML 9906 行（Main 862 + 11 页面 6885 + 11 组件 2140 + qmldir 19）；其余（n68.py 2800 行、app/backend.py 3390 行、app/main.py 243 行、tests/run_tests.py 923 行）不变。
- 102 项离线测试全通过；版本入口 1.109.1。

## 40. v1.110.0 变更（2026-11-27）

- 语言设置：设置页「语言」下拉由 i18n 桥驱动（简体中文默认 / English 两项）；选择后保存到 %LOCALAPPDATA%/LibreLions/ui-settings.json 的 uiLanguage（保留 accentMode/customAccent/themeMode），需重启应用生效（设置页语言行下方常驻提示 + 切换成功 toast）；（v1.110.1 起改为立即自动重启并修复英文布局，见 §41）app/main.py 启动时在加载 QML 前按语言安装 QTranslator：zh_CN 用中文源字符串，en_US 加载 app/translations/librelions_en_US.qm（缺文件只 warning 并保持中文）。
- 实现：Qt 标准 qsTr/QTranslator/lupdate/lrelease；QML 493 处中文字面量包 qsTr；backend.py 426 处用户可见字符串包 T()（新增 app/i18n.py helper，Qt 上下文 Backend）+ 23 个 n68.py 动态标签 seed；QML 共 9950 行（SettingsPage 843 行）。
- 翻译文件：app/translations/librelions_en_US.ts 762 条 message（4266 行，0 unfinished），librelions_en_US.qm 约 91.6 KB；tools/build_i18n.py 支持 --extract/--compile/默认 extract+compile，自动从 QML lupdate + Python T() 提取并保留已有翻译。
- 测试：tests/run_tests.py 102 PASS（不变）；新增 tests/i18n_check.py 15 项全部 PASS（语言隔离加载、T 翻译、backend 动态标签/keyOptions 全英文、TS 762 条无未完成/无中文残留、跨上下文分组一致、QML CJK 全部 qsTr）；全量 qmllint 0 syntax；visual_check 37 图/14 对 PASS；中文 docs 截图按默认中文重新生成（English 模式人工看过 keys/settings/advanced/config/test/remap/macro/lighting/perkey/calibration/about）。
- 规模：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 253 行；app/i18n.py 366 行；tools/build_i18n.py 326 行；QML 9950 行（Main 862 + 11 页面 6929 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4266 行/762 条；docs/ui-*.png 37 张（中文默认）；licenses/ 9 份。
- 已知限制：只做 zh_CN/en_US；语言切换需重启（设置页提示）；n68 CLI 仍中文；backend 日志与缺失许可证兜底文案仍中文（非主 UI）；动态数量文案暂用 key(s)/slot(s) 简化；英文截图未入 docs（docs 截图保持中文默认）。
- 102 项离线测试 + 15 项 i18n check 全通过；版本入口 1.110.0。

## 41. v1.110.1 变更（2026-11-27）

- 英文 Travel/KeysPage 右栏截断修复：轴体行改为「轴体下拉一行 + 应用轴体按钮另起一行占满宽度」；断触优化说明加 wrapMode；三个批量按钮改成 Flow 自动换行。QML 几何检查右栏 width=380、无可见子项溢出；英文选中 3 键正常。
- 改键页英文模式切分类（如 System）列表消失修复：根因是运行时切换语言后 backend.keyOptions 仍缓存中文 group，而 QML 标签已英文，过滤匹配不上。现在语言切换后自动重启应用（新进程重新导入 backend/QML，语言一致）；实测全新 English 启动下 Remap 切 System 分类有 25 个选项，group 翻译与 backend 完全一致。
- 设置页语言切换改为立即自动重启：保存 uiLanguage → 释放 QLockFile 单实例锁 → QProcess.startDetached 拉起新的 python -m app（打包版为 exe，工作目录项目根）→ 当前进程退出；新进程读取保存语言并正常启动到主页。设置页原「需重启/手动重启」提示行已删除；若拉起失败则 toast「自动重启失败，请手动重新启动 LibreLions。」（已翻译）。重启会回到主页（用户要求）。
- 翻译：762 条 message / 0 unfinished（qm 91618 字节）；替换了旧的手动重启提示条目。tests/run_tests.py 102 PASS；tests/i18n_check.py 15 项 PASS；visual_check 37 图/14 对 PASS；全量 qmllint 0 syntax；中文 docs 截图按新设置页重新生成。
- 规模：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 295 行；app/i18n.py 383 行；tools/build_i18n.py 326 行；KeysPage.qml 868 行、SettingsPage.qml 830 行；QML 9944 行（Main 862 + 11 页面 6923 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4264 行/762 条；docs/ui-*.png 37 张。
- 已知限制：语言切换立即重启回主页（不保留当前页）；自动拉起失败时保留手动重启提示；仅 zh_CN/en_US；n68 CLI / backend 日志 / 缺失许可证兜底仍中文；英文截图未入 docs。
- 102 项离线测试 + 15 项 i18n check 全通过；版本入口 1.110.1。

## 42. v1.110.2 变更（2026-11-27）

- 根因：应用退出/重启时 Python 先销毁了 QML context 对象（backend/themeBridge/i18n），QML 引擎还活着，所有绑定各求值一次 null，于是产生 SettingsPage.accentMode/customAccent、TestPage.testLayout、SettingsPage.appVersion、ConfigPage/Main/DeviceLanding.deviceName、DeviceLanding.officialImageUrl、Main.deviceId、BusyOverlay.busy 等一次性警告；只发生在退出/重启，不影响运行。
- 修复：app/main.py 新增 aboutToQuit 的 teardown_qml()，先 close 根窗口、deleteLater/DeferredDelete 销毁 QML 引擎，此时 backend/themeBridge/i18n 仍存活；然后再执行 backend.shutdown。关闭期若仍有 QML 警告降级为 DEBUG（日志文件不再出现 WARNING）。
- 验证：--selftest 与 --shots 全流程日志中 QML: 警告数均为 0（修复前 selftest 可稳定复现 12 条）；语言切换自动重启正常；tests 102 PASS；i18n_check 15 PASS；visual 37 图/14 对 PASS；QML 全量 qmllint 0 syntax。中文 docs 截图已重新生成；用户当前 uiLanguage=en_US 设置未被截图流程改动。
- 无 UI 变化，仅日志/退出顺序；app/main.py 从 295 行增至 323 行。
- 规模：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）；app/main.py 323 行；app/i18n.py 383 行；tools/build_i18n.py 326 行；KeysPage.qml 868 行、SettingsPage.qml 830 行；QML 9944 行（Main 862 + 11 页面 6923 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4264 行/762 条；docs/ui-*.png 37 张。
- 102 项离线测试 + 15 项 i18n check 全通过；版本入口 1.110.2。

## 43. v1.110.3 变更（2026-11-28）

- 同语言选择 no-op：SettingsPage.applyLanguage 先比较 code === i18n.language 直接忽略；I18n.setLanguage 在 canonical == 当前语言时提前返回 {changed:false}，不保存文件、不安装 translator、不重启，避免无谓加载与动作。
- 切换语言保留配色：原 setLanguage 会立即 install_translator + engine.retranslate()，重译 SettingsPage 的 LSegmented 模型时触发 accentSegmented.onCurrentIndexChanged，误把 accentMode 保存成 custom（UI 显示自定义 #722ED1）。现语言切换不再现场 retranslate：只保存 uiLanguage → SettingsPage 调 restartApplication 自动重启，新进程按持久化设置加载，配色字段保持不变。临时 settings harness 验证切换前后 accentMode 保持 default；用户当前已恢复 default（customAccent #722ed1、themeMode 0、uiLanguage zh_CN）。
- 回归：tests/i18n_check.py 增加 2 项（同语言选择是真正 no-op（文件字节不变）、切换语言保留 accentMode），总 15→17 全 PASS；tests/run_tests.py 102 PASS；visual 37 图/14 对 PASS；全量 qmllint 0；中文 docs 截图重新生成（默认紫选中）。
- 规模：app/i18n.py 400 行、app/main.py 323 行、tests/i18n_check.py 157 行/17 项；QML 9950 行（Main 862 + 11 页面 6929（SettingsPage 836）+ 11 组件 2140 + qmldir 19）；backend 3420、n68 2800、TS 4264/762、QM 91618 字节、docs/ui 37 张不变。
- 行为：切换语言一定重启到主页；旧 UI 不再先局部变英文再退出；同一语言不重启。
- 102 项离线测试 + 17 项 i18n check 全通过；版本入口 1.110.3。

## 44. v1.110.4 变更（2026-11-28）

- 问题：窗口最小、灯效页内容可滚动时，若上一次滚到下面，重新进入页面仍停在旧滚动位置。
- 修复：LightingPage.qml 的 onVisibleChanged（visible=true）在 syncFromDev/清 dirty 之后增加 if (pageFlick) pageFlick.contentY = 0。
- 无 UI/截图变化；验证：qmllint LightingPage 0 syntax、tests/run_tests.py 102 PASS、tests/i18n_check.py 17 PASS、全量 qmllint 0、无设备写入。
- 规模：LightingPage.qml 555 行；11 个页面文件 6932 行；QML 9953 行（Main 862 + 11 页面 6932 + 11 组件 2140 + qmldir 19）；其余（n68.py 2800 行、app/backend.py 3420 行、app/main.py 323 行、app/i18n.py 400 行、tests/run_tests.py 923 行、tests/i18n_check.py 157 行）不变。
- 102 项离线测试 + 17 项 i18n check 全通过；版本入口 1.110.4。

## 45. v1.111.0 变更（2026-11-28，实验性多设备/HAL）

- 多设备首页：backend 新增 devices/activeDeviceId/deviceCount/selectDevice/refreshDevices；DeviceLanding 由 devices 驱动（0 空状态/1 台 480×410 居中大卡/多台响应式 Flow 2 列→1 列+滚动）；新增 DeviceCard.qml（272 行）；点击非 active 卡 selectDevice 成功才进入配置；active 高亮/「当前设备」角标；断连卡变暗不可点；header 按真实 connectedCount 显示连接数（全断「未连接设备」）。
- 每设备独立配置/profile：切换 active 时 backend 重新读取该设备状态，profile 目录仍按真实 _device_uid，device names 按 uid；QML 现有页面/面包屑仍使用 active backend，不需要额外设备参数。
- HAL/适配器（app/devices/，728 行）：KeyboardAdapter 统一 discovery/identity/session（matches/enumerate/probe/open/capabilities）；Nano68Adapter 量产实现；backend _device_session 走 registry.adapter_for(path).open(path)，n68 仅 session 内部协议；FakeAdapter 可离线构造多设备。审计结论：feature 层（remap/lighting/travel/advanced/macro/calibration）仍 NANO68-specific，capabilities 只上报未消费；新增型号目前 discovery/identity/session 可插拔，全功能需要 adapter feature facade/backend 路由，不能声称「无需改 backend 全功能支持」。
- 多设备可靠性（评审后已修）：selectDevice 读失败回滚旧 active；active 拔掉 2 次 poll 后自动 failover 到其它 present 设备，无其它则清空；USB path 重枚举用 serial（其次 uid）重新绑定，applyPerf 回读/restore 等待跟随新 path；同路径换机 absent→present 清 identity 重 probe，读状态同步卡片；非 active 长期不在卡按扫描 TTL 清理；全局产品级设备锁仍串行。（v1.111.1 起改为 per-device 锁，见 §46）
- 验证/规模：tests/run_tests.py 168 PASS（原 102 + 多设备/HAL 66 项：fake 多设备/热插拔/failover/失败切换回滚/path 重枚举/同路径换机/cache TTL/profile 独立）；tests/i18n_check 17 PASS；visual 39 图/14 对 PASS；全量 qmllint 0 syntax；单真机 selftest 0 QML warning/0 ERROR；无设备写入。n68.py 2878 行；backend 4247 行（82 @Slot / 24 Signal / 10 Property）；app/devices/ 728 行；Main.qml 872 行；DeviceLanding 542、DeviceCard 272；QML 10276 行（Main 872 + 11 页面 6932 + 12 组件 2452 + qmldir 20）；tests/run_tests.py 1645 行/168 项、i18n_check 157/17；TS 4293 行/767 条（0 unfinished）、QM 91904 字节；docs/ui 39 张（含 2 张 fake 多设备证据）。
- 已知限制：无第二把真机（fake/patched 验证，真机双设备时序未验证）；uid=serial:sha1(path)（换 USB 口可能改设备名/profile 目录，failover 按 serial 兜底，profile 迁移未做）；feature 层/校准 0xA0 仍 NANO68-only；capabilities 未驱动 UI；失败转移约 2 次 poll ≤5s；同 serial 多把设备无法区分；断连卡 TTL 按扫描次数。（v1.111.1 起锁改为 per-device，见 §46）
- 168 项离线测试 + 17 项 i18n check 全通过；版本入口 1.111.0。

## 46. v1.111.1 变更（2026-11-28，按设备 per-device 锁）

- n68.py 新增 _device_lock_key(path, serial)：有 serial 用 serial:<serial>（USB 重枚举/path 变化仍同一把锁）；无 serial 用 path:<sha1(lower(path))[:16]>；_device_lock_name_for_key 生成 Global\LibreLions-NANO68-DeviceLock-v2-<hash>（原始 path/serial 不进内核名，长度安全）。
- 多 named mutex 账本：按锁名独立 handle/depth/owner；不同 key 可并行（跨线程/跨进程），同 key 串行；WAIT_ABANDONED/崩溃释放保留；DeviceBusyError 含等待秒数和设备提示。
- Hid：先打开 handle → 用 HidD 读 serial（零协议、无需锁）→ 算 per-device key → acquire 对应锁；close 释放本次锁。Nano68.__enter__ 重入同一 per-device 锁（不再回退全局），close 释放两层；同线程递归保留。
- N68_DEVICE_LOCK_NAME 设置时强制所有设备 key 映射到同一锁（测试/兼容）；公共 device_lock(timeout,name) 默认产品级锁仍保留（历史/test helper），设备会话用 per-device。
- 新增 18 项纯离线测试：serial 优先/path fallback、name 不泄露 path、override 单锁、不同 key 双线程并发、同 key 超时/释放/递归、fake Hid/Nano68 生命周期、跨进程不同 key 并行/同 key 阻塞/进程退出释放；总计 186 PASS（原 168 全保留）。i18n 17；visual 39 未变；单真机单设备 selftest + CLI info 正常，无写设备。
- 规模：n68.py 3035 行（原 2878）；tests/run_tests.py 1934 行/186 项；app/backend.py 4250 行（仅注释同步 per-device 锁）；docs/MULTIDEVICE.md 113 行；其它规模不变（QML 10276、Main 872、pages 6932、components 2452、TS 4293/767、QM 91904、docs/ui 39）。
- 行为/限制（覆盖旧「全局产品级锁串行」说法）：锁已按 serial/path 分设备——不同键盘可并行、同键盘串行；GUI 仍是单 active 门面；无第二真机、真机双设备时序未验证；无 serial 设备重枚举会换锁；N68_DEVICE_LOCK_NAME 可强制单锁；device_lock() 默认产品锁仅 legacy/test helper；校准 0xA0 仍是 NANO68-only。
- 186 项离线测试 + 17 项 i18n check 全通过；版本入口 1.111.1。

## 47. v1.111.2 变更（2026-11-28，稳定 serial 身份与旧数据迁移）

- UID 稳定化（n68.py）：serial 非空 → serial:<serial>（换 USB 口/重枚举不变）；serial 为空 → no-serial:<sha1(lower(path))[:12]>（预期 path 依赖）；保留 legacy_device_uid(path, serial) 旧格式仅供迁移；Nano68Adapter.probe 自动使用新 UID。
- 首次识别 active 设备（backend._apply_device_identity）执行旧身份迁移：profiles 旧目录在新不存在时 os.replace 原子移动；新旧都存在时保留新、log warning、旧目录不删（安全优先）；devices.json 中旧 uid key 在新不存在时改名，冲突保留新；迁移后更新 _device_name、按需 emit profilesChanged/devicesChanged；每个 (legacy,new) 每进程一次，重启后旧目录不在即 no-op；失败捕获 log，连接继续，旧数据不丢。
- 测试：serial 跨 path 相同、无 serial fallback、legacy 格式、adapter probe；迁移目录/内容/_active.json、名称改名、信号、profileList 新 uid、幂等/重启 no-op、新旧冲突、rename 失败不崩溃、无 serial 不迁移；总 207 PASS（原 186 全保留）。i18n 17；visual 39 不变。
- 真机单设备：用临时 LOCALAPPDATA 副本 selftest exit0/0 QML warning；实测旧 uid 2024-04-25:f03e929a57fe → serial:2024-04-25，profile 目录 a798…→a692…，二次启动不重复迁移；真实用户目录未被脚本改动，用户下次启动应用时会自动迁移。
- 规模：n68.py 3051 行、app/backend.py 4334 行、tests/run_tests.py 2227 行/207 项；app/main.py 323 行、docs/MULTIDEVICE.md 113 行；其它不变（QML 10276、TS 4293/767、QM 91904、docs/ui 39）。
- 已知限制（覆盖旧「uid 含 path hash，迁移未做」）：serial 设备 UID 已稳定并首次识别自动迁移旧 profile/名称；无 serial 设备仍按 path（换口会变）；同 serial 多把设备共享身份；升级前已换过口可能反推不到旧 uid；旧/新目录冲突时旧不删不合并；device_lock() legacy 产品锁、GUI 单 active、无第二真机、feature 层仍 NANO68-specific、capabilities 未驱动 UI 保持不变。
- 207 项离线测试 + 17 项 i18n check 全通过；版本入口 1.111.2。

## 48. v1.111.3 变更（2026-11-28，移除自动选择/失败回主页 + 重复 serial 身份）

- 不再自动 failover/自动选设备：active 被拔掉（2 次 poll，同 serial 重枚举可 rebind 除外）→ 清空 active path/uid/name/info，emit devicesChanged/activeDeviceChanged/updated/profilesChanged，若 was_connected 再 emit deviceLost；不自动选另一把（QML 已回主页，用户自己点卡片）。
- _check_home_arrival / refresh / refreshDevices 在无 active 时不自动选、不读任意键盘；active stale 先按同 serial rebind，失败清空。因此启动/回首页后只有卡片，不会自动高亮/进入某把键盘，用户点击才 active。
- selectDevice 失败：previous 仍在→恢复 previous；previous 也不在→清空 active，不切到别的；返回 ok=false，QML 留在主页并 toast。删除 _auto_select_active / _select_failover_path / _failover_active_path。
- serial 不保证唯一：HID serial 从 USB 描述符读（当前真机 2024-04-25，像批次/日期，不能当全局唯一）。多设备 present 检测到同 serial 时使用 path-qualified effective uid serial:<serial>#p:<sha1(path)[:8]>；卡片 uid/名称/profile 目录隔离，卡片加 identity_ambiguous/identityWarning；重复 serial 只 warning 一次。冲突出现/消失时 active 的 serial-only profile/名称往返迁移；历史共用目录无法拆分时保留 + warning。无 serial 仍 path hash。
- 测试 237（原 207 + 30）：不自动选择/不 failover、select 失败回滚/清空、同 serial 重枚举 rebind、duplicate serial effective uid/卡片/profile 隔离/往返迁移/无法归属安全保留、唯一 serial 稳定/无 serial path；旧断言自动 failover 的测试已改写。i18n 17；visual 39（截图按新行为重新生成：启动无 active 高亮，用户点击选择）。
- 规模：backend 4571 行（+237）、tests/run_tests.py 2601 行/237 项；其它不变（n68 3051、main 323、i18n 400、QML 10276、TS 4293/767、QM 91904、docs/ui 39）。
- 已知限制/待做：仍无第二真机；重复 serial 无法完美区分（冲突出现/消失身份会变化，历史共用数据无法拆分时保留）；静态 capabilities 尚未驱动 UI；feature 层仍 NANO68-specific（下一步抽象）。
- 237 项离线测试 + 17 项 i18n check 全通过；版本入口 1.111.3。

## 49. v1.112.0 变更（2026-11-28，功能抽象 Phase 0）

- 契约骨架：新增 app/devices/features/api.py（581 行）+ __init__.py（53 行）——FeatureUnavailable/FeatureResult；FeatureProvider ABC（key/capability_keys/capabilities）；9 个领域 ABC 骨架（State/Remap/Lighting/Travel/Advanced/Macro/Performance/Calibration/Backup，方法签名覆盖域但全部 NotImplemented）；DeviceFeatures（providers/合并能力/supports/require）；CanonicalState 骨架（identity/limits/layout/travel/lighting/performance/perkey/slots/capabilities + to_qml）；KeyboardSession Protocol。
- capabilities：DeviceCapabilities 增 detail/点号 supports/to_qml_dict（to_dict 仍 8 粗键稳定契约）；NANO68 detail 全支持；backend 新增 capabilities Property + dev.capabilities/limits/schema/identity 附加字段；47 个公开功能槽接入 _feature_guard（NANO68 全能力行为不变；fake 子集能力返回 ok=false/unsupported）。
- QML 门控：Main 导航按 cap 过滤（remap/lighting/travel/advanced/macros/calibration/profiles）、Lighting perkey、Keys performance、Config profiles/factory 区域显隐；旧后端/无 capabilities 全显示；缺失细分键回退粗根；NANO68 全 true 视觉不变。
- 测试 283（原 237 + 46：能力契约 16、backend 门控 13、QML gating harness 16 子检查 + 1 汇总，子进程 fake backend 验证）；i18n 17；visual 39。单真机 selftest 0 QML warning；qmllint 0 syntax。
- 明确未完成：NANO68 真实 feature 实现仍在 backend 直连 n68，Nano64Adapter.features(path) 仍返回 None；CanonicalState 只骨架；第二型号全功能未完成；Phase 1+ 才把约 45 功能槽/约 2400 行迁入 providers。capabilities 来源是适配器/代码静态声明而非设备上报；缺 capabilities 视作全显示、存在 map 时缺失细分键回退粗根；守卫消息暂为英文常量未 i18n。
- 规模：backend 4837 行、tests/run_tests.py 3299 行/283 项、features api 581+init 53、app/devices 1520 行、QML 10418（Main 954 + 11 页面 6992 + 12 组件 2452 + qmldir 20）；n68 3051、main 323、TS 4293/767、QM 91904、docs/ui 39。
- 283 项离线测试 + 17 项 i18n check 全通过；版本入口 1.112.0。

## 50. v1.113.0 变更（2026-11-28，NANO68 功能 provider 完整迁移）

- providers：新增 app/devices/features/nano68/（约 2476 行）——Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless、session 由 backend 传入）、catalogs（mode/side/shaft/key-option/label/layout）从 backend 迁出；Nano68Adapter.features(path) 返回真实 facade，FakeAdapter 支持 features/raw_hid。
- backend 4837→4270 行：协议/字节实现迁入 providers；保留 busy/异步/路径重绑/回读校验/事务回滚重试/本地 profile/阈值/消息编排，旧私有 helper 保留同名 shim（委托 provider/catalogs）。
- 仍保留的 n68 接触点（诚实）：无 adapter 时 Nano68/Hid legacy fallback、_device_hid legacy、n68.decode_action/RATE_NAMES 文案、load_dump/save_pre_restore/dump_to_dict/config_fingerprint 本地工具、set_io_observer；高级键/restore 极端失败回滚策略与路径重绑编排仍在 backend；CanonicalState 仍骨架、未全量替代 dev flat map。
- QML/i18n：DeviceCard 显示 identityWarning（重复 HID serial 路径限定身份提示），DeviceLanding 传入；能力守卫消息改 T("当前型号不支持该功能") 并有英文翻译；新增「未连接请先选键盘」「多台设备共用 HID serial」等 3 条翻译（TS 4311 行/770 条、qm 92533 字节）。
- 测试 384（原 283 + 101：provider/路由/契约/golden）；i18n 17；visual 39；单真机 selftest 0 QML warning。
- 规模：backend 4270 行、features/nano68 2476 行（catalogs 467、providers 1844、features/init 165）、tests/run_tests.py 5219 行/384 项、app/devices 4064 行、QML 10440（Main 954 + 页面 6992 + 组件 2474 + qmldir 20）、TS 4311/770、QM 92533；n68 3051、main 323、docs/ui 39。
- 剩余/风险：无第二型号/第二真机；真机双设备/热插拔时序未验证；CanonicalState 全量投影未做；backend 旧 shim/路径回滚编排仍在；QML 仍有型号常量硬编码；能力守卫只对非 NANO68 fake 子集可见。
- 384 项离线测试 + 17 项 i18n check 全通过；版本入口 1.113.0。

## 51. v1.114.0 变更（2026-11-28，NANO68 家族实验性支持）

- 从本地官方 WebHID bundle 解包确认：NANO68/Pro/Plus/Ultra 共用官方 Fire controller/Nano68Profile/firmwareMark Nano68，仅 product ID/轴体/主题不同；只白名单 Pro/Plus，Ultra/LL 不加入。base 0x1064（非实验）；Pro 0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143（实验性 model NANO68 Pro）；Plus 0x1101（NANO68 Plus）。
- n68.py 新增 NANO68_FAMILY/FAMILY_PIDS/family_info/is_family_pid/is_experimental/experimental_key/product_id_for_path；device_paths 接受 family PID；dump PID 跟随实际 path；Nano68Adapter.matches/handles_path/_descriptor 按 PID 返回 Pro/Plus 型号；backend restore 校验接受 family PID、读状态保留 family model。
- 卡片/提示：DeviceCard 左上角常驻「实验性」角标（避开右上角 active/×）；进入配置前 LModal 警告（动态「%1 尚未经过充分测试，部分功能可能无法正常工作，请知悉。」+ HusCheckBox「不再提示」）；勾选并确认写 ui-settings.json 的 experimentalAcknowledged（按 model key：NANO68 Pro/NANO68 Plus）；不勾选每次提示；角标始终显示。新增 7 条相关翻译（TS 4363 行/780 条、qm 93597 字节）。
- 测试 400（384+16：family whitelist/adapter matches/descriptor model/card experimental fields/ack 持久化按 model/dump PID）；i18n 17；单真机 selftest 0 QML warning；qmllint 0。
- 规模：n68.py 3138 行、backend 4340 行（85 @Slot/25 Signal/11 Property）、ui_settings 103 行、nano68_adapter 133 行、tests/run_tests.py 5290 行/400 项、QML 10621（Main 954 + 页面 6994 + 组件 2653 + qmldir 20）、TS 4363/780、QM 93597、docs/ui 39。
- 诚实限制：Pro/Plus 只是实验性白名单，协议证据来自官方同 controller 但**没有真机验证**，写入前备份；Ultra 未发布不白名单；QML 型号硬编码/双设备真机时序等既有边界仍在；restore 校验虽接受 family PID，未做族内逐型号回读验证。
- 400 项离线测试 + 17 项 i18n check 全通过；版本入口 1.114.0。

## 52. v1.115.0 变更（2026-11-28，CanonicalState 完整投影 + QML limits 去硬编码）

- CanonicalState：api.py 从骨架落地为完整投影（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra；limits 含 keys=68、matrixKeys=128（校准索引空间）、macroSlots=10、limits.lighting 语义数组 mainForcedFullColor[1,5]/mainNoSpeed[2,3]/sideSpectrum[1]/sideUsesSpeed[0,1,3]/sideUsesColor[0,2,3]）；backend 的 n68.RATE_NAMES/decode_action 展示辅助迁到 catalogs.rate_name/decode_action（直接 n68 引用 34→31，剩余 identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）；**QML 全部 canonical-only（10 页 + Main/DeviceLanding）**：backend 新增 canonicalState Property（_apply_read_state 设置 nested to_dict()，清 active/无状态为空），Main 给 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 传 canonical；全部 QML 层已 canonical-only：10 页 + Main + DeviceLanding 均无 property var dev/window.dev/backend.current() 消费，只在 canonical 缺失时回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；flat QML 层已移除（空/旧 backend/无设备行为不变）；**MacroPage/ConfigPage 本轮接入（范围有限）**：Macro 取 `canonical.status.ok`/`canonical.limits.macroSlots`（dev 回退），宏数据仍独立走 `backend.readMacros`（canonical 无 macros 段）；Config 取 `canonical.status.ok`/`canonical.capabilities`（dev 回退），profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main 不再复制 flat dev、页面都不接收 dev；DeviceLanding active 固件读 canonical.status；flat QML 层已移除；backend current() 仍存在但只供 backend 测试/CLI，不再是 QML 契约；to_qml() 生成与旧 info_map 键集/值/顺序完全一致的扁平 dev map（QML dev 键兼容），to_dict() 提供 nested 视图；state provider 构建 canonical 后 info=to_qml()，snapshot 额外返回 canonical；golden 等价测试覆盖读序/device/cal_keymap/config_fp/layout labels/adv/keys 过滤/perkey/slots/board/limits。
- QML limits 去硬编码：Remap/Advanced layerNames/层数取 dev.layerNames/dev.limits.layers；Lighting 模式/侧灯列表取 dev.modes/dev.sideNames，offIndex/sideOffIndex 与亮度/速度范围取 dev.limits.lighting；Advanced 槽位 total 取 dev.slots；Keys/PerKey/Calibration/TestPage boardW/H 取 dev；MacroPage 槽数取 dev.limits.macroSlots（缺省 10）、CalibrationPage 深度/状态数组取 dev.limits.matrixKeys（缺省 128）；像素回归 14 页最大差异 0.036%（与未改页噪声同级）。
- 收尾功能：固件提示参数化（firmware_tested；基础 NANO68=1.10 一次性提示，Pro/Plus 为空不启用，不新增角标）；关于页清空本地数据（两步危险确认，删除 %LOCALAPPDATA% 下 LibreLions，不碰键盘配置；下次启动、日志打开前执行，失败保留标记重试）；关于页版本行提交哈希（git short hash；无 git 显示 —，LIBRELIONS_COMMIT 覆盖）；首次启动默认主题跟随系统/配色默认紫/语言按 QLocale（zh_CN/en_US，其余 en_US，失败 zh_CN，已有值优先）；设置页输入 blocker + DeviceLanding enabled=false；Pro/Plus 默认名 model-aware；Pro/Plus 保持可写（9 域 facade 开放，无真机验证，写入前备份）。
- 测试 435（400+35：canonical/QML limits/收尾功能 + QML 发布收尾自检）；i18n 17；visual 44 图/14 对（新增实验性/固件/关于页证据）；单真机 selftest 0 QML warning；改动 QML qmllint 0 error。
- 规模：n68.py 3156 行、main.py 329 行、backend 4439 行（89 @Slot/25 Signal/11 Property）、ui_settings 121 行、i18n 431 行、features/api 708 行、state provider 304 行、catalogs 483 行、features/nano68 2544 行、app/devices 4265 行、tests/run_tests.py 5839 行/435 项、QML 11533（Main 975 + 页面 7795 + 组件 2743 + qmldir 20）、TS 4439/794、QM 96387、docs/ui 44。
- 诚实剩余：无第二真机/Pro/Plus 真机；双设备时序未验证；CanonicalState QML 已全部 canonical-only（10 页 + Main/DeviceLanding），flat QML 层已移除；backend current() 仅 backend 测试/CLI；backend 仍有 legacy n68 fallback/_device_hid/rate names/本地 dump 等接触点；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动，剩余型号常量集中在 backend legacy 与 identity/family；capabilities 静态声明非设备上报；无打包/CI/签名/自动更新（用户明确暂缓）；日志导出用打开文件夹、不上传；官方网页驱动不参与设备锁。
- 435 项离线测试 + 17 项 i18n check 全通过；版本入口 1.115.0。
