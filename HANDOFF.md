# LibreLions 交接说明（HANDOFF）

> 当前版本：**v1.115.0**（2026-11-28）。新对话优先读本文件 + README.md；PROJECT.md 已同步到 v1.115.0，审计/路线见 AUDIT.md / ROADMAP.md。

## 1. 项目与运行

- 项目：Madlions NANO68（USB `373B:1064`，固件 1.10）的第三方离线本地驱动。
- 代码：Python 3.10+ / PySide6 / PyHuskarUI QML / `n68.py` HID 核心。
- 启动：`python run_app.py` 或 `start.bat`。
- 当前版本入口：`app/main.py` 的 `setApplicationVersion("1.115.0")`；离线测试 **434** 项 + i18n check 17 项。
- 文档版本：README / PROJECT / AUDIT / ROADMAP / REVIEW 均为 v1.115.0（另有多设备/HAL 设计文档 docs/MULTIDEVICE.md，113 行；REVIEW.md 保留 v0.38 历史正文，文末 §13 为截至 v1.115.0 的修复状态）。

### v1.81 改动（2026-11-26，历史）

- 文档同步：README / PROJECT / AUDIT / ROADMAP / HANDOFF / REVIEW 统一到 v1.81（行数、@Slot/信号数、页面清单、速度公式、keymap 类型、cal 命令等）。
- 6 项已验证缺陷修复：
  1. 高级键页切换按键时表单残留上一键的 MT/DKS 参数（refreshSelected 未 resetForm）。
  2. 设备已连接时设备页仍显示「未识别到设备？请点击刷新设备」。
  3. 改键页「恢复出厂」实际只恢复单键默认值：文案改为「恢复默认键值」并加确认框。
  4. 灯效页/性能页「重新读取」之前只刷新页面缓存、不读设备，改为真正调用 `backend.refresh()` 重读设备。
  5. 校准保存（calSave）现在会回读校验亮度/debugMode 是否恢复。
  6. 配置页操作失败时后端与页面各弹一次 toast 造成重复，已去重。
- git 仓库初始化：基线提交 `5e9e50a`（本地身份 wmrasw <wmrasw@users.noreply.github.com>）；`.gitignore` 排除 archive/、backups/、captures/、`__pycache__`、`*.bin`、`pre-cal-*.json`、`.cal-session.json`、可选官方产品图等本地材料。
- `python -m app --shots` 重新生成 docs/ui-*.png 共 10 张页面截图（v1.81，当前本机浅色主题）；设置页/空态等其余截图仍为历史版本。
- 设备维护：清理 MT 0/1、TGL 0 三个历史孤儿槽位（清理前整机备份 + 写后逐块校验），定位为 v0.62 前 CLI 改键/重绑未释放旧槽位所致；清理后设备与 FULL-BACKUP6 完全一致。
- 离线测试保持全通过。

### v1.82 改动（2026-11-26，历史）

- 高级键绑定事务化：bindMT / bindDKS / bindTGL / bindPair 写入失败自动回滚旧 keymap、旧槽位、旧 travel；回滚失败时自动清理无引用孤儿槽位；失败信息附「已回滚／回滚失败」。
- 孤儿槽位工具：n68.py 新增纯函数 `orphan_slots()` 与 CLI 子命令 `clean-orphans`（默认 dry-run，`--apply` 写 0 并回读校验）；app/backend.py 新增 `orphanReport()` / `cleanOrphanSlots()` 两个 Slot。GUI 一键清理按钮尚未做。
- restore / applyPerf 忙碌遮罩全程连续、不再闪断，新增阶段文案：读取当前配置 / 保存 pre-restore 快照 / 写入设备 / 等待设备重连 / 回读校验 / 回滚；长操作在阶段间泵事件保持遮罩动画，不引入线程。
- 数据安全：本地配置档 JSON 原子写（临时文件 + `os.replace`）；dump 新增 `schema=1`（旧备份兼容、未来 schema 被拒绝）；后端用 loguru 记录写失败 / 回滚 / 清理。
- 主题对比度：KeyboardView 参数小字与悬停提示补亮色/深色两套；KeysPage 预览图例色与图表一致；warning 文字 token 成对（亮色 `colorWarningText` / 暗色 `colorWarning`，涉及 LightingPage / KeysPage / PerKeyPage / AdvancedPage / MacroPage）；搭档键黄框成对色。
- 版本入口 `app/main.py` 设为 `setApplicationVersion("1.82.0")`；55 项离线测试全通过（新增孤儿槽位检测 4 项、dump schema 4 项）。

### v1.83 改动（2026-11-26，历史）

- 新增独立「键盘测试」页 `app/qml/pages/TestPage.qml`（562 行）：用 0xA0 实时调试帧驱动全键盘热力图与实时统计（已按下键数 / 最大行程 / 最近按键）；实时上报复用 startCalMonitor / stopCalMonitor（测试期间临时关闭背光，离开页面自动恢复）；不写任何键盘配置。（该实现已于 v1.84 重构为本地按键事件版本）
- 入口与导航：主页（设备选择页）左下角、设置齿轮左侧新增「键盘测试」pill 按钮；页面为独立全屏覆盖层（不占侧栏），面包屑「首页 › 键盘测试」可返回，Esc 关闭；与设置层互斥，标题栏首页按钮在测试页时关闭测试页。（v1.84 起已移除 Esc Shortcut，改为点「首页」面包屑或标题栏首页按钮关闭；v1.86 起入口移至主页右下角、设置齿轮左侧 12px）
- Main.qml 接入 testOpen；`python -m app --shots` 增加 test 页，现共 11 页截图（新增 docs/ui-test.png，其余 10 张同步重生成）。
- 高级键页新增孤儿槽位检测与清理入口：检测到无 keymap 引用的 MT/TGL/DKS 槽位时显示 warning 提示 +「清理」按钮，确认弹窗后调用 `backend.cleanOrphanSlots()`，无孤儿时隐藏；P1-8 GUI 入口完成。
- 版本入口 `app/main.py` 设为 `setApplicationVersion("1.83.0")`；55 项离线测试保持全通过。

### v1.84 改动（2026-11-26，历史）

- 重构原因：用户否定 v1.83 键盘测试页的「设备实时上报（0xA0 / 临时关背光）」方案（卡顿、方向错误）；v1.84 改为本地 Qt 按键事件捕获，不产生任何设备 I/O、不与键盘通信。
- TestPage.qml 重写（904 行；v1.85 为 918 行）：本地按键事件（过滤自动重复）→ 键位映射 → 界面状态；按下键帽缩小（scale 0.93）并高亮、松开回弹；三态（按下 / 已释放 / 未测试）；焦点丢失 / 窗口切后台时自动清空按下态，避免卡键。
- 本地统计：当前按下、最大同时按下、累计按键次数、已测试 N/67、最近按键、APM（10 秒），支持「清空」。（v1.85 已调整：标题改「统计」、删除说明段，APM 改为 3 秒窗口）
- 提示：Fn 键由硬件处理无法捕获；需窗口在前台；页面只读本地按键。（v1.86 起替换为三行提示文案）
- 修复：移除 Esc Shortcut（与按键测试冲突，Esc 无法被测试）；关闭方式改为点左上角「首页」面包屑或标题栏首页按钮，Esc 作为可测试按键会被捕获并计入统计。
- KeyboardView.qml 新增可选 `testPressed` / `testTested` 三态可视化参数（按下缩放/回弹动画），不传参数时其它页面外观与交互不变。
- 入口与页面位置不变（主页左下角 / 独立全屏覆盖层 / 与设置层互斥）；`--shots` 仍为 11 页并重新生成 docs/ui-test.png 等截图。（v1.86 起入口移至主页右下角、设置齿轮左侧 12px）
- 版本入口 `app/main.py` 设为 `setApplicationVersion("1.84.0")`；55 项离线测试保持全通过。
- 注：v1.85 对键盘测试页做了细节调整（固定布局、统计/APM 3 秒、副标题与按钮等），见下。

### v1.85 改动（2026-11-26，历史）

- 页面副标题改为精确文案「按下键盘上的按键进行测试。」；删除页面右上角「返回首页」按钮，退出仍为左上角「首页」面包屑或标题栏首页按钮（Esc 不退出，作为可测按键被捕获并计入统计，提示块保留说明）。（v1.86 起提示块替换为新三行文案）
- 统计区：「本地统计」标题改为「统计」，并删除其下方说明文字（不再有「数据全部来自本机按键事件…」段落）。
- 键盘图改为固定内容：新增 backend 只读静态布局槽 `testLayout()`（来源 app/layout.json，每项 {match, display, x, y, w}），不再从设备 keymap / labels 读取；@FN 显示为「FN」（不是 FN1）；未连接设备也能正常显示并使用测试页（可测键固定 67）；dev.layout 不再用于本页。
- APM 时间窗口 10s → 3s：显示「APM（3 秒）」，值 = 最近 3 秒按下次数 × 20；刷新 Timer 1000ms → 500ms，空闲 3 秒归 0。
- 其余（本地按键事件、按下缩小/回弹、三态、清空、失焦清空、主题等）不变。
- TestPage.qml 918 行（v1.86 为 923 行）；app/backend.py 2912 行（新增 testLayout 只读 Slot，共 69 个 @Slot）；`--shots` 仍 11 页并重新生成 docs/ui-test.png 等截图；版本入口 1.85.0；55 项离线测试保持全通过。
- 注：v1.86 又调整测试页入口位置、重进清空、提示文案与标题排版，见下。

### v1.86 改动（2026-11-26，历史）

- 测试页主标题「键盘测试」+ 副标题「按下键盘上的按键进行测试。」整体右移 14px（与面包屑视觉对齐），仅排版变化。
- 每次重新进入测试页会清空上次测试内容：当前按下、最大同时、累计次数、已测试键、最近按键、APM 全部归零（复用 clearAll）；隐藏时仍只清按下防卡键；页面内焦点变化不会误清空。
- 主页「键盘测试」入口从原来左下角移到右下角：与设置齿轮同一行、位于齿轮左侧 12px，pill 样式不变（1120×720 不重叠）。
- 黄色提示文案改为三行：「部分按键可能由硬件处理，这些按键无法被捕获。」「如果您更改过某个按键的绑定，该按键可能无法被正常捕获。」「测试时需窗口在前台，本页只读本地按键，不与键盘通信。」（删除旧的 Fn / Esc 退出长说明）。
- 其余（固定布局 / 无设备可用、本地按键事件、按下缩小/回弹、三态、统计、清空、关闭方式、主题等）不变。
- TestPage.qml 923 行；`--shots` 仍 11 页并重新生成 docs/ui-test.png 等截图；版本入口 1.86.0；55 项离线测试保持全通过。

### v1.87 改动（2026-11-26，历史）

- 修复数字键改键被写成字母：用户反馈在改键页把 O 改成 4，实际写成了 A。
- 根因：n68.py 的 `resolve_key()` 先判断 `t.isdigit()` 并返回十进制整数，再做 KC_* 名字匹配；GUI 键值网格「数字」组 token 是裸数字 "0".."9"，因此 "4" 被当作十进制键码 4（= KC_A），写入 0x04 → 键变成 A。同类影响：0→KC_NO（禁用）、1→KC_ROLL_OVER、2→KC_POST_FAIL、3→KC_UNDEFINED、5→B、6→C、7→D、8→E、9→F；CLI 的 remap / bind-* 等裸数字参数同样受影响。
- 修复：`resolve_key()` 改为「KC 名字优先、十进制回退在后」；裸数字 "4" 正确解析为 KC_4（0x21）、"0"→KC_0（0x27）；原始键码仍可用 0x04 这类 0x 前缀写法。GUI 数字键 / CLI 数字键参数均已修复。
- 回归测试：新增 4 项（digit token 4→0x21、digit token 0→0x27、0-9 与 KC_ 名字一致、0x 原始键码不受影响），离线测试 55→59 项全通过。
- 本轮仅代码与测试，未写入/改动设备配置；设备键位仍与 FULL-BACKUP6 一致。
- n68.py 2519 行；tests/run_tests.py 311 行、59 项 check；版本入口 1.87.0。

### v1.88 改动（2026-11-26，历史）

- 改键页「扩展」分组原选项「重置（无功能）」（网格短名 Reset，token NONE）容易误解为「恢复默认」，改名为：完整名「写空键（无功能）」、网格短名「写空键」。
- token 仍为 NONE，行为不变：写入 keymap 条目 FF 00 00（type 0xFF 空键），该键不输出任何功能；与改键页「恢复默认键值」按钮不同——后者读取设备出厂默认并恢复该层默认键，本选项只是把当前键写成空键。
- 纯 UI 文案调整，不涉及协议/设备写入逻辑；59 项离线测试保持全通过；版本入口 1.88.0。

### v1.89 改动（2026-11-27，历史）

- 灯效页、宏页每次进入都重置为设备当前状态（丢弃该页未保存编辑）：灯效从最新 dev 快照 `syncFromDev`；宏调用 `backend.readMacros()` 重新读取并重置选中宏步骤；进入时都不主动 refresh（不弹「已连接」提示）。（v1.90 起宏页进入改为 `readMacrosQuiet()` 静默读取，显式重新读取仍用 `readMacros()`）
- 有未写入修改时，尝试离开页面被拦截：弹「配置未保存」对话框，三按钮「留在此页」「放弃并离开」「保存并离开」（保存为主色）。
- 拦截时记录用户本来要去的目标（侧栏目标页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位 M1-M10 切换）；保存/放弃后执行该目标（非固定页）；留在此页则关闭对话框保留修改。
- 「保存并离开」调用页面 savePending（灯效 `backend.applyLight` / 宏 `backend.writeMacro`），成功才跳转；失败留在当前页、保留编辑与 dirty，用现有 toast 提示。
- 其它：点当前页/同宏槽位不弹窗；设备断开自动回首页不弹窗；应用/保存成功清 dirty；显式「重新读取/刷新」按钮仍为原有直接重置语义（本次未纳入 guard）。
- 纯 UI 行为调整，未写入/改动设备配置；QML 8842 行（Main.qml 861、LightingPage 552、MacroPage 790）；59 项离线测试保持全通过；版本入口 1.89.0。

### v1.90 改动（2026-11-27，历史）

- 问题：v1.89 后每次点开宏页会闪一下全屏加载提示——进入时自动重置为设备状态需要真实读取设备宏区，触发了全局忙碌遮罩。
- 修复：新增 backend.readMacrosQuiet()（静默读取，不显示全屏遮罩；仍真实读取并重置页面，读取失败处理不变）；宏页进入时改用 loadMacros(true) → readMacrosQuiet()。
- 显式「重新读取」按钮仍走普通 readMacros()（用户主动读取，保留加载提示）；灯效页进入本来就用缓存快照，无此问题；其它未保存保护行为不变。
- 纯 UI 行为调整，未写入/改动设备配置；app/backend.py 2926 行（70 个 @Slot）、MacroPage.qml 791 行、QML 8843 行；59 项离线测试保持全通过；版本入口 1.90.0。

