# LibreLions 路线图（v1.115.0，2026-11-28）

基于 AUDIT.md 的审计结果。原则：先保证配置不丢/不写坏，再增加功能，最后才碰固件升级。

## 已完成（最近）

- 配置写入全链路回读；备份/恢复与全盘基线验证。
- 死区/MT/RT/高级键范围与冲突保护。
- 宏拖拽排序（变暗、悬浮条、插入线、立即同步、拖拽时锁定滚动）。
- 弹窗确认/取消关闭；SOCD 下拉显式同步。
- 键灯页亮色对比度修复；GUI 单实例锁。
- 危险 FN 守卫修正、PgDn token 修复、restore func 重枚举容忍、实时上报失败回滚。
- 全局加载遮罩、批量写入确认、restore VID/PID 校验与失败自动回滚。
- 灯效/行程/性能控件重新读取同步、行程页滚动、宏列响应式、主题 Canvas 重绘、文件日志。
- 行程/高级键窄窗口侧栏自适应、快速读取不弹全屏遮罩。
- 设备选择页 + 返回导航，配置页移除设备页；设备卡片按参考图居中微调，顶部状态栏与卡片层次再调；卡片扁化并做上下渐变分层，hover/按下高亮抄 HusButton 逻辑；支持本地可选官方图并自动回退；侧边栏改为 ATK 风格设备卡 + 自绘导航，顶栏/返回按钮/灰色状态提示精简；品牌行加首页按钮与安全边距；设备卡支持自定义名称与默认名称恢复；备份页合并为本地配置管理页；修复新建配置 Slot 参数；配置弹窗先关闭再执行后台操作，同时保留正常动画；配置指纹匹配与板载未备份提示；全局消息提示使用官方 HusMessage 派生的 BottomMessage，从底部向上堆叠；板载配置行与普通配置行视觉对齐，badge 左对齐，板载行主色高亮；pre-restore 快照归档到 LocalAppData 并保留最近 10 份；忙碌遮罩与弹窗暗度统一为主题 colorBgMask；首次启动无设备时显示空状态而非未连接设备卡；MacroPage 无设备时不再预读宏；修复重复 onVisibleChanged 导致 QML 加载失败；断开设备卡支持关闭并回到空状态；关闭按钮缩小弱化；每 2.5s 轻量探测设备在线，配置页断连提示并回首页；主页无设备时每 5s 自动等待接入；标题栏使用 HusCaptionBar 自绘品牌区；首页入口移到标题栏且恢复「↶ 首页」样式，紧靠 LibreLions 标题；侧栏品牌行移除；分页横向分割线移除，仅保留左右分栏的 colorBorder 竖线；移除卡片外圈白线框，保留配置高亮；左右分栏统一 380px 右栏、分割线位置与键盘初始位置；行程页最小窗口紧凑布局修复遮挡；RT 应用到全部同时写入按下/抬起 RT，新增死区应用到全部；宏页无步骤空状态；宏拖拽卡与键盘悬停提示卡描边跟随主题 colorBorder；行程页未选键时隐藏参数区，与高级键一致；主导航重组为 7 页，键灯/性能改为子页；子页入口改为带标准描边的相关设置卡，顶部使用可点击面包屑；导航命名恢复灯效/行程/改键，默认进入改键；入口卡背景与按钮统一，主页仅保留内描边并使用组件库默认/hover/pressed 描边高亮；校准页亮色配色/空格误触、入口卡图标色和宏页最小布局修复；宏页默认说明恢复，页面按钮禁用键盘焦点防空格误触；页面/子页/设备切换统一重置焦点；行程页移除无用的四层切换，固定普通层；所有可滚动区域统一 ScrollBar + StopAtBounds；改键页只滚动键值网格，操作区固定；宏步骤拖拽支持上下边缘自动滚动；灯效速度滑条改为五档吸附并显示百分比，亮度 >60% 时提示；高级键页显示当前绑定类型功能说明；性能页下拉等宽，重进页面重置滚动位置；页面切换加入淡入+上浮过渡；主页进配置加入快速淡入；切页动画覆盖整页；主页/配置之间整窗淡化，返回主页改为立即切换并渐显，配置内部页保留上滑；主页右下角增加设置入口与设置页；设置页使用标题栏首页退出，主题设置持久化；配色支持系统强调色和真实取色器；跟随系统时保留并禁用自定义色选择器；设置页样式和过渡与配置页统一；面包屑首页可返回，进入设置页改为无上浮淡入；面包屑右移 10px；进入设置统一从界面设置开始，换页/切子页重置焦点；配置页侧栏增加悬停高亮；导出配置时预填当前配置名称。
- git 仓库初始化与 .gitignore（archive/、backups/、captures/、__pycache__、*.bin、pre-cal-*.json、.cal-session.json、可选官方产品图等本地材料不入库）。
- 文档同步到 v1.81：README / PROJECT / AUDIT / ROADMAP / HANDOFF / REVIEW 的规模、页面清单与版本号统一。
- 6 项已验证缺陷修复：高级键切换按键表单残留、设备页误显示未识别提示、改键「恢复出厂」实为单键默认值、灯效/性能页重新读取未真正读设备、校准保存回读校验、配置页重复 toast。
- 清理设备历史孤儿高级键槽位（MT 0/1、TGL 0），定位为 v0.62 前 CLI 改键/重绑未释放旧槽位所致；清理后设备与 FULL-BACKUP6 完全一致。
- 高级键绑定事务化：bindMT / bindDKS / bindTGL / bindPair 失败自动回滚旧 keymap、旧槽位、旧 travel；回滚失败自动清理无引用孤儿槽位，失败提示附「已回滚／回滚失败」。
- 孤儿槽位检测与清理：n68.py `orphan_slots()` / `clean-orphans`（默认 dry-run，`--apply` 写 0 回读校验），backend `orphanReport()` / `cleanOrphanSlots()`（GUI 一键清理入口待做）。
- restore / applyPerf 忙碌遮罩连续 + 阶段文案（读取当前配置 / 保存快照 / 写入设备 / 等待重连 / 回读校验 / 回滚），阶段间泵事件保持动画、不引入线程。
- 数据安全：配置档 JSON 原子写、dump `schema=1`（旧备份兼容、未来 schema 拒绝）、后端 loguru 记录写失败/回滚/清理。
- 主题对比度：键盘图参数小字/悬停提示、行程图例、warning token、搭档键黄框按亮暗成对取色。
- 键盘测试页（P1-3）：独立全屏覆盖层，0xA0 实时热力图 + 实时统计（已按下键数/最大行程/最近按键），临时关背光、离开自动恢复，不写设备；主页左下角入口 + 面包屑/Esc 关闭 + 与设置层互斥；`--shots` 增加第 11 页 docs/ui-test.png。（v1.84 已重构为本地按键事件版，并移除 Esc Shortcut，改为面包屑/标题栏首页按钮关闭；v1.86 起入口移至主页右下角、设置齿轮左侧 12px，见下）
- 高级键页孤儿槽位检测/清理入口（P1-8 GUI）：检测到无 keymap 引用的 MT/TGL/DKS 槽位时显示 warning +「清理」按钮（确认后调 backend.cleanOrphanSlots()，无孤儿时隐藏）。
- v1.84 键盘测试页重构：放弃 0xA0 设备实时上报（卡顿、方向不合适），改为本地 Qt 按键事件捕获（无设备 I/O、不与键盘通信）；键帽按下缩小（scale 0.93）/松开回弹、三态（按下/已释放/未测试）、本地统计（当前/最大同时/累计/已测试 N/67/最近按键/APM/清空）；入口与页面位置不变；移除 Esc Shortcut（改为面包屑/标题栏首页按钮关闭，Esc 计入按键统计）。（v1.85 对布局/统计/文案再做细节调整；v1.86 起入口移至主页右下角齿轮左侧，见下）
- v1.85 键盘测试页细节调整：键盘图改为固定物理布局（backend.testLayout() 读 app/layout.json，@FN 显示「FN」，无设备也可用、可测键固定 67）；副标题改「按下键盘上的按键进行测试。」；「本地统计」改「统计」并删除说明段；移除右上角「返回首页」按钮；APM 窗口改 3 秒（次数×20，Timer 500ms，空闲 3 秒归 0）。
- v1.86 键盘测试页布局与入口细节：标题/副标题整体右移 14px；重进页面清空上次统计（复用 clearAll，隐藏只清按下防卡键，焦点变化不误清空）；主页入口从左下角移至右下角（设置齿轮左侧 12px、同一行，pill 样式不变）；黄色提示改三行（硬件处理/改键后可能无法捕获/需窗口在前台）。
- v1.87 修复数字键改键被写成字母：n68.py `resolve_key()` 改为 KC 名字优先（裸数字 0-9 正确解析为 KC_0..KC_9，原始键码用 0x 前缀）；新增 4 项回归测试。
- v1.88 改键「重置（无功能）」选项改名「写空键（无功能）」（短名写空键，token 仍 NONE、行为不变，写入 FF 00 00 空键；与「恢复默认键值」区分）。
- v1.89 灯效/宏页未保存保护：进入页面重置为设备当前状态（灯效 syncFromDev、宏 readMacros）；有未写入修改时离开/切子页/切宏槽位弹「配置未保存」对话框（留在此页/放弃并离开/保存并离开），记录原目标并在保存或放弃后跳转；保存成功才离开、失败留在本页。（v1.90 起宏页进入改为 readMacrosQuiet 静默读取，见下）
- v1.90 宏页进入静默重读：新增 backend.readMacrosQuiet()（不显示全屏遮罩、仍真实读取，失败处理不变），宏页进入改走静默读；显式「重新读取」仍用 readMacros() 保留加载提示；灯效页本来就无此问题，未保存保护行为不变。
- v1.91 统一弹窗设计：新增 LModal 通用外壳（继承 HusModal）并注册 qmldir；tone 图标（none/info/warning/danger）、副标题统一 description、按钮顺序 [取消][次操作][确认(主色)]、按钮 NoFocus；16 个 HusModal 全部迁移并按语义归类；输入型弹窗说明移入 description、body 只留控件。
- v1.92 弹窗先关闭再执行写入：LModal 新增 closeForWork()（无动画立即关闭），「保存并离开」及 10 个会触发设备写入的确认弹窗统一改为先关闭弹窗、再 Qt.callLater 执行写入/跳转，避免与全局忙碌遮罩重叠；AdvancedPage 冗余私有项删除。
- v1.93 忙碌遮罩覆盖标题栏：BusyOverlay 改为 Overlay 层 T.Popup（覆盖整个窗口含自绘标题栏 + 全屏 MouseArea），忙碌期间拦截标题栏/窗口按钮 QML 点击；Main 去掉 anchors.fill/z，行为/颜色/文案不变；已知原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口。
- v1.94 关于页开源许可声明窗口：版权卡改「项目许可证：Apache License 2.0」，新增「开源许可声明」LModal（info tone、940 宽、左侧 9 个第三方项目 + 右侧只读等宽全文、可滚动、单按钮关闭）；backend 新增只读 licenseCatalog()（无设备 IO）；新增 colorama/win32-setctime/Python 三份许可证文本并更新 THIRD_PARTY_NOTICES。
- v1.95 LGPL 动态链接合规标注：关于页新增 Qt/PySide6（LGPL-3.0 动态链接）醒目声明，许可窗口 Qt 条目增加「合规提示」块（版权/可替换库/LGPL+GPL 全文/源码链接），THIRD_PARTY_NOTICES §1 补充分发要点（携带许可证文件、onedir、in-app 声明、不得限制替换/反向调试），按 LGPLv3 §4 a/b/c/d1 对齐。
- v1.96 PySide6 三选一许可说明：核实 PySide6-Essentials/shiboken6 METADATA 为 LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only；关于页与许可窗口明确三选项及本项目选择（LGPL-3.0 动态链接），窗口依次附 LGPL/GPL-3.0/GPL-2.0 全文；新增 licenses/GPL-2.0.txt（licenses 共 9 份）；THIRD_PARTY_NOTICES §1 同步。
- v1.97 许可窗口版权措辞与右键菜单：版权措辞改为「版权归各自的著作权人所有，详见其源码文件头部声明」；许可列表 license 字段精简为三选项（选择说明只在正文合规块）；许可文本区新增 PyHuskarUI HusContextMenu 右键菜单（复制/全选，无选中复制置灰、已全选只显示复制）。
- v1.98 许可文本区选中文字与边框配色：亮色选中文字 #ffffff、暗色保持主题默认 #f3f3f3；边框始终为主题灰色 colorBorder（亮 #26000000 / 暗 #26f3f3f3），hover/focus/选中不再变主色；选区底色/右键菜单/框选/滚动/Esc 不变。
- v1.99 修复许可文本滚动后切换条目显示不全/空白：showEntry 先复位旧滚动再换文本、resetTextScroll 沿 parent 链复位内部 ScrollView 的 contentY、布局后再兜底复位；同文本不同条目也复位，同一条目重复点击保持用户滚动；重开窗口首项从顶部展示（真实窗口仍复现，v1.100 彻底修复）。
- v1.100 彻底修复许可文本切换白屏：真实窗口诊断确认真实 Flickable 不在 parent 链（v1.99 复位为空操作）且滚动态换 text 渲染不可靠；改为每次切换条目 Loader 销毁重建 HusTextArea（新实例 contentY=0、无滚动/渲染残留），同条目跳过、不同条目即使文本相同也重建；真实窗口两个复现场景 PASS，右键菜单/复制/全选/主题颜色回归 PASS。
- v1.101 许可查看器加载占位与淡入：重建期间显示无边框/无背景「加载中…」占位（18px 主色旋转图标 + 12px 三级文字，至少 80ms）；新查看器 opacity 0→1 160ms OutCubic 淡入（关闭动画直接显示）；loading/viewerOpacity/fadeIn/loadGeneration 状态机，快速连续切换用代次校验丢弃旧 Timer；真实窗口时序验证 PASS，总过渡约 0.24–0.34s。
- v1.102 下拉框清除审计与设置分段选择器：16 个 HusSelect 按空状态是否合法分为 8 个保留 × / 8 个 clearEnabled:false；修复 AdvancedPage 下拉绑定断开（syncFormSelects 命令式回写）；设置页 5 个按钮改为两个 HusSegmented（主题 3 段宽 330、配色 2 段宽 240，block 等宽铺满，双向同步且仅用户点击保存一次），LColorPicker 保留、语言下拉不可清除。
- v1.103 清除命中区与 4 项 UI 细化：新增 LSelect（右侧透明清除命中层，整行高、约 30px/自适应，仅悬停有值生效）替换 8 个可清除下拉；DKS 区间 1-4 格去掉常驻外框（未选中透明、选中/拖选主色块+白字）；宏页每次进入先重置 M1 再静默重读；新增 LSegmented（灰色轨道 + colorPrimary 选中胶囊/白字）替换设置页两个分段选择器。
- v1.104 配色默认紫/取色器延迟提交/主题应用中遮罩/DKS 浅灰底：DKS 区间恢复 colorFillQuaternary 浅灰底、仅去掉边框；配色分段改 3 段（默认紫/跟随系统/自定义），ThemeBridge 新增 default 模式 #722ED1 并持久化 accentMode=default；LColorPicker 新增 committed 信号，关闭取色器才提交；Main 新增 applyAppearance（BusyOverlay 无转圈「应用中…」，30ms 后执行主题重算、40ms 后关闭），SettingsPage 与标题栏主题按钮统一走该路径。
- v1.105 修正 BusyOverlay 转圈范围：v1.104 的 showSpinner 绑定为 initialLoading 导致常规忙碌遮罩丢转圈；改为 `!applyingAppearance || initialLoading`，仅主题/配色「应用中…」无转圈，设备读写等常规忙碌与初始加载保留转圈；其余遮罩样式/文案/覆盖/拦截不变。
- v1.106 宏页拖拽稳定性/插入定位/清空列表：拖拽命中层固定在列表视口左侧（不随 delegate 回收，修复最小窗口向下拖拽消失）；finishStepDrag 记录插入下标并用 positionViewAtIndex(..., Center) 定位；「清空列表」只清当前编辑列表并 refreshDirty、不写设备（toast 提示，保存宏时才写）。
- v1.107 清空列表 toast 文案优化：旧「列表已清空，要保存再点一下」改为「已清空编辑列表（未写入设备），点「保存宏」后生效」；语义不变（仍只清本地编辑列表，保存宏才写设备）。
- v1.108 恢复出厂设置功能与真机验证：协议 0xEE（空 payload，官方 bundle FactoryDataReset）；CLI factory-reset 默认 dry-run、--apply 先完整备份再发送；backend factoryReset（备份→发送→等待恢复→刷新，返回 saved）；GUI 配置页「危险操作」卡片 + danger LModal 二次确认（v1.108.1 起改为普通卡片+固定红+两步确认）；授权真机验证确认配置重置；校准状态未验证（0xAA 不可读，cal status 需按键采样），校准不可备份。
- v1.108.1 恢复出厂 UI 调整：卡片改普通卡片底色/正常标题「恢复出厂」；按钮与弹窗强调色固定 #E5484D（hover #F06A6A/active #C93C42，白字，不跟随主题）；两步确认（「恢复出厂设置」→「二次确认」明确校准不可从备份应用），仅第二步调用 backend.factoryReset。（v1.108.2 起卡片改透明背景、按钮改小号全称「恢复出厂设置」，见下）
- v1.108.2 恢复出厂卡片背景/按钮微调：卡片背景改 transparent（保留 colorBorder 细边框）；按钮 sizeHint small、文案改全称「恢复出厂设置」；红色固定强调与两步确认不变。
- v1.109.0 P1 工程化：HID 长操作后台线程化（单 QThread + _HidOpWorker；applyPerfAsync/factoryResetAsync 立即返回 pending，operationStarted/Finished 信号，ioActivityChanged 队列信号；同步接口保留；backup/restore 仍同步）；跨进程设备锁（Windows 命名 mutex，默认 4s 超时 DeviceBusyError，崩溃自动释放，同线程可重入；原 P2 提前做；GUI 进程设 1.0s 锁超时）；tests/run_tests.py 新增 40 项 fuzz + 3 项设备锁回归 → 59→102 项 PASS；新增 --shots-dark 与 visual_check.py（37 图/14 组亮暗对 PASS）；docs/ui-*.png 更新为 37 张。
- v1.109.1 键盘底部无空位与空状态提示上移：layout.json 底行 SPACE 7u、RAlt/@FN/RCtrl x10/11/12、方向键 x13/14/15，16 列无空洞（所有键盘形象统一由 layout 驱动）；DeviceLanding 空状态内容 verticalCenterOffset -24（连接提示视觉居中）；--shots/--shots-dark 与 ui-main 重新生成，visual_check 37 图/14 对 PASS。
- v1.110.0 English i18n：设置页语言下拉（简体中文默认 / English）由 i18n 桥驱动，保存 uiLanguage 到 ui-settings.json 并需重启生效；Qt qsTr/QTranslator/lupdate/lrelease（QML 493 处 qsTr、backend 426 处 T()、23 个 n68 动态标签 seed）；app/translations/librelions_en_US.ts 762 条 0 unfinished + .qm 91.6 KB；tools/build_i18n.py 提取/编译；新增 tests/i18n_check.py 15 项全 PASS（102 项主测试不变）。
- v1.110.1 英文布局修复 + 语言切换自动重启：英文 Travel/KeysPage 轴体行/批量按钮改为多行/Flow 自适应（右栏 380 无溢出）；改键页 Remap 分类消失改由语言切换后自动重启解决（新进程语言一致，System 25 项）；设置页语言切换立即自动重启（释放单实例锁 + QProcess.startDetached → 新进程到主页；失败 toast 手动重启）；TS 762 条 0 unfinished（qm 91618 字节）。
- v1.110.2 退出日志清理：修复退出/重启时 QML context 先于引擎销毁导致的成批 `Cannot read property ... of null` 警告；aboutToQuit 先 teardown_qml（关根窗口 + 销毁引擎）再 backend.shutdown，关闭期 QML 警告降 DEBUG；--selftest/--shots 的 QML WARNING 数为 0（修复前 12 条），无 UI 变化。
- v1.110.3 同语言忽略与切换语言保留配色：选择当前语言直接 no-op（不保存/不重启）；切换语言只保存 uiLanguage 并自动重启，不再现场 retranslate（避免 LSegmented 回调误存 accentMode）；i18n_check 增加 2 项回归（同语言文件字节不变、切换保留 accentMode）→ 15→17 全 PASS；QML 9950（SettingsPage 836）、i18n.py 400、i18n_check 157/17。
- v1.110.4 灯效页重进滚回顶部：窗口最小、内容可滚动时重新进入灯效页自动回到顶部（LightingPage.onVisibleChanged 在 syncFromDev/清 dirty 后置 pageFlick.contentY=0）；无 UI/截图变化，102 + 17 检查全 PASS。
- v1.111.0 实验性多设备与 HAL：多设备首页（devices/activeDeviceId/selectDevice，DeviceCard/响应式 Flow，0/1/多台）；每设备独立 profile（按 uid）；新增 app/devices/ HAL（KeyboardAdapter discovery/identity/session + Nano68Adapter + FakeAdapter + registry）；selectDevice 失败回滚、active 拔出 failover、path 重枚举、同路径换机重 probe、断连卡 TTL；tests 102→168（66 项多设备/HAL fake 测试）、i18n 17、visual 39 图/14 对、单真机 selftest 通过。实验性：无第二把真机，feature 层仍 NANO68-specific，capabilities 未驱动 UI。
- v1.111.1 按设备 per-device 锁：n68.py 用 serial（无 serial 用 path hash）生成 per-device named mutex（Global\LibreLions-NANO68-DeviceLock-v2-<hash>，原 path/serial 不进内核名）；多 named mutex 账本，不同 key 可并行、同 key 串行；Hid 先开 handle/HidD 读 serial 再取锁，Nano68 重入同一把；N68_DEVICE_LOCK_NAME 可强制单锁，device_lock() 默认产品锁仅 legacy/test helper；新增 18 项锁测试 → 186 PASS；不同键盘可并行、同键盘串行（GUI 仍单 active）。
- v1.111.2 稳定 serial 身份 + 旧数据迁移：n68 UID serial 非空用 serial:<serial>（换口/重枚举稳定），无 serial 用 no-serial:<path hash>，legacy_device_uid 仅供迁移；backend 首次识别 active 时自动迁移旧 profile 目录（os.replace）与 devices.json 名称（冲突保留新、旧不删、失败不阻塞、每进程一次/重启 no-op）；新增 21 项 UID/迁移测试 → 207 PASS；真机单设备用临时 LOCALAPPDATA 副本验证迁移（旧 uid→serial，profile 目录迁移，二次启动不重复）。
- v1.111.3 移除自动选择/自动 failover + 重复 serial 身份：active 拔出（2 次 poll，同 serial rebind 除外）只清空并回首页，不自动选；refresh/home 无 active 不自动选不读键盘；selectDevice 失败 previous 在则恢复、不在则清空（不切别的）；删除 auto-select/failover 代码；重复 serial 用路径限定 effective uid serial:<serial>#p:<path hash> 隔离 profile/名称并带 identityWarning（每 serial warning 一次），冲突出现/消失往返迁移、历史共用目录无法拆分保留；新增 30 项测试 → 237 PASS；截图按新行为重新生成。
- v1.112.0 功能抽象 Phase 0：新增 features 契约骨架（api.py 581+init 53；FeatureProvider/9 领域 ABC 全 NotImplemented/DeviceFeatures/CanonicalState 骨架/KeyboardSession）；DeviceCapabilities detail/点号 supports/to_qml_dict（to_dict 仍 8 粗键）；backend capabilities Property + dev.capabilities/limits/schema/identity + 47 槽 _feature_guard；QML Main/Lighting/Keys/Config 按 caps 显隐（旧后端全显示）；tests 237→283（+46 契约/门控，含 QML harness）。明确未完成：真实功能仍 backend 直连 n68、Nano68Adapter.features 返回 None、CanonicalState 仅骨架、第二型号未全功能；Phase 1+ 迁移 45 槽/2400 行。
- v1.113.0 Phase 1：NANO68 9 域 provider 迁入 app/devices/features/nano68/（约 2476 行：Nano68Features + state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory；catalogs 467 迁出；adapter.features 返回真实 facade，fake 支持 features/raw_hid）；backend 4837→4270（协议实现迁走，保留 busy/异步/path 重绑/回读/回滚/profile/消息编排与 legacy shim）；QML identityWarning、守卫消息 T()+英文翻译（TS 4311/770）；tests 283→384（+101 provider/路由/golden）。
- v1.114.0 NANO68 家族实验性支持：官方 bundle 确认 Pro/Plus 共用 Fire controller，只白名单 base 0x1064 + Pro 7 PID + Plus 0x1101（Ultra/LL 排除）；n68 NANO68_FAMILY/family_info/product_id_for_path，device_paths/dump/restore 接受 family PID，adapter 按 PID 返回型号；DeviceCard 左上「实验性」角标 + 进入配置前 LModal 警告（「不再提示」按 model 持久化到 ui-settings）；新增 7 条翻译；tests 384→400（16 项 family/ack/card/dump）。**实验性：无 Pro/Plus 真机验证，写入前备份。**
- v1.115.0 架构补全与收尾：CanonicalState 完整投影（api 708 行；to_qml 旧扁平键集/值/顺序等价，nested 视图已迁移 10 页（Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config；SettingsPage 等（DeviceLanding/Main shell 已迁移）待迁移））+ QML limits 去硬编码（Remap/Advanced/Lighting/Keys/PerKey/Calibration/Test/Macro；MacroPage/CalibrationPage/LightingPage 分别取 dev.limits.macroSlots/matrixKeys/lighting 语义数组 mainForcedFullColor 等；像素回归 14 页最大差异 0.036%）；backend 标签清理（n68.RATE_NAMES/decode_action 迁 catalogs.rate_name/decode_action，直接 n68 引用 34→31）；**nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）**（backend canonicalState Property；Main 给 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config 传 canonical，LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除；MacroPage/ConfigPage 本轮接入（范围有限）：Macro 取 canonical.status.ok/limits.macroSlots（dev 回退）、宏数据仍独立走 backend.readMacros（canonical 无 macros 段）；Config 取 canonical.status.ok/capabilities（dev 回退）、profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；SettingsPage 等（DeviceLanding/Main shell 已迁移）仍扁平）；固件提示参数化、关于页清空本地数据/提交哈希、首次启动默认值、设置页输入 blocker、Pro/Plus 默认名 model-aware、Pro/Plus 保持可写；tests 400→434（含 QML 发布收尾自检）；visual 44 图/14 对。
- 434 项离线测试全通过。

## P1：下一步优先做

| 优先级 | 任务 | 验收标准 | 规模 |
|---|---|---|---|
| P1-1 | restore 自动回滚 | 已实现：失败自动写回 pre-restore 快照并再次校验 | 已完成 |
| P1-2 | 配置档管理 | 已完成初版：命名保存/应用/重命名/删除/导入导出；应用前确认 | 已完成 |
| P1-3 | 全键盘测试页 | 已完成（v1.83 实现、v1.84 重构、v1.85 细节调整、v1.86 入口/提示调整）：TestPage 独立全屏覆盖层，本地 Qt 按键事件（无设备 I/O、不与键盘通信）；固定物理布局（backend.testLayout()，无设备也可用、可测键 67、@FN 显示 FN）；键帽缩小/回弹、三态、「统计」（APM 3 秒/清空）；v1.86 入口移至主页右下角齿轮左侧 12px、重进清空统计、三行提示文案、标题右移 14px；面包屑/标题栏首页按钮关闭（Esc 计入按键统计）；v1.109 起 --shots 浅 14 页 / --shots-dark 暗 14 页，均含键盘测试页 | 已完成 |
| P1-3b | 加载遮罩/批量确认 | 已实现：忙碌遮罩、多键/全部写入确认 | 已完成 |
| P1-4 | HID I/O 移后台线程 | 已完成（v1.109.0）：单 QThread + _HidOpWorker 承载 applyPerf/factoryReset 长操作；applyPerfAsync/factoryResetAsync 立即返回 pending；operationStarted/Finished 回主线程收尾；fake 慢操作期间主线程心跳 40/57 次、最大间隔 <60ms，无跨线程警告；普通短读写仍在主线程 | 已完成 |
| P1-5 | 打包与 CI | 暂缓：用户明确暂不考虑发布打包；将来发布再评估 PyInstaller onedir + CI | 暂缓 |
| P1-6 | 亮色模式逐页回归 | 已完成（v1.109.0）：--shots 浅色 14 页 + --shots-dark 暗色 14 页（设备选择 + 9 配置页 + 设置/关于/许可 + 键盘测试），visual_check.py 检查 39 图/14 组亮暗对（尺寸/非空白/亮暗差异）PASS | 已完成 |
| P1-7 | 文档同步 | 已完成（v1.81，v1.82/v1.83/v1.84/v1.85/v1.86/v1.87/v1.88/v1.89/v1.90/v1.91/v1.92/v1.93/v1.94/v1.95/v1.96/v1.97/v1.98/v1.99/v1.100/v1.101/v1.102/v1.103/v1.104/v1.105/v1.106/v1.107/v1.108/v1.108.1/v1.108.2/v1.109.0/v1.109.1/v1.110.0/v1.110.1/v1.110.2/v1.110.3/v1.110.4/v1.111.0/v1.111.1/v1.111.2/v1.111.3/v1.112.0/v1.113.0/v1.114.0/v1.115.0 再次同步）：PROJECT/REVIEW/AUDIT/README/HANDOFF/ROADMAP 的页数、行数、版本一致 | 已完成 |
| P1-8 | 高级键写入事务化 + 孤儿槽位清理 | 已完成（v1.82 后端 + v1.83 GUI）：失败自动回滚、孤儿槽位检测/清理、高级键页检测 warning +「清理」按钮；离线测试覆盖 | 已完成 |
| P1-9 | 多设备/HAL 后续 | 实验版已完成（v1.111.0：多设备首页/独立 profile/HAL discovery-identity-session/failover/回滚/fake 测试；v1.111.1：按设备 serial/path 的 per-device 锁）。Phase 0/1 已完成（v1.112/113），Phase 2 canonical/QML limits 已完成（v1.115：CanonicalState 完整投影、QML limits 去硬编码），实验性家族白名单已完成（v1.114：Pro/Plus，无真机验证）。下一步：真机验证（Pro/Plus/双设备，写入前备份）、SettingsPage 等（DeviceLanding/Main shell 已迁移）剩余 nested canonical 迁移（10 页已迁移）、清理 backend 残余 n68 接触点与旧 shim/路径回滚编排、QML 灯效语义数组/校准矩阵/宏槽数已数据驱动，剩余 backend legacy/identity 收尾、第二型号全功能；打包/CI/签名/自动更新按用户要求暂缓（通知后再做，日志不上传）。重复 serial 已由 v1.111.3 用路径限定身份隔离（冲突身份会随出现/消失变化、历史共用数据无法拆分）。 | 部分完成 |