### v1.91 改动（2026-11-27，历史）

- 新增通用组件 `app/qml/components/LModal.qml`（继承 HusModal，全项目唯一弹窗外壳），注册到 `components/qmldir`。
- 图标规则（tone）：none=无图标；info=InfoCircleFilled + colorInfo；warning=ExclamationCircleFilled + colorWarning；danger=CloseCircleFilled + colorError；图标在标题左侧、与标题垂直居中。
- 副标题统一用 `description` 渲染（沿用 HusModal 主题默认字号/颜色/行高；bodyDelegate 只放输入控件）；有图标时副标题与标题文字左对齐。
- 底部按钮顺序统一为 [取消 Type_Default][次操作 Type_Default][确认 Type_Primary]（取消在左、主操作在右且主色）；三按钮弹窗用于「配置未保存」（留在此页/放弃并离开/保存并离开）；按钮统一 `focusPolicy: Qt.NoFocus`。
- 16 个 HusModal 全部迁移为 LModal：none 3（设备名称、新建配置、重命名配置）、info 3（清理孤儿槽位、批量写入行程、恢复默认键值）、warning 8（配置未保存、高级键冲突、应用配置、应用到全部行程/死区/RT、开始录制宏清空步骤、逐键全部填充/关闭）、danger 2（删除配置、危险绑定长按恢复出厂）；输入型弹窗说明移入 description，body 只留输入控件；既有 objectName 保留。
- 纯 UI 结构/样式调整，未写入/改动设备配置；components/LModal.qml 178 行、components 9 个文件 1961 行、QML 8989 行；59 项离线测试保持全通过；版本入口 1.91.0。

### v1.92 改动（2026-11-27，历史）

- 问题：用户反馈「配置未保存」弹窗点「保存并离开」时，弹窗与后台「正在保存」的全局忙碌遮罩重叠。
- 根因：确认回调直接执行设备写入，弹窗关闭动画与忙碌遮罩同屏；ConfigPage 已有 dismissForWork 先关后写的既有模式，其余弹窗未统一。
- 修复：LModal 新增 `closeForWork()`（暂存 animationEnabled → 置 false → close() → 恢复动画）；Main.saveUnsavedAndNavigate 改为先 closeForWork 再 Qt.callLater 执行 savePending，成功再跳转、失败留页 + toast。
- 统一范围：RemapPage resetKeyConfirm/factoryBindConfirm、AdvancedPage conflictConfirm/orphanCleanConfirm、KeysPage multiTravelConfirm/allTravelConfirm/allDeadzoneConfirm/allRtConfirm、MacroPage recordConfirm、PerKeyPage bulkConfirm 均改为「确认后先无动画关闭弹窗、再事件循环下一拍执行设备写入」；ConfigPage 原本已用该模式；AdvancedPage 冗余私有 dismissForWork 删除，统一用 LModal.closeForWork。
- 纯 UI 行为调整，未写入/改动设备配置；components/LModal.qml 188 行、components 9 个文件 1971 行、QML 9026 行；59 项离线测试保持全通过；版本入口 1.92.0。

### v1.93 改动（2026-11-27，历史）

- 问题：弹窗遮罩覆盖整个窗口（含自绘标题栏），但忙碌灰遮罩只覆盖内容区、不盖标题栏，两者不一致，忙碌时标题栏按钮仍可被点击。
- 修复：BusyOverlay 由 Main content 内的普通 Item 改为 Overlay 层 `T.Popup`（parent: T.Overlay.overlay，尺寸跟随窗口），遮罩 Rectangle + 全屏 MouseArea + 居中忙碌卡片全部覆盖整个窗口（含标题栏）；忙碌期间标题栏/窗口按钮的 QML 点击被拦截。
- 实现要点：Main 去掉 BusyOverlay 的 anchors.fill/z；forceVisible / textOverride / backend.busy 行为、颜色主题、旋转图标与文案保持不变；初始加载（forceVisible）也覆盖整窗。
- 验证：忙碌时标题栏像素变为遮罩混色、标题栏「首页/最大化」点击无效（idle 时有效对照）、窗口 resize 跟随、快速开关不卡、offscreen selftest / tests 通过。
- 已知限制：HusWindow 原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口（QML Overlay 拦不到原生命中），按钮点击已被拦截。
- 纯 UI 结构/样式调整，未写入/改动设备配置；components/BusyOverlay.qml 114 行、components 9 个文件 2023 行、QML 9077 行；59 项离线测试保持全通过；版本入口 1.93.0。

### v1.94 改动（2026-11-27，历史）

- 功能：关于页版权卡文案「Apache-2.0」改为「项目许可证：Apache License 2.0」；按钮行新增「开源许可声明」按钮，点击打开独立 LModal（tone info，标题「开源许可声明」，约 940 宽，左侧 9 个第三方项目列表、右侧只读等宽许可证全文，可滚动，单按钮「关闭」），复用统一弹窗规范与亮/暗主题。
- 数据：backend 新增只读 Slot `licenseCatalog()`（无设备 IO），从仓库文件读取并返回 9 项：LibreLions 本项目（Apache-2.0）、PySide6/Qt for Python（LGPL-3.0，附 GPL-3.0 引用文本）、PyHuskarUI（Apache-2.0）、HuskarUI（MIT）、loguru（MIT）、colorama（BSD-3-Clause）、win32-setctime（MIT）、Python（PSF License）、LibreLions 文档（CC BY 4.0）；版本尽量用 importlib.metadata 检测，文件缺失时给提示不抛错。
- 文件：新增 licenses/colorama-BSD-3-Clause.txt、licenses/win32-setctime-MIT.txt、licenses/Python-PSF-LICENSE.txt（licenses/ 现共 8 份文本）；THIRD_PARTY_NOTICES.md 增加 colorama 条目、补齐 win32/Python 文件引用，并注明应用内许可窗口展示这些文本。
- 取舍：调研过网上现成 Qt/QML 许可展示组件，未找到许可兼容（MIT/Apache/BSD）且可直接嵌入、无 KDE/Silica/WebEngine 依赖的项目（最接近的 Mozilla VPN 为 MPL-2.0 且需重写其自研组件），因此采用最小实现：Qt/HuskarUI 现有组件 + 仓库许可证文本。
- 规模：app/backend.py 3003 行（71 个 @Slot，新增 licenseCatalog）、SettingsPage.qml 534 行、QML 9249 行；59 项离线测试保持全通过；版本入口 1.94.0。

### v1.95 改动（2026-11-27，历史）

- 关于页（SettingsPage aboutCard）新增醒目声明：「本软件使用 Qt / PySide6（© The Qt Company Ltd. 及贡献者，LGPL-3.0，动态链接）。随包分发的 Qt/PySide6 共享库保持为独立可替换文件，可用接口兼容版本替换；完整许可证全文与源码获取方式见「开源许可声明」。」
- 开源许可声明的 Qt/PySide6 条目正文前增加「合规提示（LGPL-3.0 动态链接）」块：库及其使用受 LGPL-3.0 约束、共享库独立可替换、The Qt Company Ltd. 及贡献者版权声明、LGPL-3.0+GPL-3.0 全文、Qt 许可与源码获取链接（qt.io/qt-licensing、code.qt.io）。
- THIRD_PARTY_NOTICES.md §1 合规要点扩充：分发包需带 LICENSE/licenses/THIRD_PARTY_NOTICES；onedir 不用 onefile；应用内需有醒目声明与版权/许可/源码指引；不得加限制修改/替换 Qt 库或反向调试的条款。
- 对应 LGPLv3 §4 的 a/b/c/d1 要点补齐应用内与分发说明（非法律意见）；其它许可条目不变；无设备 IO。
- 规模：app/backend.py 3017 行、SettingsPage.qml 542 行、QML 9257 行；59 项离线测试保持全通过；版本入口 1.95.0。

### v1.96 改动（2026-11-27，历史）

- 背景：用户指出 PySide6 自身开放三种许可选项，本项目需明确说明。已核实本机 PySide6-Essentials 6.12.0 与 shiboken6 6.12.0 的 METADATA 许可字段均为「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」（另有 Qt 商业许可）。
- 关于页许可声明更新：PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项（另可商业许可），本项目选择 LGPL-3.0 并按动态链接使用；Qt 库按 LGPL-3.0 使用；共享库独立可替换；完整全文与源码指引见许可窗口。
- 许可窗口 Qt/PySide6 条目合规提示块列出三种选项与本项目选择，并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文。
- 新增 licenses/GPL-2.0.txt（官方 SPDX GPL-2.0-only 文本，17,337 字符）；licenses/ 现有 9 份文本。
- THIRD_PARTY_NOTICES §1：许可证行改为三选一列表（说明本项目选 LGPL-3.0），随附文件补 GPL-2.0，合规要点第 1 条注明三选一选择；其余不变。
- 规模：app/backend.py 3028 行、SettingsPage.qml 542 行、QML 9257 行；59 项离线测试保持全通过（无设备 IO）；版本入口 1.96.0。

### v1.97 改动（2026-11-27，历史）

- 版权措辞：不再写「归 The Qt Company Ltd. 及贡献者所有」；关于页声明、许可窗口 Qt 条目正文、THIRD_PARTY_NOTICES 均改为「PySide6 / Qt for Python 及所使用的 Qt 库的版权归各自的著作权人所有，详见其源码文件头部声明」。
- 许可列表 license 字段精简：Qt 条目由「LGPL-3.0 / GPL-2.0 / GPL-3.0（选 LGPL-3.0）」改为「LGPL-3.0 / GPL-2.0 / GPL-3.0」，选择说明只保留在右侧正文合规块。
- 许可窗口右侧文本区新增右键菜单：复用 PyHuskarUI 自带 HusContextMenu（未自绘 UI，小号样式）：「复制 / 全选」，无选中时复制置灰、已全选时只显示复制；复制写入剪贴板、全选可用，菜单夹取在文本区内；左侧框选/滚动/Esc 关闭不受影响。
- 无设备 IO；规模：SettingsPage.qml 607 行、QML 9322 行；59 项离线测试保持全通过；版本入口 1.97.0。

### v1.98 改动（2026-11-27，历史）

- 许可窗口右侧文本选中文字：亮色模式反转为白色 #ffffff（叠在品牌主色 60% 选区上提高可读性）；暗色模式保持主题默认选中文字色（#f3f3f3，非纯白）；绑定 `colorSelectedText: HusTheme.isDark ? licenseTextArea.themeSource.colorTextSelected : "#ffffff"`。
- 文本区边框：始终为对应亮/暗主题的灰色（亮 #26000000、暗 #26f3f3f3，即 `HusTheme.Primary.colorBorder`），hover/focus/选中文本时不再变主题主色；覆盖 `borderBg` 为 `HusBorder { color: HusTheme.Primary.colorBorder }`。
- 选区底色、右键菜单（复制/全选/全选后仅复制）、左键框选、滚动、Esc 均不变；验证：亮色选中文字纯白像素 / 暗色 0 纯白、亮暗 border 前后一致且 ≠ colorPrimary、右键菜单回归正常。
- 无设备 IO；规模：SettingsPage.qml 615 行、QML 9330 行；59 项离线测试保持全通过；版本入口 1.98.0。

### v1.99 改动（2026-11-27，历史）

- 问题：许可窗口右侧文本区向下滚动后，点击左侧另一许可证条目，右侧显示不全或空白。
- 根因：`HusTextArea.scrollToBeginning()` 只把内部 TextArea 的 cursorPosition 设为 0，不会重置其内部 T.ScrollView/Flickable 的 contentY；旧滚动偏移残留。另有 text === body 早退：两个条目文本完全相同时（本项目 Apache 与 PyHuskarUI Apache 文本相同）直接跳过，连光标都不复位。
- 修复（仅 SettingsPage licenseBody）：1) shownEntryIndex 守卫（同一条目重复调用跳过，不同条目即使文本相同也切换）；2) resetTextScroll() 沿 textArea.parent 链（最多 8 层）找到带 contentY 的 ScrollView/Flickable 并置 0；3) showEntry 顺序：先复位旧滚动 → 清空+赋新文本 → scrollToBeginning → Qt.callLater 后再复位兜底；4) applyCatalog 打开时 shownEntryIndex=-1，首项从顶部展示。
- 验证：长→短、短→长、同长度条目、连续切换、真实点击左侧行、重开弹窗后 contentY 均为 0 且首行渲染；切换后 1 秒内手动滚动不被拉回；右键菜单/复制/全选/框选/亮暗选中文字/灰边框回归正常；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 已知限制：offscreen 软件渲染偶见一帧不重绘（数据正确），真实 GPU 窗口预期正常。（v1.99 在真实 Windows 窗口仍复现白屏，v1.100 改为 Loader 重建查看器彻底修复，见下）
- 规模：SettingsPage.qml 648 行、QML 9363 行；59 项离线测试保持全通过；版本入口 1.99.0。

### v1.100 改动（2026-11-27，历史）

- 问题：v1.99 在用户真机仍复现白屏（librelions 拉到底立刻切 PyHuskarUI 白屏；PyHuskarUI 滚一点切 HuskarUI 同样），本轮彻底修复。
- 真实窗口根因：HusTextArea 内部是 T.ScrollView → contentItem 才是 QQuickFlickable；T.TextArea 的直接 parent 是 ScrollView，真正的 Flickable 不在 parent 链上，v1.99 的 resetTextScroll 沿 parent 链找 contentY 实际是空操作（offscreen 偶发 contentY=0 是内容高度变化自动 clamp 的假象）；且滚动态换 text 在 Qt 渲染层不可靠，即使 contentY=0 旧实例仍可能保留白屏帧。
- 修复方案（仅 SettingsPage）：每次切换条目用 Loader 销毁并重建 HusTextArea（active=false → Qt.callLater active=true，新实例 text 绑定 pendingText），新实例天然 contentY=0、无 flick/滚动/渲染残留；同条目重复调用跳过（保留用户滚动），不同条目即使文本相同也重建；打开弹窗首项同样重建。右键菜单/复制/全选改从当前 Loader.item.textArea 取；亮色白字/暗色默认/灰边框/左键框选/滚动/Esc 全部保留。
- 真实 Windows 窗口验证：两个复现场景均正常显示（右侧文本像素 1058/1484，contentY=0、首行在顶部）；长→短、短→长、连续 0→8→2→5→1 切换 PASS；右键菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。
- 说明：重建瞬间可能有短暂空白/一帧过渡，实测很快恢复；如仍有明显闪烁可再优化。
- 规模：SettingsPage.qml 648 行、QML 9363 行；59 项离线测试保持全通过；版本入口 1.100.0。

### v1.101 改动（2026-11-27，历史）

- 问题：长许可证切换重建时加载稍慢，会看到白闪/空白。
- 加载占位：文本区中间无边框、无背景卡片的小号「加载中…」（HusIcon.LoadingOutlined 18px 主色旋转 + HusText 12px colorTextTertiary），占位在重建期间显示，至少 80ms（避免一闪而过）。
- 淡入：新 HusTextArea 查看器 opacity 0→1，160ms OutCubic（HusTheme.animationEnabled 时；关闭动画直接显示）；旧实例先销毁、新实例淡入，避免双影。
- 状态机：loading / viewerOpacity / fadeIn / loadGeneration；快速连续切换用代次校验丢弃旧 Timer；showText 立即隐藏旧文本、显示占位。
- 保留每次切换重建查看器、同条目跳过、不同条目即使同文本也重建、右键菜单/复制/全选、亮色白字/暗色默认/灰边框、左键框选/滚动/Esc。
- 真实 Windows 窗口验证：场景1 librelions 拉到底→PyHuskarUI：t0/t50ms 占位可见、viewerOpacity=0、非底色像素约 62；t300ms 占位隐藏、opacity=1、darkPx=2469、contentY=0；场景2 同理 PASS；长→短/短→长（qt 9.5 万字符重建约 0.1s）/连续切换均 PASS；菜单/复制/全选/主题颜色回归 PASS；tests 59、qmllint 0、selftest 通过、无设备 IO。占位+淡入总过渡约 0.24–0.34s。
- 规模：SettingsPage.qml 733 行、QML 9448 行；59 项离线测试保持全通过；版本入口 1.101.0。

### v1.102 改动（2026-11-27，历史）

- 下拉框清除审计：全项目 16 个 HusSelect（此前 grep 的 18 行含 README 两处描述），按「空状态是否合法」分类为 8 个保留 × / 8 个 clearEnabled:false（只显示向下箭头）；保留 ×：AdvancedPage MT 单击/按住目标、DKS 动作 0-3、TGL 切换目标、MacroPage 宏步骤按键；禁用清除：AdvancedPage 高级键类型/SOCD 模式/宏编号、KeysPage 轴体型号、MacroPage 步骤方向、PerformancePage 轮询率/防抖等级、SettingsPage 语言。
- 额外修复：HusSelect 用户点选/清除后 currentIndex 绑定断开，切换按键时下拉框不再跟随页面状态；AdvancedPage 新增 id 与 syncFormSelects()，在 refreshSelected 末尾命令式回写（配合守卫，不反触发保存/死循环）。
- SettingsPage：删除原 5 个 HusButton（主题浅色/深色/跟随系统、配色跟随系统/自定义），改为两个 HusSegmented（主题 3 段宽 330、配色 2 段宽 240，均 block:true 等宽铺满）；currentIndex 与 HusTheme.darkMode / themeBridge.accentMode 双向同步（外部变化回写不重复保存，用户点击才 saveThemeMode/setAccentMode 一次）；LColorPicker 保留在配色段右侧、仅自定义可用；语言下拉保留 clearEnabled:false。
- 验证：16 控件 8/8 分类 PASS；禁用后 indicator 恒为 DownOutlined、启用出现 × 且清除后状态同步；分段选择器 offscreen harness 点击主题中段→currentIndex=1/saveThemeMode(1)、配色右段→currentIndex=1/setAccentMode('custom')，外部状态可回写；qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；未写设备；ui-settings.json 已恢复 themeMode=0/custom/#722ed1。
- 规模：SettingsPage.qml 776 行、AdvancedPage.qml 1192 行、QML 9530 行；59 项离线测试保持全通过；版本入口 1.102.0。

### v1.103 改动（2026-11-27，历史）

- 清除 × 命中区加大：新增 components/LSelect.qml（继承 HusSelect），在控件右侧加透明命中层（整行高度、宽约 30px/按控件宽度自适应），仅在有值且悬停时生效，点击行为与原清除一致（currentIndex=-1 + clickClear）；已替换 8 个可清除下拉（AdvancedPage MT 单击/按住、DKS 动作 0-3、TGL 目标；MacroPage 步骤按键）。8 个不可清除下拉保持 clearEnabled:false 只显示箭头。
- AdvancedPage DKS 区间 1-4 格删除常驻外框：未选中透明（无 border/无灰底），选中或拖选时显示主色块 + 白色数字；拖选逻辑不变。
- MacroPage 每次进入页面时先把选中槽位重置为 M1，再做进入时的静默重读/重置步骤；返回宏页不再停留在上次选中的 M2-M10。
- 分段选择器配色：新增 components/LSegmented.qml（继承 HusSegmented）：轨道背景用 colorFillSecondary（亮色比卡片深一点的灰，暗色为淡灰），选中胶囊用主题强调色 colorPrimary、文字白色；SettingsPage 的主题/配色两个分段选择器改用 LSegmented，交互/双向同步不变。
- 验证：qmllint 0 syntax、tests 59 PASS、offscreen selftest 通过；真实 Windows 窗口 harness 验证 LSelect：hover 后右侧 30px 命中层出现，点击控件右侧 12px 处 currentIndex 变 -1 且 clickClear 触发 1 次；LSegmented 亮/暗截图显示灰色轨道 + 紫色选中胶囊，点击/外部同步正常；无设备 IO。
- 规模：SettingsPage.qml 776 行、AdvancedPage.qml 1189 行、MacroPage.qml 801 行、components 11 个文件 2125 行（LSelect 43、LSegmented 59）、QML 9632 行；59 项离线测试保持全通过；版本入口 1.103.0。

### v1.104 改动（2026-11-27，历史）

- DKS 区间 1-4 格恢复浅灰底（colorFillQuaternary），只去掉常驻边框（border.width=0）；选中/拖选仍是主色块 + 白字。
- 配色分段选择器从 2 段改为 3 段：默认紫 / 跟随系统 / 自定义。选「默认紫」把主色设为 #722ED1（ThemeBridge 新增 default 模式并持久化到 ui-settings.json 的 accentMode="default"；ui_settings 校验允许 default）；选「跟随系统」= system；选「自定义」= custom 且颜色选择器可用。
- 自定义取色器改为「关闭后提交」：LColorPicker 新增 committed(color) 信号（仅 popup 关闭时发出）；拖动只改面板不重算主题，关闭取色器后才调用 themeBridge.setCustomAccent，避免拖动一下界面就卡。
- 主题/配色切换加「应用中…」遮罩：Main 新增 applyAppearance(action)——先显示 BusyOverlay（showSpinner=false、textOverride="应用中…"、全窗遮罩），30ms 让遮罩绘制后执行 HusTheme.darkMode / setAccentMode / setCustomAccent 等重算，40ms 后关闭；SettingsPage 主题/配色及标题栏主题按钮都改走该路径，避免应用主题时界面像卡死；初始加载仍保留转圈。
- 验证：qmllint 0 syntax（Main/BusyOverlay/LColorPicker/Settings/AdvancedPage）；tests 59 PASS；offscreen selftest 通过；ThemeBridge default 模式单测（临时 LOCALAPPDATA）：default→#722ed1 且持久化 accentMode=default，system/custom 切换正常；真实 ui-settings.json 未被测试修改（仍 themeMode=0、custom/#722ed1）；无设备 IO。
- 规模：Main.qml 861 行、SettingsPage.qml 799 行、AdvancedPage.qml 1190 行、components 11 个文件 2138 行、theme_bridge.py 88 行、ui_settings.py 80 行、QML 9709 行；59 项离线测试保持全通过；版本入口 1.104.0。

### v1.105 改动（2026-11-27，历史）

- 回归原因：v1.104 的 BusyOverlay showSpinner 绑定为 window.initialLoading，导致除初始加载外的所有忙碌遮罩（设备读取/写入等）都丢失转圈。
- 修复：Main.qml 中 BusyOverlay 改为 `showSpinner: !window.applyingAppearance || window.initialLoading`，即：主题/配色「应用中…」→ 无转圈（applyingAppearance 且非 initialLoading）；设备读写等常规忙碌 → 有转圈（applyingAppearance=false）；初始加载「正在读取设备配置…」→ 有转圈（initialLoading=true）。
- 其余遮罩样式/文案/全窗覆盖/点击拦截不变。
- 验证：qmllint Main 0 syntax、tests 59 PASS、offscreen selftest 通过；无设备 IO。
- 规模：Main.qml 862 行、QML 9710 行；59 项离线测试保持全通过；版本入口 1.105.0。

### v1.106 改动（2026-11-27，历史）

- 最小窗口拖拽修复：原实现把拖拽 MouseArea 放在每行 delegate 的拖动列里，小窗口自动滚动时该行 delegate 会被 ListView 回收/裁剪，MouseArea 随之 canceled。改为 ListView 外包 Item，在列表视口左侧拖动列加固定透明命中层（不随 delegate 回收），按下时按 contentY + mouse.y（行高 44）计算行号，移动/释放都由该层处理；自动滚动/拖拽 ghost 逻辑不变。
- 拖拽后定位：finishStepDrag 记录插入下标，model 更新/forceLayout 后 Qt.callLater 调 stepList.positionViewAtIndex(insertedIndex, ListView.Center)，定位到插入位置附近而不是回到顶部。
- 「清空该宏」改为「清空列表」：只清空当前编辑列表（steps=[]、refreshDirty），不调用 backend.clearMacro；toast 提示「列表已清空，要保存再点一下」；保存宏时才真正写设备。
- 验证：qmllint MacroPage 0 syntax；tests 59 PASS；offscreen selftest 通过；临时 harness（MacroPage + fake backend，30 步，1120×720）验证 finishStepDrag 后 contentY=782（列表高 538，定位到插入点而非 0）、clearMacro 后 steps=0 且 dirty=true；无设备 IO。
- 规模：MacroPage.qml 834 行、QML 9743 行；59 项离线测试保持全通过；版本入口 1.106.0。

### v1.107 改动（2026-11-27，历史）

- 优化宏页「清空列表」toast 文案：旧「列表已清空，要保存再点一下」→ 新「已清空编辑列表（未写入设备），点「保存宏」后生效」。
- 语义不变：仍只清空本地编辑列表、不写设备；点「保存宏」后才写入设备。
- 无设备 IO；无其他行为变化。
- 59 项离线测试保持全通过；版本入口 1.107.0。

### v1.108 改动（2026-11-27，历史）

- 协议来源：官方 webdriver bundle 中 FactoryDataReset 命令 = 0xEE，空 payload；已用 n68 帧格式验证 `55 EE 00 00 ...`（checksum 正确），无需 USB 抓包（本机无 USBPcap/Wireshark，官方 bundle 已足够）。
- 实现：CLI `python n68.py factory-reset` 默认 dry-run，`--apply` 会先读取完整配置并保存 pre-restore 备份、再发送 0xEE；backend 新增 `factoryReset` slot（先备份、再发送、等待设备恢复、刷新状态，返回 saved 路径）；GUI 配置页底部新增「危险操作」卡片（红色标题），「恢复出厂设置」按钮只在设备连接时可用，点击弹 danger LModal 二次确认（说明会清空全部配置、可能清除校准数据、不可撤销、执行前自动备份）。（v1.108.1 起改为普通卡片、正常标题、固定红色强调与两步确认，见下）
- 真机验证（用户明确授权发送一次）：设备回复 `aa ee ...`；复位后 func（灯效等）与 travel 块、macro 块被重置，info 仍正常；复位前 `cal status` 显示 19 个键 calibrated；复位后 `cal_get` 无回复（固件 0xAA 本就不支持读取），而 `cal status` 的 debug reports 只在按键时产生，本次采样未按键，**不能据此判断校准是否被清除**；校准状态未验证；配置可备份还原，但校准数据不可读不可备份。
- 复位前完整备份：`backups/FACTORY-TEST-before-20261127-202317.json`，以及设备端 pre-restore 备份 `%LOCALAPPDATA%/LibreLions/pre-restore/pre-restore-*.json`；当前设备处于出厂默认状态，待用户决定是否恢复配置/重新校准。
- 代码尚未提交（等文档同步后由 lead 提交）；59 项离线测试保持全通过；版本入口 1.108.0。

### v1.108.1 改动（2026-11-27，历史）

- 卡片：背景从灰底 colorFillQuaternary 改为普通卡片色（亮色 #ffffff、暗色 colorBgContainer），保留细边框；主标题从「危险操作」/主题红改为「恢复出厂」、正常标题色 colorTextPrimary；说明文案改为「恢复出厂会清空键盘全部配置…并清除校准数据；操作不可撤销。执行前会自动保存一份完整配置备份到本机。」（v1.108.2 起卡片改透明背景、按钮改小号全称「恢复出厂设置」，见下）
- 强调色固定红：恢复出厂按钮、两个确认弹窗的图标和确认按钮都用固定 #E5484D（hover #F06A6A / active #C93C42，白字），不跟随主题强调色。
- 两步确认：点卡片按钮先弹「恢复出厂设置」说明弹窗（红色「继续」/「取消」）；点继续再弹第二个弹窗，标题「二次确认」，说明「清空之后，校准数据不可从备份中应用，是否真的要恢复出厂？」，按钮为红色「确认恢复」/「取消」；只有第二步确认才调用 backend.factoryReset。
- 验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过；临时 QML harness 实际打开页面并点按钮验证：卡片白色、按钮/图标/确认按钮均为 #E5484D、第一弹窗出现、继续后第二弹窗标题/文案正确；无设备 IO。
- 规模：ConfigPage.qml 680 行、QML 9890 行；59 项离线测试保持全通过；版本入口 1.108.1。

### v1.108.2 改动（2026-11-27，历史）

- 卡片背景由普通卡片色改成 transparent（保留 colorBorder 细边框）。
- 卡片按钮改 sizeHint: "small"，按钮文案改为全称「恢复出厂设置」（原来短文案「恢复出厂」）；红色固定强调不变。
- 其余两步确认/弹窗/红色强调逻辑不变；验证：qmllint ConfigPage 0 syntax、tests 59 PASS、offscreen selftest 通过。
- 规模：ConfigPage.qml 681 行、QML 9891 行；59 项离线测试保持全通过；版本入口 1.108.2。

### v1.109.0 改动（2026-11-27，历史）