## P2：之后考虑

- 已完成（v1.109.0）：CLI 与 GUI 的跨进程设备级互斥——n68.py Windows 命名 mutex（默认 4s 超时 DeviceBusyError、崩溃自动释放、同线程可重入）；官方网页驱动不参与该锁。
- 热插拔自动重连/设备断开可恢复提示：v1.111.3 起 active 拔出只清空并回首页（不自动 failover/自动选），同 serial 重枚举可 rebind，断连卡按 TTL 清理；仍待真实双设备时序验证与「设备恢复」提示打磨。
- 组合键改键、按键搜索、层复制/清空。
- 配置档按进程/应用自动切换（先确认固件无此能力时只做本地软件侧）。
- QML 组件抽取（共享键盘选择逻辑）、i18n、跨平台 HID 后端。
- 固件升级：放到最后；需要型号识别、bootloader 协议、校验、失败回滚、断电保护。

## 不建议现在做

- 继续添加大量灯效/宏细节，而数据安全与回归测试仍不完整。
- 长期并发写入：v1.109.0 已加跨进程命名互斥锁，但仍不建议多进程长期并发（官方网页驱动不参与锁）。
- 把未确认的全局 RT/竞技模式写入 app 块。

## 建议的下一轮审计

1. 用故障注入验证 restore 回滚和断开重连。
2. 逐页亮色/暗色截图，检查最小窗口和空设备状态。
3. 给 parser 加随机帧 fuzz 测试。
4. 在干净 Windows 环境按 README 从零安装、运行（打包暂缓，用户暂不考虑发布）。