- HID 长操作后台线程化（P1-4）：app/backend.py 新增单 QThread + worker QObject（_HidOpWorker），把 applyPerf / factoryReset 的阻塞 HID 体（写轮询率等待重枚举、恢复出厂备份+0xEE+等待+回读）放到后台线程；新增 applyPerfAsync / factoryResetAsync（立即返回 pending）、operationStarted / operationFinished 信号；QML PerformancePage 改调 applyPerfAsync，ConfigPage.doFactoryReset 改调 factoryResetAsync 并用 operationFinished 收尾；主线程 busy 遮罩/阶段文案持续更新，n68 observer 跨线程用 ioActivityChanged 队列信号转主线程；同步 applyPerf/factoryReset 保留兼容；backup/restore 仍同步（GUI 未调用）。验证：fake 慢操作 1.86s/2.66s 期间主线程 40/57 次心跳、最大间隔 <60ms，失败/重复触发/关闭线程均通过，无跨线程 Qt 警告。评审后加固：worker 结果 dict/emit 异常也会回传失败结果不卡死；shutdown 清理在途 async/busy 状态；移除未使用的 asyncStageChanged 死信号。
- 跨进程设备锁（原 P2 提前做）：n68.py 新增 Windows 命名 mutex（Global\LibreLions-NANO68-DeviceLock-v1，env 可覆盖；Hid 与 Nano68 会话获取/释放，默认 4s 超时抛 DeviceBusyError，崩溃自动 abandoned 释放，同线程可重入）；CLI/GUI 同时操作时后者等待/超时并给明确提示（官方网页驱动不经过本锁，无法自动检测）。验证：跨进程超时 0.7/8.6s、崩溃 0.08s 释放、同进程重入、CLI info 失败信息清晰；GUI 进程设 `N68_DEVICE_LOCK_TIMEOUT=1.0`（避免主线程无遮罩冻结 4s，CLI 默认仍 4s）；离线测试新增 3 项锁回归；未写设备。
- P1-C 回归：tests/run_tests.py 新增 40 项（parse_reply/parse_debug_frame fuzz、build_frame 边界、load_dump 12 项、orphan_slots 5 项、collect_all 5 项）与 3 项设备锁自动回归（同线程重入、跨进程争用超时、子进程退出后可获取），总 59→102 PASS；app/main.py 新增 --shots-dark，--shots 增加设置页/关于/许可（现浅色 14 页 + 暗色 14 页）；新增 tests/visual_check.py（37 图/14 对，检查尺寸/非空白/亮暗差异，PASS）；docs/ui-*.png 已更新（含 settings/about/license 与 dark 版本），ui-main.png 已用最新 UI 重新生成；shots 不写用户 ui-settings.json（当前仍 custom/#722ed1/themeMode0）。
- 规模：n68.py 2800 行；app/backend.py 3390 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 243 行；QML 9904 行（Main 862 + 11 页面 6885 + 11 组件 2138 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/visual_check.py 186 行；docs/ui-*.png 37 张（14 浅 + 14 暗 + 状态图）。
- 已知剩余：P1-5 打包/CI 暂缓；普通 HID 读写（非长操作）仍在主线程（GUI 锁超时 1.0s）；backup/restore 仍同步（GUI 无入口）；官方网页驱动不参与设备锁；async 自动化覆盖仍限于 fake harness（设备锁有 3 项离线回归）；视觉检查为结构级 smoke 而非 golden；设备仍为手动恢复后状态，BASELINE-FACTORY 与校准未验证结论不变。
- 102 项离线测试保持全通过；版本入口 1.109.0。

### v1.109.1 改动（2026-11-27，历史）

- 键盘底部行真实排列不留空：layout.json 中 SPACE 宽度 6u→7u，RAlt x9→10、@FN x10→11、RCtrl x11→12，方向键保持 13/14/15；底行 16 列全部覆盖、无空洞。所有键盘形象（KeysPage/RemapPage/TestPage/DeviceLanding）均由该 layout 驱动，统一生效。
- 设备页空状态（未找到兼容键盘）内容整体上移：DeviceLanding 空状态 ColumnLayout 增加 `anchors.verticalCenterOffset: -24`，使连接提示视觉居中（键盘图形偏重）。已知：设备在线时无法进入空状态，空状态具体像素未截图验证；布局数据已校验 16 列无洞。
- 截图已按新布局重新生成：--shots 浅色 14 页（含设置/关于/许可）、--shots-dark 暗色 14 页，ui-main.png 也已用 --selftest 重生成；visual_check 37 图/14 对仍 PASS。
- 用户 ui-settings.json 保持 custom/#722ed1/themeMode=0（截图/自检不写盘；期间观察到一次 themeMode 异常后已恢复 0，以当前文件为准）。
- 规模：app/layout.json 447 行、DeviceLanding.qml 502 行、components 11 个文件 2140 行、QML 9906 行；102 项离线测试保持全通过；版本入口 1.109.1。

### v1.110 i18n 改动（2026-11-27，历史）

- 语言设置：设置页「语言」下拉由 i18n 桥驱动（简体中文默认 / English）；选择后保存到 ui-settings.json 的 `uiLanguage`（保留 accentMode/customAccent/themeMode），需重启应用生效（设置页提示）；app/main.py 启动时在加载 QML 前按语言安装 QTranslator（zh_CN 用中文源字符串，en_US 加载 app/translations/librelions_en_US.qm；缺 .qm 只 warning 保持中文）。
- 实现：Qt 标准 qsTr/QTranslator/lupdate/lrelease；QML 493 处中文字面量包 qsTr；backend.py 426 处用户可见字符串包 T()（app/i18n.py，Qt 上下文 Backend）+ 23 个 n68.py 动态标签 seed；QML 共 9950 行（SettingsPage 843 行）。
- 翻译：app/translations/librelions_en_US.ts 762 条 message（4266 行，0 unfinished）、librelions_en_US.qm 约 91.6 KB；tools/build_i18n.py 支持 --extract/--compile/默认 extract+compile，并保留已有翻译。
- 测试：tests/run_tests.py 102 PASS 不变；新增 tests/i18n_check.py 15 项全 PASS（语言隔离加载、T 翻译、backend 动态标签/keyOptions 全英文、TS 762 条无未完成/无中文残留、跨上下文分组一致、QML CJK 全部 qsTr）；全量 qmllint 0 syntax；visual_check 37 图/14 对 PASS；中文 docs 截图按默认中文重新生成（English 模式人工看过 keys/settings/advanced/config/test/remap/macro/lighting/perkey/calibration/about）。
- 规模：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 253 行、app/i18n.py 366 行；tools/build_i18n.py 326 行；QML 9950 行（Main 862 + 11 页面 6929 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4266 行/762 条；docs/ui-*.png 37 张（中文默认）。
- 已知限制：只做 zh_CN/en_US；语言切换需重启；n68 CLI 仍中文；backend 日志与缺失许可证兜底文案仍中文（非主 UI）；动态数量文案暂用 `key(s)`/`slot(s)` 简化；英文截图未入 docs（截图保持中文默认）。
- 102 + 15 项检查全通过；版本入口 1.110.0。

### v1.110.1 改动（2026-11-27，历史）

- 英文 Travel/KeysPage 右栏截断修复：轴体行改为「轴体下拉一行 + 应用轴体按钮另起一行占满宽度」；断触优化说明加 wrapMode；三个批量按钮改成 Flow 自动换行。QML 几何检查右栏 width=380、无可见子项溢出；英文选中 3 键正常。
- 改键页英文模式切分类（如 System）列表消失修复：根因是运行时切换语言后 backend.keyOptions 仍缓存中文 group，而 QML 标签已英文，过滤匹配不上。现在语言切换后自动重启应用（新进程重新导入 backend/QML，语言一致）；实测全新 English 启动下 Remap 切 System 分类有 25 个选项，group 翻译与 backend 完全一致。
- 设置页语言切换改为立即自动重启：保存 uiLanguage → 释放 QLockFile 单实例锁 → QProcess.startDetached 拉起新的 python -m app（打包版为 exe，工作目录项目根）→ 当前进程退出；新进程读取保存语言并正常启动到主页。设置页原「需重启/手动重启」提示行已删除；若拉起失败则 toast「自动重启失败，请手动重新启动 LibreLions。」（已翻译）。重启会回到主页（用户要求）。
- 翻译：762 条 message / 0 unfinished（qm 91618 字节）；替换了旧的手动重启提示条目。tests/run_tests.py 102 PASS；tests/i18n_check.py 15 项 PASS；visual_check 37 图/14 对 PASS；全量 qmllint 0 syntax；中文 docs 截图按新设置页重新生成。
- 规模：n68.py 2800 行；app/backend.py 3420 行（79 @Slot / 22 Signal / 7 Property）、app/main.py 295 行、app/i18n.py 383 行；tools/build_i18n.py 326 行；KeysPage.qml 868 行、SettingsPage.qml 830 行；QML 9944 行（Main 862 + 11 页面 6923 + 11 组件 2140 + qmldir 19）；tests/run_tests.py 923 行/102 项、tests/i18n_check.py 135 行、tests/visual_check.py 186 行；TS 4264 行/762 条；docs/ui-*.png 37 张。
- 已知限制：语言切换立即重启回主页（不保留当前页）；自动拉起失败时保留手动重启提示；仅 zh_CN/en_US；n68 CLI / backend 日志 / 缺失许可证兜底仍中文；英文截图未入 docs。
- 102 + 15 项检查全通过；版本入口 1.110.1。

### v1.110.2 改动（2026-11-27，历史）

- 根因：应用退出/重启时 Python 先销毁了 QML context 对象（backend/themeBridge/i18n），QML 引擎还活着，所有绑定各求值一次 null，于是产生 SettingsPage.accentMode/customAccent、TestPage.testLayout、SettingsPage.appVersion、ConfigPage/Main/DeviceLanding.deviceName、DeviceLanding.officialImageUrl、Main.deviceId、BusyOverlay.busy 等一次性警告；只发生在退出/重启，不影响运行。
- 修复：app/main.py 新增 aboutToQuit 的 teardown_qml()，先 close 根窗口、deleteLater/DeferredDelete 销毁 QML 引擎，此时 backend/themeBridge/i18n 仍存活；然后再执行 backend.shutdown。关闭期若仍有 QML 警告降级为 DEBUG（日志文件不再出现 WARNING）。
- 验证：--selftest 与 --shots 全流程日志中 QML: 警告数均为 0（修复前 selftest 可稳定复现 12 条）；语言切换自动重启正常；tests 102 PASS；i18n_check 15 PASS；visual 37 图/14 对 PASS；QML 全量 qmllint 0 syntax。中文 docs 截图已重新生成；用户当前 uiLanguage=en_US 设置未被截图流程改动。
- 无 UI 变化，仅日志/退出顺序；app/main.py 从 295 行增至 323 行。
- 102 + 15 项检查全通过；版本入口 1.110.2。

### v1.110.3 改动（2026-11-28，历史）

- Bug 1：选择当前已生效语言时出现加载/无谓动作。修复：SettingsPage.applyLanguage 先比较 code === i18n.language 直接忽略；I18n.setLanguage 也在 canonical == 当前语言时提前返回 {changed:false}，不保存文件、不安装 translator、不重启。
- Bug 2：切换语言后「默认紫」变成「自定义」。根因是 setLanguage 会立即 install_translator + engine.retranslate()，重译 SettingsPage 的 LSegmented 模型时触发 accentSegmented.onCurrentIndexChanged，误把 accentMode 保存成 custom（UI 显示自定义 #722ED1）。修复：语言切换不再现场 retranslate；只保存 uiLanguage → SettingsPage 调 restartApplication 自动重启，新进程按持久化设置加载，配色字段保持不变。临时 settings harness 验证切换语言前后 accentMode 保持 default；用户当前 accentMode 已恢复 default（customAccent #722ed1、themeMode 0、uiLanguage zh_CN）。
- 回归：tests/i18n_check.py 增加 2 项（同语言选择是真正 no-op（文件字节不变）、切换语言保留 accentMode），总数 15→17 全 PASS；tests/run_tests.py 102 PASS；visual 37 图/14 对 PASS；全量 qmllint 0；中文 docs 截图重新生成（默认紫选中）。
- 规模：app/i18n.py 400 行、app/main.py 323 行、tests/i18n_check.py 157 行/17 项；QML 9950 行（Main 862 + 11 页面 6929（SettingsPage 836）+ 11 组件 2140 + qmldir 19）；backend 3420、n68 2800、TS 4264/762、QM 91618 字节、docs/ui 37 张不变。
- 行为：切换语言一定重启到主页；旧 UI 不再先局部变英文再退出；同一语言不重启。
- 102 + 17 项检查全通过；版本入口 1.110.3。

### v1.110.4 改动（2026-11-28，历史）

- 问题：窗口最小、灯效页内容可滚动时，若上一次滚到下面，重新进入页面仍停在旧滚动位置。
- 修复：LightingPage.qml 的 onVisibleChanged（visible=true）在 syncFromDev/清 dirty 之后增加 `if (pageFlick) pageFlick.contentY = 0`。
- 无 UI/截图变化；验证：qmllint LightingPage 0 syntax、tests/run_tests 102 PASS、tests/i18n_check 17 PASS、全量 qmllint 0、无设备写入。
- 规模：LightingPage.qml 555 行、11 页面 6932 行、QML 9953 行；102 + 17 项检查全通过；版本入口 1.110.4。

### v1.111 多设备/HAL 改动（2026-11-28，历史）

- 多设备首页：backend 新增 devices/activeDeviceId/deviceCount/selectDevice/refreshDevices；DeviceLanding 由 devices 驱动（0 空状态/1 台 480×410 居中大卡/多台响应式 Flow 2 列→1 列+滚动）；新增 DeviceCard.qml（272 行）；点击非 active 卡 selectDevice 成功才进入配置；active 高亮/「当前设备」角标；断连卡变暗不可点；header 按真实 connectedCount 显示连接数（全断「未连接设备」）。
- 每设备独立配置/profile：切换 active 时 backend 重新读取该设备状态，profile 目录仍按真实 _device_uid，device names 按 uid；QML 现有页面/面包屑仍使用 active backend，不需要额外设备参数。
- HAL/适配器：新增 app/devices/（descriptor/base/nano68_adapter/registry/fake_adapter；6 文件 728 行）；KeyboardAdapter 统一 discovery/identity/session（matches/enumerate/probe/open/capabilities）；Nano68Adapter 量产实现；backend _device_session 走 registry.adapter_for(path).open(path)，n68 仅 session 内部协议；FakeAdapter 离线构造多设备。**诚实边界**：feature 层（remap/lighting/travel/advanced/macro/calibration）仍 NANO68-specific，capabilities 只上报未消费；新增型号目前 discovery/identity/session 可插拔，全功能仍需 adapter feature facade/backend 路由，不能声称「无需改 backend 全功能支持」。
- 多设备可靠性（评审后已修）：selectDevice 读失败回滚旧 active；active 拔掉 2 次 poll 后自动 failover 到其它 present 设备，无其它则清空；USB path 重枚举用 serial（其次 uid）重新绑定，applyPerf 回读/restore 等待跟随新 path；同路径换机 absent→present 清 identity 重 probe，读状态同步卡片；非 active 长期不在卡按扫描 TTL 清理；全局产品级设备锁仍串行。（v1.111.1 起改为 per-device 锁，见下）
- 验证/规模：tests/run_tests.py **168 PASS**（原 102 + 多设备/HAL 66 项：fake 多设备/热插拔/failover/失败切换回滚/path 重枚举/同路径换机/cache TTL/profile 独立）；tests/i18n_check 17 PASS；visual 39 图/14 对 PASS；全量 qmllint 0 syntax；单真机 selftest 0 QML warning/0 ERROR；无设备写入。n68.py 2878 行；backend 4247 行（82 @Slot / 24 Signal / 10 Property）；app/devices/ 728 行；Main.qml 872 行；DeviceLanding 542、DeviceCard 272；QML 10276 行（Main 872 + 11 页面 6932 + 12 组件 2452 + qmldir 20）；tests/run_tests.py 1645 行/168 项、i18n_check 157/17；TS 4293 行/767 条（0 unfinished）、QM 91904 字节；docs/ui 39 张（含 2 张 fake 多设备证据，非真机）。
- 已知限制：无第二把真机（fake/patched 验证，真机双设备时序未验证）；uid=serial:sha1(path)（换 USB 口可能改设备名/profile 目录，failover 按 serial 兜底，profile 迁移未做）；feature 层/校准 0xA0 仍 NANO68-only；capabilities 未驱动 UI；失败转移约 2 次 poll ≤5s；同 serial 多把设备无法区分；断连卡 TTL 按扫描次数。（v1.111.1 起锁改为 per-device，见下）
- 168 + 17 项检查全通过；版本入口 1.111.0。

### v1.111.1 改动（2026-11-28，历史）

- n68.py 新增 `_device_lock_key(path, serial)`：有 serial 用 `serial:<serial>`（USB 重枚举/path 变化仍同一把锁）；无 serial 用 `path:<sha1(lower(path))[:16]>`；`_device_lock_name_for_key` 生成 `Global\LibreLions-NANO68-DeviceLock-v2-<hash>`（原始 path/serial 不进内核名）。
- 多 named mutex 账本：按锁名独立 handle/depth/owner；不同 key 可并行（跨线程/跨进程），同 key 串行；WAIT_ABANDONED/崩溃释放保留；`DeviceBusyError` 含等待秒数和设备提示。
- Hid：先打开 handle → HidD 读 serial（零协议、无需锁）→ 算 per-device key → acquire 对应锁；close 释放本次锁。Nano68.__enter__ 重入同一 per-device 锁（不再回退全局），close 释放两层；同线程递归保留。
- `N68_DEVICE_LOCK_NAME` 设置时强制所有设备 key 映射到同一锁（测试/兼容）；公共 `device_lock(timeout,name)` 默认产品级锁仍保留（历史/test helper），设备会话用 per-device。
- 新增 18 项纯离线测试（serial 优先/path fallback、name 不泄露 path、override 单锁、不同 key 双线程并发、同 key 超时/释放/递归、fake Hid/Nano68 生命周期、跨进程不同 key 并行/同 key 阻塞/进程退出释放）；总计 **186 PASS**（原 168 全保留）。i18n 17；visual 39 未变；单真机单设备 selftest + CLI info 正常，无写设备。
- 规模：n68.py **3035 行**（原 2878）；tests/run_tests.py **1934 行/186 项**；backend 4250 行（仅注释同步 per-device 锁）；docs/MULTIDEVICE.md 113 行；其它不变（QML 10276、Main 872、pages 6932、components 2452、TS 4293/767、QM 91904、docs/ui 39）。
- 锁/限制变化：锁按 serial/path 分设备，不同键盘可并行、同键盘串行；GUI 仍单 active 门面；无第二真机、真机双设备时序未验证；无 serial 设备重枚举会换锁；N68_DEVICE_LOCK_NAME 可强制单锁；device_lock() 默认产品锁仅 legacy/test helper；校准 0xA0 仍 NANO68-only。
- 186 + 17 项检查全通过；版本入口 1.111.1。

### v1.111.2 改动（2026-11-28，历史）

- UID 稳定化（n68.py）：serial 非空 → `serial:<serial>`（换 USB 口/重枚举不变）；serial 为空 → `no-serial:<sha1(lower(path))[:12]>`（预期 path 依赖）；保留 `legacy_device_uid(path, serial)` 旧格式仅供迁移；Nano68Adapter.probe 自动使用新 UID。
- 首次识别 active 设备（`_apply_device_identity`）执行旧身份迁移：profiles 旧目录在新不存在时 `os.replace` 原子移动；新旧都存在时保留新、log warning、旧目录不删（安全优先）；devices.json 中旧 uid 名称在新不存在时改名，冲突保留新；迁移后更新 `_device_name`、按需 emit profilesChanged/devicesChanged；每个 (legacy,new) 每进程一次，重启后旧目录不在即 no-op；失败捕获 log，连接继续，旧数据不丢。
- 测试：serial 跨 path 相同、无 serial fallback、legacy 格式、adapter probe；迁移目录/内容/_active.json、名称改名、信号、profileList 新 uid、幂等/重启 no-op、新旧冲突、rename 失败不崩溃、无 serial 不迁移；总 **207 PASS**（原 186 全保留）。i18n 17、visual 39 不变。
- 真机单设备（临时 LOCALAPPDATA 副本，真实用户数据未动）：selftest exit0/0 QML warning；旧 uid `2024-04-25:f03e929a57fe` → `serial:2024-04-25`，profile 目录 a798…→a692…，二次启动不重复迁移；用户下次启动应用时会自动迁移。
- 规模：n68.py **3051 行**、backend **4334 行**、tests/run_tests.py **2227 行/207 项**；main 323、docs/MULTIDEVICE 113；其它不变（i18n 17、QML 10276、TS 4293/767、QM 91904、docs/ui 39）。
- 限制：serial 设备 UID 已稳定并自动迁移；无 serial 仍按 path（换口会变）；同 serial 多把设备共享身份；升级前已换过口可能反推不到旧 uid；旧/新目录冲突时旧不删不合并；其余（device_lock() legacy、GUI 单 active、无第二真机、feature 层 NANO68-specific、capabilities 未驱动 UI）不变。
- 207 + 17 项检查全通过；版本入口 1.111.2。

### v1.111.3 改动（2026-11-28，历史）

- 不再自动 failover/自动选设备：active 被拔掉（2 次 poll，同 serial 重枚举可 rebind 除外）→ 清空 active path/uid/name/info，emit devicesChanged/activeDeviceChanged/updated/profilesChanged，若 was_connected 再 emit deviceLost；不自动选另一把（QML 已回主页，用户自己点卡片）。
- `_check_home_arrival` / `refresh` / `refreshDevices` 在无 active 时不自动选、不读任意键盘；active stale 先按同 serial rebind，失败清空；启动/回首页后只有卡片，用户点击才 active。
- selectDevice 失败：previous 仍在→恢复 previous；previous 也不在→清空 active，不切到别的；返回 ok=false，QML 留在主页并 toast。删除 `_auto_select_active` / `_select_failover_path` / `_failover_active_path`。
- serial 不保证唯一：HID serial 从 USB 描述符读（真机 `2024-04-25` 像批次/日期）。多设备 present 同 serial → path-qualified effective uid `serial:<serial>#p:<sha1(path)[:8]>`；卡片 uid/名称/profile 目录隔离并带 `identity_ambiguous`/`identityWarning`（每 serial warning 一次）；冲突出现/消失时 active 的 serial-only profile/名称往返迁移，历史共用目录无法拆分时保留+warning；无 serial 仍 path hash。
- 测试 237（原 207 + 30）：不自动选/不 failover、select 失败回滚/清空、同 serial rebind、duplicate serial effective uid/隔离/往返迁移/无法归属安全保留、唯一 serial 稳定/无 serial path；旧断言自动 failover 的测试已改写。i18n 17；visual 39（截图按新行为重新生成：启动无 active 高亮，用户点击选择）。
- 规模：backend **4571 行**（原 4334）、tests/run_tests.py **2601 行/237 项**；其它不变（n68 3051、main 323、i18n 400、QML 10276、TS 4293/767、QM 91904、docs/ui 39）。
- 限制/待做：仍无第二真机；重复 serial 无法完美区分（冲突出现/消失身份会变化，历史共用数据无法拆分时保留）；静态 capabilities 未驱动 UI；feature 层仍 NANO68-specific（下一步抽象）。
- 237 + 17 项检查全通过；版本入口 1.111.3。

### v1.112.0 改动（2026-11-28，历史）

- 契约骨架：新增 app/devices/features/api.py（581 行）+ __init__.py（53 行）——FeatureUnavailable/FeatureResult；FeatureProvider ABC；9 个领域 ABC 骨架（全部 NotImplemented）；DeviceFeatures；CanonicalState 骨架；KeyboardSession Protocol。
- capabilities：DeviceCapabilities 增 detail/点号 supports/to_qml_dict（to_dict 仍 8 粗键）；NANO68 detail 全支持；backend 新增 capabilities Property + dev.capabilities/limits/schema/identity；47 个公开功能槽接 `_feature_guard`（NANO68 行为不变；fake 子集能力返回 ok=false/unsupported）。
- QML 门控：Main 导航按 cap 过滤、Lighting perkey、Keys performance、Config profiles/factory 区域显隐；旧后端/无 capabilities 全显示；缺失细分键回退粗根；NANO68 全 true 视觉不变。
- 测试 283（237 + 46：契约 16、backend 门控 13、QML harness 16+1）；i18n 17；visual 39；单真机 selftest 0 QML warning；qmllint 0。
- 明确未完成：真实 feature 仍在 backend 直连 n68、Nano68Adapter.features(path) 返回 None、CanonicalState 仅骨架、第二型号全功能未完成、Phase 1+ 才迁移 45 功能槽/2400 行；capabilities 是静态声明非设备上报；守卫消息暂英文未 i18n。
- 规模：backend **4837 行**、tests/run_tests.py **3299 行/283 项**、features 581+53、app/devices 1520 行、QML 10418（Main 954 + 页面 6992 + 组件 2452 + qmldir 20）；其它不变（n68 3051、main 323、TS 4293/767、QM 91904、docs/ui 39）。
- 283 + 17 项检查全通过；版本入口 1.112.0。

### v1.113.0 改动（2026-11-28，历史）

- providers：新增 app/devices/features/nano68/（约 2476 行）——Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless，session 由 backend 传入）；catalogs 从 backend 迁出；Nano68Adapter.features(path) 返回真实 facade，FakeAdapter 支持 features/raw_hid。
- backend 4837→4270 行：协议/字节实现迁入 providers；保留 busy/异步/路径重绑/回读校验/事务回滚重试/本地 profile/阈值/消息编排，旧私有 helper 保留同名 shim（委托 provider/catalogs）。
- 仍保留 n68 接触点：无 adapter 时 Nano68/Hid legacy fallback、_device_hid legacy、n68.decode_action/RATE_NAMES、load_dump/save_pre_restore/dump_to_dict/config_fingerprint、set_io_observer；高级键/restore 极端失败回滚与路径重绑编排仍在 backend；CanonicalState 仍骨架未全量投影。
- QML/i18n：DeviceCard 显示 identityWarning（重复 HID serial），DeviceLanding 传入；能力守卫消息改 T("当前型号不支持该功能") 并有英文翻译；新增 3 条翻译（TS 4311 行/770 条、qm 92533 字节）。
- 测试 384（283 + 101：provider/路由/契约/golden）；i18n 17；visual 39；单真机 selftest 0 QML warning。
- 规模：backend 4270、features/nano68 2476（catalogs 467/providers 1844/features+init 165）、tests 5219/384、app/devices 4064、QML 10440（Main 954 + 页面 6992 + 组件 2474 + qmldir 20）、TS 4311/770、QM 92533；n68 3051、main 323。
- 剩余/风险：无第二型号/第二真机；真机双设备/热插拔时序未验证；CanonicalState 全量投影未做；backend 旧 shim/路径回滚编排仍在；QML 仍有型号常量硬编码；能力守卫只对非 NANO68 fake 子集可见。
- 384 + 17 项检查全通过；版本入口 1.113.0。

### v1.114.0 改动（2026-11-28，历史）

- 官方 WebHID bundle 解包确认 NANO68/Pro/Plus/Ultra 共用 Fire controller/Nano68Profile/firmwareMark Nano68，仅 product ID/轴体/主题不同；只白名单 base 0x1064 + Pro 7 PID（0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143）+ Plus 0x1101，Ultra（0x11A1 等）/LL 不加入。
- n68.py 新增 NANO68_FAMILY/FAMILY_PIDS/family_info/is_family_pid/is_experimental/experimental_key/product_id_for_path；device_paths 接受 family PID，dump PID 跟随实际 path；Nano68Adapter matches/handles_path/_descriptor 按 PID 返回 Pro/Plus 型号；backend restore 校验接受 family PID、读状态保留 family model。
- 卡片/提示：DeviceCard 左上角常驻「实验性」角标（避开右上角 active/×）；进入配置前 LModal 警告（「%1 尚未经过充分测试，部分功能可能无法正常工作，请知悉。」+ HusCheckBox「不再提示」）；勾选并确认写 ui-settings.json 的 experimentalAcknowledged（按 model key：NANO68 Pro/NANO68 Plus）；不勾选每次提示；角标始终显示。新增 7 条相关翻译（TS 4363/780、QM 93597）。
- 测试 400（384+16：白名单/adapter/descriptor/卡片字段/ack 持久化/dump PID）；i18n 17；单真机 selftest 0 QML warning；qmllint 0。
- 规模：n68 3138、backend 4340（85 @Slot/25 Signal/11 Property）、ui_settings 103、nano68_adapter 133、tests 5290/400、QML 10621（Main 954 + 页面 6994 + 组件 2653 + qmldir 20）、TS 4363/780、QM 93597、docs/ui 39。
- 诚实限制：Pro/Plus 只是实验性白名单，协议证据来自官方 bundle 但无真机验证，写入前备份；Ultra 未发布不白名单；QML 型号硬编码/双设备真机时序等既有边界仍在。
- 400 + 17 项检查全通过；版本入口 1.114.0。

### 本轮 v1.115.0 改动（2026-11-28，CanonicalState 完整投影 + QML limits 去硬编码）

- CanonicalState：api.py 从骨架落地为完整投影（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra）；to_qml() 生成与旧 info_map 键集/值/顺序完全一致的扁平 dev map，to_dict() 提供 nested 视图；state provider 构建 canonical 后 info=to_qml()，snapshot 额外返回 canonical；golden 等价测试覆盖读序/device/cal_keymap/config_fp/layout labels/adv/keys 过滤/perkey/slots/board/limits。
- QML limits 去硬编码：Remap/Advanced layerNames/层数取 dev.layerNames/dev.limits.layers；Lighting 模式/侧灯列表取 dev.modes/dev.sideNames，offIndex/sideOffIndex/亮度速度范围与语义数组 mainForcedFullColor/mainNoSpeed/sideSpectrum/sideUsesSpeed/sideUsesColor 取 dev.limits.lighting（缺省回退 NANO68 常量）；Advanced 槽位 total 取 dev.slots；Keys/PerKey/Calibration/TestPage boardW/H 取 dev；MacroPage 槽数取 dev.limits.macroSlots（缺省 10）、CalibrationPage 深度/状态数组取 dev.limits.matrixKeys（缺省 128）；缺数据回退旧常量。像素回归 14 页最大差异 0.036%。backend 标签清理：n68.RATE_NAMES/decode_action 迁到 catalogs.rate_name/decode_action，直接 n68 引用 34→31（剩余 identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）。**nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）**：backend 新增 canonicalState Property；Main 给 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 传 canonical，LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除（空/旧 backend/无设备行为不变）；**MacroPage/ConfigPage 本轮接入（范围有限）**：Macro 取 `canonical.status.ok`/`canonical.limits.macroSlots`（dev 回退），宏数据仍独立走 `backend.readMacros`（canonical 无 macros 段）；Config 取 `canonical.status.ok`/`canonical.capabilities`（dev 回退），profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；**仍未迁移**：SettingsPage 等（DeviceLanding/Main shell 已迁移），flat dev 兼容层保留；
- 收尾功能：固件提示参数化（firmware_tested；基础 NANO68=1.10 一次性提示，Pro/Plus 为空不启用）；关于页清空本地数据（两步危险确认，删除 %LOCALAPPDATA% 下 LibreLions，不碰键盘配置；下次启动、日志打开前执行，失败保留标记重试）；关于页版本行提交哈希（git short hash/—，LIBRELIONS_COMMIT 覆盖）；首次启动默认主题跟随系统、配色默认紫、语言按 QLocale；设置页输入 blocker 修复卡片穿透；Pro/Plus 默认名 model-aware；Pro/Plus 保持可写（9 域 facade 完整开放，无真机验证，写入前备份）。
- 测试 434（400+34）；i18n 17；visual 44 图/14 对；单真机 selftest 0 QML warning；改动 QML qmllint 0 error。
- 规模：n68 3156、main 329、backend 4439（89 @Slot/25 Signal/11 Property）、ui_settings 121、i18n 431、features/api 708、state 304、catalogs 483、features/nano68 2544（providers 1896）、app/devices 4265、tests 5824/434、QML 11583（Main 991 + 页面 7824（LightingPage 678）+ 组件 2748 + qmldir 20）、TS 4439/794、QM 96387、docs/ui 44。
- 诚实剩余：无第二真机/Pro/Plus 真机；双设备时序未验证；**CanonicalState nested 仍未上 QML**（仅 provider/测试使用）；backend legacy n68 接触点（identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）仍在；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；capabilities 静态声明；打包/CI/签名/自动更新暂缓；日志不上传；官方网页驱动不参与锁。
- 434 + 17 项检查全通过；版本入口 1.115.0。

## 2. 当前 UI 结构/约定

- 侧栏顺序：改键 → 灯效 → 行程 → 高级键 → 宏 → 校准 → 配置。
- 灯效子页：自定义键灯；行程子页：性能。
- 设置页是主页右下角齿轮打开的独立全屏内容层，不占侧栏：
  - 顶部面包屑：首页 › 软件设置；点首页返回主页。
  - 左栏：界面设置 / 关于 LibreLions。
  - 每次打开设置都强制回到「界面设置」，即使上次停在「关于」。
  - 打开设置、切换设置子页都调用 Main 的 `resetFocus()`。
- 键盘测试页是主页右下角、设置齿轮左侧 12px（同一行）「键盘测试」pill 打开的独立全屏覆盖层，不占侧栏：
  - 点左上角「首页」面包屑或标题栏首页按钮关闭；Esc 作为可测试按键会被捕获并计入统计（Esc Shortcut 已移除）；
  - 与设置层互斥（打开测试页会先关闭设置层），打开时重置焦点；
  - 键盘图为固定物理布局（backend.testLayout() 读 app/layout.json，不依赖设备 keymap/labels），未连接设备也可显示与测试（可测键固定 67，@FN 显示「FN」）；
  - 只捕获本机窗口的按键事件，不产生设备 I/O、不与键盘通信；按下缩放/回弹、三态显示、「统计」面板（当前/最大同时/累计/已测试 N/67/最近按键/APM 3 秒）与清空；
  - 副标题为「按下键盘上的按键进行测试。」；标题+副标题整体右移 14px；页面无右上角「返回首页」按钮；
  - 重新进入页面会清空上次测试内容（复用 clearAll）；隐藏时只清按下防卡键，焦点变化不会误清空；
  - 黄色提示三行（部分按键可能由硬件处理而无法被捕获 / 更改过绑定的按键可能无法被正常捕获 / 测试需窗口在前台、只读本地按键不与键盘通信）；焦点丢失/切后台自动清空按下态。
- 灯效/宏未保存保护（v1.89）：
  - 每次进入灯效/宏页重置为设备当前状态：灯效 `syncFromDev`、宏 `backend.readMacrosQuiet()` 静默重读并重置选中宏步骤（不闪加载遮罩；显式「重新读取」仍走 `readMacros()` 保留提示）；不主动 refresh（不弹「已连接」提示）。
  - 有未写入修改时离开前拦截并记录目标（侧栏页、标题栏首页/设备页、灯效「自定义键灯」子页、面包屑返回、宏槽位切换），弹「配置未保存」对话框：留在此页 / 放弃并离开 / 保存并离开（保存为主色）。
  - 保存并离开走页面 `savePending`（灯效 `applyLight` / 宏 `writeMacro`），成功才跳转；失败留在当前页并保留 dirty；点当前页/同宏槽位、设备断开回首页不弹窗；显式「重新读取/刷新」按钮仍为直接重置语义。
- 弹窗设计规范（v1.91）：
  - 全项目弹窗统一使用 `app/qml/components/LModal.qml`（继承 HusModal，注册于 components/qmldir），不再直接使用 HusModal。
  - tone：none=无图标 / info=InfoCircleFilled + colorInfo / warning=ExclamationCircleFilled + colorWarning / danger=CloseCircleFilled + colorError；图标在标题左侧且与标题垂直居中。
  - 副标题只用 `description`（主题默认字号/颜色/行高）；bodyDelegate 只放输入控件等特殊内容；有图标时副标题与标题文字左对齐。
  - 底部按钮顺序 [取消][次操作][确认(主色)]，按钮统一 `focusPolicy: Qt.NoFocus`；输入型弹窗 tone=none，说明文字放 description。
  - 16 个弹窗已迁移：none 3 / info 3 / warning 8 / danger 2；既有 objectName（nameDialog / unsavedGuardDialog / applyProfileDialog / orphanCleanDialog 及 unsaved 三按钮）保留。
  - 确认后先关闭、再执行（v1.92）：会触发设备写入/跳转的确认弹窗一律先 `closeForWork()` 无动画关闭弹窗，再用 `Qt.callLater` 在事件循环下一拍执行写入/跳转，避免弹窗与全局忙碌遮罩同屏重叠。
- 下拉框清除规范（v1.102 起；v1.103 加大命中区）：16 个 HusSelect 按「空状态是否合法」区分——可清空/未选合法（业务有 -1/空处理）的保留 ×，必须有值的加 `clearEnabled:false`（只显示向下箭头）。当前 8 个保留 ×：AdvancedPage MT 单击/按住目标、DKS 动作 0-3、TGL 切换目标、MacroPage 宏步骤按键；8 个禁用清除：AdvancedPage 高级键类型/SOCD 模式/宏编号、KeysPage 轴体型号、MacroPage 步骤方向、PerformancePage 轮询率/防抖等级、SettingsPage 语言。8 个可清除下拉自 v1.103 起用 `components/LSelect.qml`（右侧透明命中层，整行高、约 30px/自适应宽，仅悬停有值时生效，点击等价 currentIndex=-1 + clickClear）。
- HusSegmented/LSegmented 用法（v1.102 起；v1.103 配色统一；v1.104 配色改 3 段）：用于 2-3 段互斥选择（主题 3 段宽 330、配色 3 段宽 330：默认紫/跟随系统/自定义），`block:true` 让每段等宽铺满；currentIndex 与外部状态双向同步时用 onXxxChanged 命令式回写，仅用户点击且值变化时保存一次。v1.103 起设置页改用 `components/LSegmented.qml`：轨道 colorFillSecondary、选中胶囊 colorPrimary、文字白色。
- 取色器与主题应用（v1.104）：LColorPicker 拖动只更新面板，`committed(color)` 仅在 popup 关闭时发出，SettingsPage 用 committed 调 `setCustomAccent` 一次；切换主题/配色统一走 Main `applyAppearance(action)`（BusyOverlay `showSpinner=false`、`textOverride="应用中…"`，30ms 后执行主题重算、40ms 后关闭）；标题栏主题按钮同样走该路径，初始加载仍保留转圈。
- 宏页拖拽与清空（v1.106）：拖拽命中层固定在 `stepList` 视口左侧拖动列（`macroStepDragHandle`，不随 delegate 回收），按 `contentY + mouse.y`（行高 44）计算行号，修复最小窗口自动滚动时拖拽中断；`finishStepDrag` 记录插入下标，model 更新/`forceLayout` 后用 `positionViewAtIndex(index, ListView.Center)` 定位到插入点；「清空列表」只清空当前编辑列表并 `refreshDirty`、不写设备（toast「已清空编辑列表（未写入设备），点「保存宏」后生效」），保存宏时才真正写设备。
- 危险操作/恢复出厂（v1.108 起；v1.108.1 调整 UI）：配置页「恢复出厂」卡片（v1.108.2 起透明背景 + 细边框、正常标题色；按钮为小号全称「恢复出厂设置」）仅设备连接时可用；强调色固定 #E5484D（hover #F06A6A / active #C93C42，白字，不跟随主题）；两步确认——第一步「恢复出厂设置」说明弹窗（红色「继续」/「取消」），第二步「二次确认」提示「校准数据不可从备份中应用」（红色「确认恢复」/「取消」），仅第二步确认后 `dismissForWork` + `Qt.callLater` 调 `backend.factoryResetAsync()`（备份→发送 0xEE→等待设备恢复→刷新，返回 saved），完成/失败由 `operationFinished` 收尾。CLI `factory-reset` 默认 dry-run，`--apply` 才发送且先自动备份。
- 后台线程（v1.109）：长操作 applyPerf / factoryReset 走单 QThread + `_HidOpWorker`；QML 调 `applyPerfAsync` / `factoryResetAsync` 立即得 pending，完成由 `operationFinished(op, result)` 统一收尾（成功 reload/updated，失败 toast）；同步 `applyPerf`/`factoryReset` 保留兼容；普通短读写仍在主线程；backup/restore 仍同步（GUI 无入口）；n68 observer 跨线程经 `ioActivityChanged` 队列信号回主线程。
- 设备锁（v1.109 起；v1.111.1 改为按设备）：`Hid` / `Nano68` 会话使用 `_device_lock_key(path, serial)`（serial 优先；无 serial 用 path hash）对应的 Windows named mutex `Global\\LibreLions-NANO68-DeviceLock-v2-<hash>`；多 named mutex 账本按锁名独立 handle/depth/owner——不同 key 并行、同 key 串行；Hid 先开 handle/HidD 读 serial 再取锁，Nano68 重入同一把、close 释放两层；默认 4s 超时抛 `DeviceBusyError`（含等待秒数/设备提示），崩溃 WAIT_ABANDONED 自动释放；`N68_DEVICE_LOCK_NAME` 强制所有设备共用一把锁（测试/兼容），`N68_DEVICE_LOCK_TIMEOUT` 可覆盖超时；公共 `device_lock()` 默认产品级锁仅 legacy/test helper；官方网页驱动/其它 HID 工具不参与该锁，无法自动检测。
- i18n（v1.110）：默认 zh_CN（中文源字符串，不加载 .qm）；en_US 在 app/main.py 加载 QML 前安装 QTranslator（app/translations/librelions_en_US.qm）。设置页「语言」下拉（简体中文默认 / English，`clearEnabled:false`）由 `app/i18n.py` 的 I18n 桥驱动；选择后保存 `ui-settings.json` 的 `uiLanguage`（保留 accentMode/customAccent/themeMode），并**立即自动重启到主页**：I18n.restartApplication → main.restart_application（释放 QLockFile 单实例锁 → QProcess.startDetached 拉起 `python -m app`/打包 exe → QTimer.singleShot 退出当前进程；失败则重锁并返回 False，设置页 toast「自动重启失败，请手动重新启动 LibreLions。」）。重启会回到主页、不保留当前页。选当前语言时直接忽略（SettingsPage + I18n.setLanguage 双重 no-op，不保存/不重启）；切换语言只保存 uiLanguage，**不现场 retranslate**（重译会触发 LSegmented 回调误存 accentMode），配色字段保持不变。新增用户可见文案：QML 写 `qsTr("...")`，Python/backend 写 `T("...")`（Qt 上下文 Backend），新增/修改后运行 `python tools/build_i18n.py` 重建 .ts/.qm；新增 n68 动态标签时在 backend 的 seed 列表补一条供提取。
- 多设备/HAL（v1.111，实验性）：backend 是单 active 门面——`devices`/`activeDeviceId`/`deviceCount`/`selectDevice`/`refreshDevices`；`selectDevice` 先乐观切换、读状态失败回滚旧 active，QML 仅 `ok===true` 才进配置页。DeviceLanding 按 0/1/多台渲染（多台响应式 Flow），`DeviceCard.qml` 处理卡片/active 角标/断连禁用。每设备 profile 目录按真实 `_device_uid` 独立；现有页面继续用 active backend，不传设备参数。`_device_session` 走 `app/devices/registry.adapter_for(path).open(path)`；HAL 统一 discovery/identity/session；NANO68 的 9 域功能实现已于 v1.113.0 迁入 `features/nano68/` providers（backend 只编排）；capabilities 自 v1.112 起驱动 QML 门控（旧后端全显示、缺失细分回退粗根）。新增型号：先实现 KeyboardAdapter（matches/enumerate/probe/open）并注册，再参考 NANO68 实现自己的 providers 才能全功能（第二型号未完成）。选择语义（v1.111.3）：不再自动 failover/自动选设备——active 拔出（2 次 poll，同 serial 重枚举可 rebind 除外）只清空并回首页，用户点卡片；`_check_home_arrival`/refresh/refreshDevices 无 active 时不自动选、不读任意键盘；selectDevice 失败时 previous 在则恢复、不在则清空（不切别的），QML 留主页 toast。**功能抽象（v1.112 Phase 0 → v1.113 Phase 1）**：`app/devices/features/nano68/` 已实现 Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless、session 由 backend 传入）+ catalogs；`Nano68Adapter.features(path)` 返回真实 facade，FakeAdapter 支持 features/raw_hid；backend 只保留编排/策略（busy/异步/path 重绑/回读/回滚/profile/消息）与同名旧 shim。`DeviceCapabilities.to_dict()` 仍 8 粗键、`to_qml_dict()`/`supports()` 支持 detail 点号键；backend `capabilities` Property + `dev.capabilities/limits/schema/identity`，47 个公开功能槽走 `_feature_guard`；QML Main/Lighting/Keys/Config 按 caps 显隐（无 map 全显示、缺失细分回退粗根），DeviceCard 显示 identityWarning，守卫消息已 T() 并翻译。**仍未完成**：backend 保留 legacy n68 fallback/_device_hid/n68.decode_action 等接触点；CanonicalState 已于 v1.115 完整投影（见下）；第二型号未全功能；caps 是静态声明非设备上报；QML 仍有型号常量硬编码。**NANO68 家族（v1.114.0）**：n68.py 的 `NANO68_FAMILY` 只白名单 base 0x1064 + Pro 7 PID（0x106B/0x106D/0x10FF/0x1100/0x110C/0x113A/0x1143，model NANO68 Pro）+ Plus 0x1101（NANO68 Plus），Ultra/LL 不加入；`family_info()`/`is_experimental()`/`experimental_key()`/`product_id_for_path()`；device_paths/dump/restore/adapter 均按 PID 处理。QML：DeviceCard 左上常驻「实验性」角标，进入配置前 LModal 警告 + HusCheckBox「不再提示」；勾选并确认写 ui-settings.json 的 `experimentalAcknowledged`（按 model key），不勾选每次提示，角标始终显示。**诚实**：Pro/Plus 无真机验证（官方 bundle 同 controller 仅为协议证据），写入前备份；Ultra 未发布不白名单。**CanonicalState/QML limits（v1.115.0）**：`app/devices/features/api.py` 的 CanonicalState 完整投影（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra），`to_qml()` 生成与旧 info_map 键集/值/顺序一致的扁平 dev map（QML 兼容），`to_dict()` 提供 nested 视图；state provider 构建 canonical 后 info=to_qml()，snapshot 额外返回 canonical。QML：Remap/Advanced layerNames/层数、Lighting modes/sideNames/limits.lighting、Advanced slots、Keys/PerKey/Calibration/TestPage boardW/H 改取 dev；MacroPage 槽数取 dev.limits.macroSlots（缺省 10）、CalibrationPage 深度/状态数组取 dev.limits.matrixKeys（缺省 128）；canonical limits 含 keys=68、matrixKeys=128（校准索引空间，勿与 keys 混用）、macroSlots=10、limits.lighting 语义数组 mainForcedFullColor[1,5]/mainNoSpeed[2,3]/sideSpectrum[1]/sideUsesSpeed[0,1,3]/sideUsesColor[0,2,3]；LightingPage 取 dev.limits.lighting（缺省回退 NANO68 常量）；backend 的 n68.RATE_NAMES/decode_action 迁到 catalogs.rate_name/decode_action（直接 n68 引用 34→31，剩余 identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）；nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）（backend canonicalState Property → Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除；MacroPage/ConfigPage 本轮接入（范围有限）：Macro 取 canonical.status.ok/limits.macroSlots（dev 回退）、宏数据仍独立走 backend.readMacros（canonical 无 macros 段）；Config 取 canonical.status.ok/capabilities（dev 回退）、profiles/本地文件仍按原逻辑；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍未迁移、flat fallback 保留）；像素回归 14 页最大差异 0.036%。收尾：firmware_tested 一次性固件提示（基础 NANO68=1.10）、关于页清空本地数据（两步危险确认，删 %LOCALAPPDATA% 下 LibreLions，不碰键盘配置，下次启动执行/失败重试）、版本行提交哈希（git short hash/—，LIBRELIONS_COMMIT 覆盖）、首次启动默认值（主题跟随系统/配色默认紫/语言按 QLocale）、设置页输入 blocker、Pro/Plus 默认名 model-aware、Pro/Plus 保持可写。**剩余**：nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）（SettingsPage 等（DeviceLanding/Main shell 已迁移）仍消费扁平 dev、flat fallback 保留）；backend legacy n68 接触点（identity/family、legacy fallback、本地 dump/restore 策略、raw Hid fallback）仍在；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动；caps 静态声明；打包/CI/签名/自动更新暂缓；日志不上传。重复 serial（v1.111.3）：serial 仅是 USB 描述符、不保证唯一；多设备 present 同 serial 用路径限定 effective uid `serial:<serial>#p:<sha1(path)[:8]>`，卡片/名称/profile 隔离并带 `identity_ambiguous`/`identityWarning`（每 serial warning 一次）；冲突出现/消失时 active 的 serial-only profile/名称往返迁移，历史共用目录无法拆分时保留+warning；无 serial 仍 path hash。path 重枚举按 serial 兜底；同路径换机 absent→present 重 probe；断连卡按扫描 TTL 清理。**锁（v1.111.1 起按设备）**：`_device_lock_key(path, serial)`（有 serial 用 `serial:<serial>`，否则 `path:<sha1(lower(path))[:16]>`）→ `_device_lock_name_for_key` 生成 `Global\\LibreLions-NANO68-DeviceLock-v2-<hash>`；多 named mutex 账本按锁名独立 handle/depth/owner，不同 key 并行、同 key 串行；Hid 先开 handle 并用 HidD 读 serial 再取对应锁，Nano68 重入同一把；`N68_DEVICE_LOCK_NAME` 强制单锁（测试/兼容），`device_lock()` 默认产品锁仅 legacy/test helper。**UID/迁移（v1.111.2）**：`n68._device_uid` serial 非空返回 `serial:<serial>`（换口/重枚举稳定），否则 `no-serial:<sha1(lower(path))[:12]>`；`legacy_device_uid(path, serial)` 旧格式只用于迁移。backend 首次识别 active 时 `_apply_device_identity` → `_migrate_legacy_device_data`：旧 profile 目录在新不存在时 `os.replace` 移动；新旧冲突保留新、旧目录不删（log warning）；devices.json 旧 uid 名称在新无名称时改名，冲突保留新；每 (legacy,new) 每进程一次，重启后旧目录不在即 no-op；失败 log 且连接继续。设计细节见 [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md)。
- 忙碌遮罩（v1.93 起；v1.105 修正转圈范围）：BusyOverlay 使用 Overlay 层 Popup 覆盖整个窗口（含自绘标题栏），忙碌期间拦截标题栏/窗口按钮的 QML 点击，初始加载（forceVisible）同样覆盖整窗；颜色/旋转图标/文案不变。转圈规则：只有主题/配色「应用中…」遮罩无转圈，设备读写等常规忙碌与初始加载均保留转圈（`showSpinner = !applyingAppearance || initialLoading`）。已知限制：HusWindow 原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口（QML 拦不到原生命中），按钮点击已被拦截。
- 动画约定：
  - 配置页内部换页：页面区域淡入 + 上浮（180/220ms）。
  - 首页 ↔ 配置：整个 content 120ms 淡入；配置→首页为立即切换 + 首页 120ms 淡入，不带上浮。
  - 打开设置：整个 content 120ms 淡入，不带上浮。
  - 设置子页切换：淡入 + 上浮。
  - 重要：设置页自身不要再加入进场动画；`openSettings()` 已统一触发 contentFadeIn。
- 滚动：
  - 可滚动区域均使用 `ScrollBar.vertical` + `boundsBehavior: Flickable.StopAtBounds`。
  - 重新进入页面会重置到顶部。
  - 改键页只滚动键值网格，应用按钮/说明固定。
- 焦点：
  - 页面按钮统一 `focusPolicy: Qt.NoFocus`，防止空格误触。
  - 页面/子页切换、设置打开和子页切换都重置焦点。
- 主题/强调色：
  - 主题默认深色，持久化到 `%LOCALAPPDATA%\LibreLions\ui-settings.json`。
  - 配色默认跟随系统，使用 `HusSystemThemeHelper.themeColor` 作为主题主色。
  - 自定义色用 LColorPicker；跟随系统时选择器禁用但保留自定义值，不会被系统色覆盖。
  - 主题/强调色均持久化；启动时 `app/main.py` 的 setup_theme 读取主题。
  - 本机当前 ui-settings：themeMode=0（浅色）、accentMode=custom、customAccent=#722ed1；删除该文件会回到默认深色。
- 配置页：
  - 侧栏有鼠标悬停浅灰高亮。
  - 导出配置时会把当前配置名清洗后填入系统保存框文件名，并保留上次目录。
- 本地配置、pre-restore 快照、日志路径等见 README。

## 3. 关键文件

- `app/qml/Main.qml`：窗口、侧栏、页面栈、页面切换/首页过渡、设置层、键盘测试覆盖层、焦点/滚动重置；v1.89–v1.105 的未保存拦截/LModal/BusyOverlay/applyAppearance/showSpinner 不变；v1.112.0 导航按 capabilities 过滤（旧后端全显示）（976 行；v1.115 给 10 个页面传 canonicalState）。
- `app/qml/pages/LightingPage.qml`：灯效页（555 行）；v1.89 起含未保存保护（表单快照 dirty、`savePending`/`discardPending`、进入 `syncFromDev` 重置）；v1.110.4 起重新进入时 `pageFlick.contentY = 0`（最小窗口可滚动时回到顶部）。
- `app/qml/pages/MacroPage.qml`：宏页（834 行）；v1.89 起含未保存保护（步骤快照 dirty、宏槽位切换 guard、`savePending`/`discardPending`、进入重新读取）；v1.90 起进入自动重读改用 `readMacrosQuiet()` 静默读取；v1.106 拖拽命中层固定 + 插入定位 + 清空列表只清编辑。
- `app/qml/pages/KeysPage.qml`：行程/RT/死区与全局断触优化页（868 行）；v1.110.1 英文布局修复：轴体下拉一行、应用轴体按钮另起一行占满宽度，说明文字可换行，三个批量按钮 Flow 自动换行（右栏 width=380 无溢出）。
- `app/qml/pages/SettingsPage.qml`：设置页 UI、面包屑、主题/配色（LSegmented 分段选择器：主题 3 段、配色 3 段默认紫/跟随系统/自定义）、语言下拉（v1.110 由 i18n 桥驱动 zh_CN/en_US；v1.110.1 起选择后立即自动重启；v1.110.3 起选当前语言直接忽略、切换不现场 retranslate）、关于页（836 行）；v1.104 起取色器 `committed` 关闭后提交、主题/配色走 `applyAppearance`；v1.94 起关于页含版权卡「项目许可证：Apache License 2.0」与「开源许可声明」LModal（info tone、940 宽、左侧 9 项列表 + 右侧只读等宽全文）；v1.95 起关于卡新增 Qt/PySide6（LGPL-3.0 动态链接）醒目声明；v1.96 更新为 PySide6 三选一许可说明（LGPL-3.0/GPL-2.0/GPL-3.0，本项目选 LGPL-3.0）；v1.97 版权措辞改为「归各自的著作权人所有（详见源码文件头部声明）」，许可文本区新增右键菜单（HusContextMenu：「复制 / 全选」）；v1.98 许可文本区选中文字亮色 #ffffff/暗色主题默认、边框恒为 colorBorder 灰色；v1.99 尝试修复滚动后切换条目空白（真实窗口仍复现）；v1.100 改为每次切换条目用 Loader 销毁并重建 HusTextArea；v1.101 重建期间显示「加载中…」占位（≥80ms）+ 新查看器 160ms OutCubic 淡入（loading/viewerOpacity/fadeIn/loadGeneration 状态机、代次校验）。
- `app/layout.json`：68 键物理布局（447 行；底行 SPACE 7u、RAlt/@FN/RCtrl x10/11/12、方向键 x13/14/15，16 列无空洞；KeysPage/RemapPage/TestPage/DeviceLanding 共用）。
- `app/qml/components/DeviceLanding.qml`：设备主页 + 右下角设置齿轮左侧 12px 的「键盘测试」入口（542 行）；v1.109.1 空状态 ColumnLayout `verticalCenterOffset: -24`；v1.111 多设备：由 backend.devices 驱动 0 空状态/1 台 480×410 居中大卡/多台响应式 Flow（宽 2 列/窄 1 列+滚动），页头显示 connectedCount。
- `app/qml/components/DeviceCard.qml`：多设备卡片（v1.111 新增，272 行）：名称/型号/固件/序列/连接态、active 高亮+「当前设备」角标、断连变暗不可点；点击非 active 卡先 selectDevice。
- `app/qml/pages/TestPage.qml`：键盘测试页（923 行；固定物理布局（backend.testLayout()，无设备也可用、@FN 显示 FN）、本地按键事件捕获、按下缩放/回弹、三态与「统计」（APM 3 秒/清空）、重进清空、三行提示、面包屑/标题栏首页按钮关闭（Esc 计入按键统计），无设备通信）。
- `app/qml/components/KeyboardView.qml`：键盘图组件（426 行）；v1.84 新增可选 `testPressed` / `testTested` 三态参数与按下缩放/回弹动画，其它页面不受影响。
- `app/qml/pages/AdvancedPage.qml`：高级键编辑（1190 行）；v1.83 起含孤儿槽位检测 warning 与「清理」入口（确认后调 `backend.cleanOrphanSlots()`）；v1.102 起表单下拉用 `syncFormSelects()` 在切换按键时命令式回写。
- `app/qml/pages/ConfigPage.qml`：本地配置、导入/导出（含导出文件名预填）（681 行）；v1.108 底部新增恢复出厂卡片与确认弹窗，v1.108.1 起为正常标题「恢复出厂」、固定红 #E5484D 强调、两步确认（「恢复出厂设置」→「二次确认」）；v1.108.2 起卡片透明背景 + 细边框、按钮为小号全称「恢复出厂设置」。
- `app/qml/components/LColorPicker.qml`：HusColorPicker 包装（94 行）；禁用时变灰；v1.104 新增 `committed(color)` 信号（仅 popup 关闭时发出），供主题重算延后提交。
- `app/qml/components/BusyOverlay.qml`：全局忙碌遮罩（117 行）；v1.93 起改为 Overlay 层 `T.Popup`，覆盖整个窗口（含自绘标题栏）并拦截 QML 点击，行为/颜色/文案不变；v1.104 新增 `showSpinner`（false 时显示无转圈小卡片，高度 96）；v1.105 由 Main 绑定为 `!applyingAppearance || initialLoading`（仅应用中遮罩无转圈）。
- `app/qml/components/LSelect.qml`：清除命中区加大版 HusSelect（43 行；右侧透明命中层，整行高、宽约 30px/按控件宽自适应，仅悬停有值时生效，点击等价 currentIndex=-1 + clickClear）。
- `app/qml/components/LSegmented.qml`：Settings 分段选择器（59 行；轨道 colorFillSecondary、选中胶囊 colorPrimary、文字白色）。
- `app/qml/components/LModal.qml`：全项目统一弹窗外壳（188 行）；继承 HusModal，提供 tone 图标（none/info/warning/danger）、description 副标题与 [取消][次操作][确认] 底部按钮；v1.91 起 16 个弹窗全部迁移；v1.92 新增 `closeForWork()`（确认后先无动画关闭再执行写入）。
- `app/theme_bridge.py`：强调色桥接、应用主题主色、持久化（88 行）；v1.104 新增 default 模式（#722ED1），setAccentMode 允许 default/system/custom。
- `app/ui_settings.py`：`ui-settings.json` 读写（themeMode/accentMode/customAccent/experimentalAcknowledged；v1.115 首次默认值/固件 ack/清空标记，121 行）。
- `app/main.py`：版本、启动、主题初始化、`themeBridge` context property（323 行；启动按 uiLanguage 加载 QTranslator；语言切换自动重启 handler：释放 QLockFile + QProcess.startDetached + 退出；aboutToQuit 的 `teardown_qml()`：先关根窗口/销毁 QML 引擎再 `backend.shutdown()`，关闭期 QML 警告降 DEBUG；支持 `--selftest` / `--shots` / `--shots-dark`；GUI 设 `N68_DEVICE_LOCK_TIMEOUT=1.0`）。
- `app/i18n.py`：界面语言持久化 + QTranslator 安装/卸载 + QML i18n 桥 + Python `T()` helper（v1.115 首次启动按 QLocale 选默认语言，431 行）。
- `app/translations/librelions_en_US.ts` / `.qm`：英文翻译源（762 条、4264 行、0 unfinished）与编译产物（91618 字节）；v1.110.1 替换手动重启提示条目。
- `tools/build_i18n.py`：翻译提取/编译（lupdate + Python T() seed、lrelease；支持 `--extract` / `--compile`，默认两者都做并保留已有翻译）（326 行）。
- `app/backend.py`：QML ↔ n68.py；`appVersion()`、`openLogFolder()`、主题设置槽；v1.82 起高级键绑定事务化回滚（`_adv_undo_*` / `_adv_failure_message`）、孤儿槽位 `orphanReport()` / `cleanOrphanSlots()`、restore/applyPerf 连续遮罩与阶段文案；v1.85 新增只读静态布局槽 `testLayout()`；v1.90 新增静默读取槽 `readMacrosQuiet()`；v1.94 新增只读许可目录槽 `licenseCatalog()`（无设备 IO）；v1.95 在 Qt/PySide6 条目正文前生成「合规提示（LGPL-3.0 动态链接）」块；v1.96 更新为「PySide6 三选一许可」块并依次附 LGPL-3.0、GPL-3.0、GPL-2.0 全文；v1.97 版权措辞改为「归各自的著作权人所有」、catalog 的 Qt license 字段精简为「LGPL-3.0 / GPL-2.0 / GPL-3.0」；v1.108 新增恢复出厂槽 `factoryReset()`；v1.109 新增后台 QThread + `_HidOpWorker`、`applyPerfAsync`/`factoryResetAsync`、`operationStarted`/`operationFinished`、`ioActivityChanged`（worker/shutdown 加固）；v1.110 用户可见文案统一包 `T()`（Backend 上下文）；v1.111 新增多设备门面 devices/activeDeviceId/deviceCount/selectDevice/refreshDevices；v1.111.1 注释同步 per-device 锁；v1.111.2 UID 首次识别 + 旧 profile/名称迁移；v1.111.3 用户选择/重复 serial；v1.113.0 provider 迁移；v1.114.0 family/实验性；v1.115.0 canonicalState Property（nested pilot）/commitHash/清空本地数据/固件提示 ack/model-aware 默认名（89 个 @Slot / 25 个 Signal / 11 个 @Property，4439 行）。
- `app/devices/`（HAL，4265 行）：`descriptor.py` 208 / `base.py` 131 / `nano68_adapter.py` 133 / `registry.py` 194 / `fake_adapter.py` 231 / `__init__.py` 59 + `features/`（api 708 + init 57；`nano68/` 2544：providers 1896 + catalogs 483 + features/init 165）；backend `_device_session` 经 registry 打开 session；backend 直接 n68 引用 34→31。
- `licenses/`：9 份许可证文本；v1.94 新增 `colorama-BSD-3-Clause.txt`、`win32-setctime-MIT.txt`、`Python-PSF-LICENSE.txt`；v1.96 新增 `GPL-2.0.txt`（官方 SPDX GPL-2.0-only 全文），与 THIRD_PARTY_NOTICES.md 及关于页许可窗口对应。
- `n68.py`：驱动核心 + CLI（3156 行）；按物理设备锁 + serial 优先 UID；v1.114.0 NANO68_FAMILY 白名单（base 0x1064 + Pro/Plus 实验性，Ultra/LL 排除）；v1.115.0 family firmware_tested/default_name 元数据；v1.82 新增纯函数 `orphan_slots()` 与子命令 `clean-orphans`（默认 dry-run），dump 增加 `schema=1`；v1.87 修复 `resolve_key()` 裸数字解析（KC 名字优先，0-9 → KC_0..KC_9，原始键码用 0x 前缀）；v1.108 新增 `factory_reset()`（0xEE 空 payload）与 CLI `factory-reset`（默认 dry-run，--apply 先备份再发送）。
- `tests/run_tests.py`：离线协议/后端测试（5824 行，**434** 项 check，含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/nested pilot/收尾功能/QML 发布自检）；`tests/i18n_check.py`：i18n 检查（157 行，17 项）；`tests/visual_check.py`：截图结构/亮暗差异检查（186 行，44 图/14 对）。
- `docs/MULTIDEVICE.md`：多设备/HAL 设计文档（112 行，实验性；HAL 架构图/接口/多设备语义/接入新型号步骤/限制/测试）。
- `app/qml/pages/SettingsPage.qml` 的 `githubUrl` 目前硬编码为 `https://github.com/wmrasw/LibreLions`，发布前请和用户确认。

## 4. 验证命令

```bash
python tests/run_tests.py     # 434 项离线测试，无需设备（含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能）
python tests/i18n_check.py    # 17 项 i18n 检查（语言隔离/翻译完整性/QML qsTr 覆盖/同语言 no-op/切换保留 accent）
python tools/build_i18n.py    # 重建 app/translations/*.ts/.qm（--extract / --compile 可分开）
python tests/visual_check.py  # 44 图/14 组亮暗对结构检查（含实验性/固件/关于页证据与 2 张 fake 多设备证据，需先有截图）
python -m app --shots         # 浅色 14 页截图（含设置/关于/许可/键盘测试页），需要设备连接
python -m app --shots-dark    # 暗色 14 页截图（输出 *-dark.png），需要设备连接
python -m app --selftest      # 单真机只读自检（0 QML warning/0 ERROR）；多设备时序无真机验证
```

- 当前测试结果：434 项主测试 + 17 项 i18n check 全通过；visual_check 44 图/14 对全 PASS；单真机 selftest 0 QML warning/0 ERROR。
- `--shots` 现包含设置页/关于/许可页（浅色 14 页），`--shots-dark` 输出对应暗色 14 页；截图脚本不写用户 `ui-settings.json`。
- 本机当前存在 `%LOCALAPPDATA%\LibreLions\ui-settings.json`（用户本地主题/强调色/语言设置；当前 uiLanguage=en_US），不要随意删除或覆盖。
- 日志检查（v1.110.2）：`python -m app --selftest` 后查看 `%LOCALAPPDATA%\LibreLions\logs\librelions.log`，退出/重启流程不应再出现 `QML:` WARNING 或 `Cannot read property ... of null`（关闭期已降 DEBUG）。

## 5. 设备状态/风险（重要）

- **当前设备状态（2026-11-27 v1.108 真机验证后）：已按用户明确授权执行一次恢复出厂设置，设备处于出厂默认状态**：键位/灯效/宏/性能/高级键等配置已被重置；复位前 `cal status` 显示 19 个键 calibrated；复位后 `cal_get` 无回复（固件 0xAA 本就不支持读取），而 `cal status` 的 debug reports 只在按键时产生，本次采样未按键，**不能据此判断校准是否被清除**（校准数据固件不可读/不可备份）。
- 复位前完整配置备份：`backups/FACTORY-TEST-before-20261127-202317.json`（另有 after 对照）；设备端 pre-restore 快照：`%LOCALAPPDATA%\LibreLions\pre-restore\pre-restore-20261127-202320-931.json`。**未经用户明确同意不要 restore 这些备份**；是否恢复配置/重新校准由用户决定。
- **当前基准（v1.108 恢复出厂后，2026-11-27 20:29 新建）**：`backups/BASELINE-FACTORY.json`（时间戳副本 `backups/BASELINE-FACTORY-20261127.json` 与 `backups/FULL-BACKUP7-20261127-202903.json` 内容相同），配置指纹 `e548b78f3bc5723765c9504beacbb196e1569dd4bc03a505f0b4bd240e1eb08f`；两次独立 dump 逐块一致。**校准数据不在此备份内**（HID 不可读）；复位后校准状态未验证，验证方法见下；未经用户同意不要 restore 备份。
- 校准状态验证：运行 `python n68.py cal status --seconds 10`，期间按几个键；若报告出现 `calibrated(cnt=0xFF)` 说明校准仍在，若按键后 `cnt` 不是 0xFF 才需要重新校准。仅“没有 reports”不等于校准丢失（debug 报告只在按键时产生）。
- 历史基线（复位前）：`backups/FULL-BACKUP6.json`（func/travel/4 层键位/宏/灯效等）。v1.108 复位前设备曾与该基线完全一致；现在不要再按“当前设备与 FULL-BACKUP6 一致”判断。
- 当前基准状态（2026-11-27 恢复出厂后）：固件 1.10（build Apr  7 2025,18:22:58）；func / app / travel / 4 层键位 / 宏 / DKS / 逐键 RGB / MT / TGL 全部已读回并保存到上述基准；高级键占用 MT 0/32、DKS 0/32、TGL 0/32（clean-orphans 检查 OK）。
- 历史记录（复位前，2026-11-26 20:28 清理孤儿槽位后）：func / app / travel / 4 层键位 / 宏 / DKS / 逐键 RGB / MT / TGL 全部与 FULL-BACKUP6 相同（整机指纹 `8e152910…`）；高级键占用 MT 0/32、DKS 0/32、TGL 0/32。
- 清理前状态与成因（2026-11-26 复核）：
  - 清理前 MT slot0=`10 00 06 14 00 19`、slot1=`10 00 19 14 00 06`（OKS C↔V 的槽位结构：本方动作 + `0x14 00 对方键码`），TGL slot0=`10 00 41`（动作=F8）；三者均无 keymap 条目引用（`python n68.py adv` 显示 `keymap entries with advanced types: 0`），但 UI 高级键页按槽位占用显示 MT 2/32、TGL 1/32，且整机指纹与 FULL-BACKUP6 不同。
  - **成因：v0.62（2026-11-25）之前的 CLI 改键/重绑路径（remap 及部分 bind-*）在写新 keymap 前没有释放旧高级键槽位**（README v0.62 记录了该修复）。残留字节形态正好是“OKS 配对 + TGL 绑定”写过的槽位数据，而 keymap 已被改回普通键、槽位未清。
  - 时间线证据：`backups/` 里 11-23 23:32 之前的全部备份 MT/TGL 均为 0；11-24 22:19 的代码快照 `backups/code-before-cal-20261124.zip` 中 n68.py 仍只有 1 处 `_release_advanced`（CLI 未释放）；11-26 17:45 的两份 pre-restore 快照已带这 3 个孤儿槽位（与 FULL-BACKUP6 仅差 MT/TGL）。因此残留产生于 11-24～11-25 的高级键手工测试，v0.62 修复后该缺陷不再产生孤儿槽位。
  - 清理前的完整备份：`backups/pre-orphan-clean-20261126-202850.json`（本地材料，不入库）。
- **残余风险（v1.83 更新）**：高级键绑定已事务化——失败自动回滚旧 keymap/槽位/travel，回滚失败还会自动清理无引用孤儿槽位；同时提供 `orphan_slots()` / `clean-orphans` / `orphanReport()` / `cleanOrphanSlots()` 供检测与清理。仍可能的残余：回滚本身也失败时只能尽力清理 + 提示重试；GUI 入口已在 v1.83 完成（高级键页检测 warning +「清理」按钮），遇到异常也可先用 `python n68.py clean-orphans` 只读检查。
- **不要为了“校验基线”直接 restore-all / 覆盖用户设备配置**。当前设备处于出厂默认状态（v1.108 授权复位），是否恢复配置由用户决定；只有用户明确要求时才写备份。
- 本轮（v1.108）按用户授权执行恢复出厂设置（0xEE）并完成真机验证；设备已复位、校准状态未验证（见上）。
- 设备读写仍可能被官方网页驱动/HID 工具抢占；同一时间只允许一个程序操作键盘。
- 主题/强调色/设置页相关代码不要重新引入已撤回的“设置页自身进场动画/额外 stop 逻辑”。

## 6. 建议后续

1. 亮色/暗色逐页截图回归：设备选择页 + 9 个配置页 + 键盘测试页（v1.86 布局/入口调整已完成，但尚未逐页做亮/暗截图回归）。
2. HID I/O 迁到后台线程（优先级下调：当前连续遮罩 + 阶段文案已缓解观感，暂不阻塞日常使用）。
3. 确认 GitHub 仓库地址是否需要修改/隐藏（SettingsPage 的 githubUrl 目前硬编码 `https://github.com/wmrasw/LibreLions`）。
4. 手动验证 Windows 原生保存对话框中导出文件名预填是否生效（不同文件选择器后端可能表现不同）。
5. 设置页截图可纳入 `--shots` 或单独生成脚本（键盘测试页已纳入 --shots）。
6. 键盘测试页可扩展：记录按键历史、测试结果导出（当前只有实时统计，关闭页面即清空）。
7. 语言目前只有简体中文；若要英文需补 i18n。
8. 发布前检查：版本已统一 v1.115.0；离线测试 434 项（含 fake 多设备 + per-device 锁 + UID/迁移 + 选择/冲突 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能）+ i18n check 17 项 + visual_check 44 图/14 对全 PASS；单真机 selftest 通过；LICENSE/NOTICE/THIRD_PARTY_NOTICES 齐全；分发包携带 `LICENSE`、`licenses/`（含 LGPL-3.0/GPL-3.0/GPL-2.0 全文）、`THIRD_PARTY_NOTICES.md`；二进制分发用 PyInstaller `--onedir`（不要 onefile 隐藏 Qt）；应用内关于页/「开源许可声明」窗口的 LGPL-3.0 声明可见（版权、许可证全文、源码获取方式），不得添加限制替换 Qt 库/反向调试的条款。

## 7. 新对话开场建议

> 先读 HANDOFF.md、README.md、docs/MULTIDEVICE.md 和要改的 QML/Python 文件；当前设备已按授权恢复出厂（见 §5），未经用户同意不要 restore 任何备份；固件刷写不提供，恢复出厂命令危险。下一步多设备/HAL：真机验证（Pro/Plus/双设备，写入前备份）、SettingsPage 等（DeviceLanding/Main shell 已迁移）剩余 nested canonical 迁移（10 页已迁移）、清理 backend 残余 n68 接触点/旧 shim/路径回滚编排、backend legacy/identity 与灯效语义收尾（灯效语义数组/校准矩阵/宏槽数已数据驱动）、第二型号全功能；打包/CI/签名/自动更新按用户要求暂缓；重复 serial 已由 v1.111.3 路径限定身份隔离（但冲突身份会随出现/消失变化、历史共用数据无法拆分）；无 serial 仍按 path。UI/文案改动后跑 tests/run_tests.py（434 项）、tests/i18n_check.py（17 项，新增用户可见文案需补 qsTr/T()）、tests/visual_check.py 和 app --shots / --shots-dark（需设备）；改翻译后跑 tools/build_i18n.py 重建 .ts/.qm。
