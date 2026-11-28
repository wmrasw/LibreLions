> **历史文档（v0.38，2026-11-24）**：保留用于追溯当时的审计发现；截至 v1.115.0 的修复状态见文末 §13。

# LibreLions 项目回顾与差距分析

- 版本基线：v0.38（2026-11-24）
- 范围：协议实现、驱动/CLI、GUI、测试、文档、工程化与发布准备
- 方法：本地代码与文档审计 + 官方 WebHID bundle 字符串/逆向记录比对 + 公开资料调研（子代理并行审计与调研）；所有行号基于当前工作区
- 说明：官方 bundle 是多产品共用包，固件升级/恢复出厂等字符串不一定只属于 NANO68

## 0. 一句话结论

核心逆向和日常配置已经可用，协议覆盖超过官方 UI 所需的主要部分；但工程化、发布安全性和文档一致性还达不到可发布标准，且发现一个 GUI 校准恢复的 P0 回归。

## 1. 规模与结构

| 项目 | 数字 |
|---|---|
| 驱动核心 n68.py | 2185 行，仅标准库（ctypes Win32 HID） |
| GUI 后端 app/backend.py | 1141 行，33 个 Qt Slot |
| GUI 入口 app/main.py | 130 行 |
| QML | 9 个旧版页面 + Main + 2 个组件，约 2.9k 行（v0.38 时点） |
| CLI | 25 个子命令（info/dump/keys/set/remap/bind-*/macro/cal/restore 等） |
| 协议命令 | CMD 表 27 项，实际使用 25 项 |
| 离线测试 | tests/run_tests.py 165 行，28 个断言 |
| 文档 | README 约 49KB / REPORT 约 34KB / PROJECT 约 6.6KB |

## 2. 已实现功能

| 类别 | 实现内容 | 状态 |
|---|---|---|
| 设备信息 | 版本/固件构建串、VID:PID、当前层、槽位占用、连接状态 | 已实现，真机验证 |
| 灯效 | 主灯 0-22 共 23 种模式 + 255 熄灭；亮度、速度、全彩、颜色、箱灯 5 种模式 | 已实现，写入回读校验 |
| 逐键 RGB | 384 字节块（128 键），键盘图涂色、取色器、全部填充/关闭、切换自定义模式；仅自定义模式生效 | 已实现，真机验证 |
| 改键 | 68 键键盘图、4 层切换、130+ 选项（字母/数字/功能键/修饰键/媒体/鼠标/FN/清空）、恢复出厂 | 已实现，写入回读校验 |
| 每键行程 | 触发点/按下 RT/抬起 RT/死区，按 8 字节/键编辑 | 已实现，CLI/GUI 均有 |
| 高级键 | MT、DKS、TGL、RS、OKS、SOCD（4 模式）、宏绑定；三类各 32 槽；槽位占用显示、解除时释放 | 已实现，真机验证 |
| DKS 编辑 | 4 个深度点、1-4 个动作、4 个区间拖选、掩码非标位保留、空掩码拦截 | 已实现，真机验证 |
| 宏 | M1-M10 步骤编辑（按下/抬起、按键、延迟），增删/排序/保存/清空，回读校验 | 已实现，真机验证 |
| 校准 | 开始/结束校准、二次确认、快照恢复设计、CLI cal status | 部分可用；GUI 结束有 P0 回归（见 7.1） |
| 备份还原 | 全块 dump/restore、逐块回读、restore 前自动 pre-restore 快照 | 已实现，真机验证 |
| 性能 | 轮询率 8K/4K/2K/1K、防抖 Low/Mid/High，USB 重枚举自动重连 | 已实现，1K/High 实测 |
| CLI | 25 个子命令，默认 dry-run，写入后打印回读结果 | 已实现 |
| GUI | 设备/灯效/键灯/按键/性能/高级键/宏/校准/备份 9 页 | 已实现 |
| 文档 | README 使用+协议、REPORT 逆向记录、PROJECT 架构、截图、许可证文本 | 有，但存在漂移 |

## 3. 协议覆盖

| 命令 | 用途 | 状态 |
|---|---|---|
| 0x01 / 0x02 | 高速通信开始/结束 | 已用 |
| 0x03 / 0x04 | 设备信息 / 配置档信息 | 已用；GetBase 对本机型返回空，无设备侧多档 |
| 0x05 / 0x06 | 全局 func 块 | 已用；func[4] tick、func[11]/[13] 含义仍未明 |
| 0x07 / 0x08 / 0x09 | 默认键位 / 当前键位读写 | 已用；默认键位只读，用于布局身份映射 |
| 0x0A / 0x0B | 逐键 RGB | 已用 |
| 0x0C / 0x0D | 宏区 | 已用；宏块 0x400 |
| 0xA0 / 0xA1 | 行程/RT/死区 | 已用 |
| 0xA2 / 0xA3 | DKS | 已用；10 位掩码全部可写 |
| 0xA4 / 0xA5 | MT | 已用 |
| 0xA6 / 0xA7 | TGL | 已用 |
| 0xA8 / 0xA9 | 校准开始/结束 | 已用；0xA9 应答含义仍不完全确定 |
| 0xAA | GetCalibration | 固件未实现（返回 unknown），无法读校准数据 |
| 0xEE | 恢复出厂 | 协议已知，本驱动不调用（安全考虑） |
| 0xF1 / 0xF2 | AppDefine 块 | 仅整块 dump/restore，未解析字段 |
| bootloader PID 0x202B | 固件刷写 | 未实现、未尝试 |

## 4. 与官方 Web 驱动对比

| 能力 | 官方 Web 驱动 | 本项目 |
|---|---|---|
| 平台 | Chrome/Edge WebHID；官方支持 Windows/Mac | Windows 原生 Python GUI |
| 设备/灯效/改键/性能 | 有 | 有（改键含键盘图与 4 层） |
| 高级键 | MT/DKS/TGL/RS/OKS/SOCD | 有，且 DKS 支持自定义区间拖选、部分动作、非标掩码保留 |
| 宏 | 有 | 有 M1-M10 步骤编辑 |
| 校准 | 有引导流程 | 开始/结束 + 二次确认；数据不可读；GUI 结束有 P0 回归 |
| 逐键 RGB | 有 | 有（仅自定义灯效模式生效） |
| 配置档 | 网页端本地保存多份配置 | 硬件无设备侧多档；用整机备份文件模拟，无 GUI 档位管理 |
| 固件升级 | 官方 bundle 含“固件升级”入口 | 不提供（bootloader 未研究，风险高） |
| 恢复出厂 | 官方含入口 | 不调用 0xEE；仅提供单键恢复出厂 |
| 额外 | 浏览器免安装、官方多语言 | CLI、离线测试、全量备份还原、协议文档、DKS 掩码编辑 |
| 授权 | 闭源 | Apache-2.0 + CC BY 4.0 |

结论：日常可配置能力已接近官方；差距集中在固件升级、恢复出厂、Mac 支持和配置档管理；本项目在可脚本化、备份、文档与高级键可玩性上更强。

## 5. 与其他键盘配置项目对比

| 项目 | 类型/许可 | 改键/多层 | 宏 | 灯效/逐键 | 磁轴特性 | 校准 | 配置档 | 固件升级 | 跨平台 |
|---|---|---|---|---|---|---|---|---|---|
| VIA / Vial | QMK Web/桌面，GPL | 有/有 | 有 | 有/有 | 无（依赖 QMK 固件） | 无 | 部分 | 无 | 有 |
| QMK / ZMK | 开源固件，GPL/MIT | 有/有 | 有 | 有/有 | 社区库/分支，主线弱 | 无 | 无 | 有 | 固件 |
| Wootility | Wooting 官方，闭源 | 有/有 | 部分 | 有/有 | 逐键 0.1-4mm、RT、Tachyon | 有 | 有 | 有 | Win/Mac/Linux |
| SignalRGB | 灯效软件，闭源 | 部分 | 有 | 强/强 | 无 | 无 | 有 | 无 | Windows/Linux beta |
| Keychron Launcher | 官方 WebHID，闭源 | 有/有 | 有 | 有/有 | HE Mode | 部分 | 部分 | 有 | Chromium |
| MCHOSE / MonsGeek | 国产 HE 官方，闭源 | 有/有 | 有 | 有/有 | 有 | 有 | 有 | 有 | Windows 为主 |
| libhmk/ReConf | 开源 HE 工具，GPL | 有/有 | 有 | 无 RGB | 有（DKS/DFU） | 有 | 部分 | 有 | Chromium/固件 |
| LibreLions | 本项目，Apache-2.0 | 有/有 | 有 | 有/有 | MT/DKS/TGL/RS/OKS/SOCD | 部分 | 备份文件 | 无 | Windows |

本项目定位：NANO68 专用、完全离线、开源可审计；优势是 CLI + 离线测试 + 全量备份 + 协议文档 + DKS 可定制；短板是不通用、无固件升级/配置档管理、Windows only、工程化不足。

## 6. 工程质量与测试

- 驱动核心为单文件 2.1k 行，职责多（协议/CLI/校验/备份），可维护性一般。
- backend.py 存在 4 组重复方法定义（见 7.1），是回归来源。
- 写操作普遍有回读校验；CLI 默认 dry-run；restore 有 pre-restore 快照与逐块校验，这是明显优点。
- I/O 全部在主线程同步执行；每次写后 _read_state 全量读取约 100 帧，界面会冻结 0.3-2s。
- 测试 28 个断言，覆盖帧/校验和/动作/travel/DKS 深度/宏 roundtrip/校准会话/部分 backend 解码辅助；无 HID mock、无 CLI 测试、无 QML 测试；无 PySide6 时 backend 辅助测试直接 SKIP。
- 无 pyproject/CI/严格类型检查/lint；无 PyInstaller spec 或打包产物。
- app/main.py 的 applicationVersion 为 0.1.0，与文档 v0.38 脱节。
- app/qml/components/qmldir 声明 13 个类型，实际只有 KeyboardView/LColorPicker 存在，其余 11 个是 archive 里的旧组件。
- 文档总体很有价值（协议、逆向过程、安全约定），但存在多处过期/矛盾陈述（见 7.3）。
- 许可证：代码 Apache-2.0，文档 CC BY 4.0，第三方 NOTICE 与 LGPL 文本齐全；但项目目录内 archive 含官方 WebHID bundle（约 11MB），backups 4MB、captures 644KB，无 git 仓库却保留 .gitignore。

## 7. 主要问题与风险

### 7.1 P0（会影响实际使用或安全）

1. GUI 校准结束没有按快照恢复，且文档与测试误以为已修复。
   - backend.py 中 calFinish 定义了两次：第一处约 L998 是“按 pre-cal 快照恢复 + 回读校验”的正确实现；第二处约 L1123 是旧的“硬编码亮度 60 + 清 debugMode”实现。
   - Python 类体后定义覆盖前定义，实际生效的是 L1123，第一处成为死代码；_cal_restore_target 只被死代码和测试引用。
   - 结果：GUI 校准结束后可能把用户原亮度覆盖成 60，快照恢复设计没有生效；而 README v0.25 已宣称修复。
2. backend.py 四个方法重复定义：backup、restore、calStart、calFinish 各 2 份（共 38 个方法）；后一份生效，前一份成死代码，属于明确回归来源，应删除旧份并加测试锁死。
3. GUI 可以选到 FN“长按恢复出厂”（0x08）并直接写入。
   - CLI 对 0x08 有明确拦截（n68.py 附近 L1153：dangerous，需 --force）。
   - GUI 的 _key_options 直接包含 FN_FUNCS 全部项，setKey 无二次确认/无 --force，存在误绑后长按恢复出厂的风险。

### 7.2 P1（可靠性/工程化）

4. CLI 重绑高级键不释放旧槽位：_release_advanced 只在 cmd_adv、cmd_unbind 中调用；bind-mt/bind-tgl/bind-dks/bind-fn/bind-media/bind-macro 直接写新条目，旧 DKS/MT/TGL 槽位与交叉状态可能残留（GUI 后端有释放逻辑）。
5. GUI 主线程同步 I/O + 写后全量刷新，长操作期间界面无响应；没有 worker 线程/进度/取消。
6. 无单实例锁；GUI、CLI、官方网页驱动可能同时操作 HID；也没有固件版本/机型校验后再写入。
7. 写入非原子：部分块写失败后没有自动回滚；restore-all 失败时也没有自动恢复原状态（只有 pre-restore 文件）。
8. dump 无 schema/版本字段；load_dump 只校验块尺寸；restore-all 读回 0x400 宏区，短宏块 dump 存在校验不一致风险（需实测确认）。
9. 校准生命周期不完整：GUI 没有 cal status/中止；重复点“开始”会用当前（已关背光/调试态）func 覆盖 pre-cal 快照；中途崩溃/拔线可能停留在校准模式；0xA9 应答语义仍不完全确定。

### 7.3 P2（功能/文档/发布）

10. 功能缺口：组合键改键、按键搜索、层复制/清空、宏录制、逐键 RGB 预设/效果预览、校准状态/中止、固件升级、恢复出厂、配置档管理、热插拔自动恢复提示、多语言/无障碍。
11. 文档/UI 漂移：
    - README 前文仍写“不提供校准（0xA8/0xA9）”，与后文和 GUI 矛盾；
    - README 写“GUI 还原不会自动生成 pre-restore 备份”，实际 backend restore 会生成；
    - README v0.25 宣称 GUI 校准按快照恢复，实际被重复定义覆盖；
    - REPORT 仍写“高级键、宏当前为说明页”（已过时）；
    - LightingPage 仍显示“逐键 RGB 编辑与灯效预览将在下一阶段加入”；
    - PROJECT 状态与 README 版本记录存在时间差。
12. 发布/知识产权卫生：archive 含官方 bundle、backups/captures 实体在交付目录；THIRD_PARTY_NOTICES 的表述需要与实际分发内容核对；无 git 历史/无 tag/无 CI。
13. 测试与质量：无 HID mock、无 GUI/CLI 自动化；无 lint/类型检查；无覆盖率；无打包验证。
14. 平台/生态：仅 Windows；无 Mac/Linux 计划；无设备定义体系（只支持 373B:1064 / NANO68）。

## 8. 建议路线图

### 阶段 0：修复回归与发布卫生（优先）
- 删除 backend.py 重复方法，只保留带快照恢复的 calFinish；补一个“调用哪个实现”的回归测试/断言。
- GUI 对 FN 0x08“长按恢复出厂”加确认或直接隐藏；保持与 CLI 的 --force 一致的防护。
- CLI 的 bind-* 统一先 _release_advanced，再写新条目；补离线/真机回归测试。
- 同步 README/REPORT/PROJECT/LightingPage 的过期描述；统一版本号（app 版本与文档一致）。
- 清理 qmldir 幽灵类型；移除或隔离 archive/backups/captures；补 dump schema 版本字段；加单实例锁。

### 阶段 1：健壮性与可发布
- I/O 迁移到 QThread/worker，加忙碌状态与取消；写操作失败回滚/恢复。
- PyInstaller onedir 打包（LGPL 动态 Qt 合规）+ 版本信息 + 首次运行检查。
- GitHub CI：离线测试 + lint + QML 语法检查；补 HID mock 测试；加 LICENSE/NOTICE 检查。
- 热插拔检测、掉线提示、自动重连；校准状态/中止流程。

### 阶段 2：功能对齐与扩展
- 改键增强：组合键、搜索、层复制/清空；宏录制与更完整编辑。
- 灯效预览、逐键 RGB 预设、配置档文件管理 UI；校准数据可视化的可行性再评估。
- 固件升级调研（0xEE / bootloader PID 0x202B）：仅在明确风险与用户确认下推进。
- 跨平台 HID 后端（hidapi/libusb）与 macOS/Linux 验证；多语言；设备定义扩展。

## 9. 结论

| 维度 | 评价 |
|---|---|
| 逆向与协议文档 | A-：覆盖完整、有实测记录、命令表清晰 |
| 日常配置功能 | B+：核心功能接近官方，高级键/备份是亮点 |
| 校准/固件/配置档 | C：校准有回归与生命周期缺口，无固件升级，无设备侧配置档 |
| 工程质量 | C+：写后回读与安全约定好，但重复定义、主线程 I/O、无 CI/打包 |
| 文档一致性 | C：内容多但过期陈述会误导用户 |
| 发布就绪度 | D：打包、版本、仓库卫生、P0 修复都未完成 |

总体判断：这是一个“已经能日常用、协议价值很高”的项目，但目前更像可信的内部工具，而不是可直接发布的开源产品。先修 P0 与文档漂移，再做打包/线程化，最后谈功能对齐，性价比最高。

## 10. 证据索引（关键行号）

- backend.py:923 / 1048 backup 重复；940 / 1065 restore 重复；969 / 1094 calStart 重复；998 / 1123 calFinish 重复（后者生效，硬编码亮度 60）
- backend.py:185 _cal_restore_target（仅死代码/测试使用）
- n68.py:1153 CLI 对 0x08 恢复出厂的 --force 拦截
- app/backend.py:53 _key_options：包含全部 FN_FUNCS（含 0x08）
- backend.py:506 附近 setKey 无 FN 0x08 防护
- n68.py:1407 _release_advanced 定义；1467 仅 cmd_adv 使用；命令 bind-mt/tgl/dks/等未释放
- app/main.py:38 applicationVersion 0.1.0
- app/qml/components/qmldir：13 条声明，实际 2 个文件
- app/qml/pages/LightingPage.qml:254 过期文案
- README.md:44 “不提供校准”；README.md:45 “GUI 还原不会自动 pre-restore”；REPORT.md:176/511 过时状态
- tests/run_tests.py:165 行、28 个断言；:158 PySide6 缺失时 SKIP
- 目录体积：archive 11MB / backups 4.0MB / captures 644KB

## 11. 参考来源

- VIA：https://github.com/the-via/app ；https://www.caniusevia.com/docs/whats_new
- Vial：https://github.com/vial-kb/vial-gui ；https://get.vial.today/
- QMK：https://docs.qmk.fm/ ；磁轴主线支持 issue：https://github.com/qmk/qmk_firmware/issues/25875 ；MAGDA：https://acheronproject.com/magda/porting/
- ZMK：https://zmk.dev/docs ；Studio：https://zmk.dev/docs/features/studio ；HE 模块：https://github.com/cr3eperall/zmk-feature-hall-effect
- Wootility：https://wooting.io/wootility ；Analog SDK：https://github.com/WootingKb/wooting-analog-sdk
- SignalRGB：https://signalrgb.com/ ；开发者文档：https://docs.signalrgb.com/developer/
- Keychron Launcher：https://launcher.keychron.com/ ；HE Mode 说明：https://www.keychron.com/blogs/news/how-to-use-he-mode-on-keychron-launcher
- MCHOSE：https://support.mchose.store/ ；MonsGeek：https://monsgeek.eu/pages/download-center
- 开源磁轴工具：https://github.com/peppapighs/libhmk ；https://github.com/peppapighs/hmkconf ；https://github.com/ReBotLab/ReConf
- 官方 WebHID bundle 分析副本（本地）：archive/webdriver/webdriver/
- 本项目协议与逆向记录：README.md、REPORT.md

## 12. 修复进展（2026-11-24 晚）

- 已修复 P0-1/P0-2：app/backend.py 中 backup/restore/calStart/calFinish 的重复定义已删除（原第二份 calFinish 会覆盖按快照恢复的版本）；离线测试新增“Backend 无重复槽位”回归断言。
- 已完成官方式校准页：实时上报开关、开始/保存校准、键盘图实时按压深度（0xA0 调试帧，字段 keycode/ADC/行程/calibraCnt）；打开时按官方行为关背光，关闭时恢复。
- 仍未处理：P0-3（GUI 可直接绑定 FN 0x08 长按恢复出厂，无确认）；P1 的 CLI 旧槽位释放、主线程 I/O、打包/CI、单实例锁等。

## 13. 后续修复状态（截至 v1.115.0，2026-11-28）

| 原问题 | 当前状态 |
|---|---|
| P0-1 GUI 校准结束未按快照恢复 | 已修复：生效的 calFinish 按 pre-cal 快照恢复并回读校验；v1.81 起 calSave 再回读校验亮度/debugMode 是否恢复 |
| P0-2 backend backup/restore/calStart/calFinish 重复定义 | 已删除旧份，只保留正确实现；离线测试新增「Backend 无重复槽位」回归断言 |
| P0-3 GUI 可直接绑定 FN 0x08「长按恢复出厂」 | 已防护：后端 token 守卫（isFactoryResetToken，setKey/setKeyMany 默认拒绝）+ GUI 二次确认 + CLI 需 `--force` |
| P1 CLI bind-* 重绑不释放旧槽位 | 已补：bind-mt/tgl/dks/fn/media/macro 等统一先释放旧槽位 |
| P1 GUI 无单实例锁 | 已加 QLockFile 单实例锁；CLI/GUI/官方网页驱动并发仍靠文档约束 |
| P1 restore 失败无自动回滚 | 已加 VID/PID 校验与失败自动回滚 pre-restore 快照 |
| P1 qmldir 幽灵类型 | 已清理：components/qmldir 6 条 + pages/qmldir 11 条，与现有文件一致 |
| P1 app 版本与文档脱节 | 已统一：`app/main.py` 为 1.115.0 |
| CanonicalState 只骨架、QML 大量型号硬编码 | 已完成（v1.115.0）：CanonicalState 完整投影（schema/identity/status/performance/lighting/travel/perkey/layout/board/catalogs/slots/limits/capabilities/extra；limits 含 keys=68、matrixKeys=128（校准索引空间）、macroSlots=10、limits.lighting 语义数组 mainForcedFullColor/mainNoSpeed/sideSpectrum/sideUsesSpeed/sideUsesColor），to_qml() 生成与旧 info_map 键集/值/顺序一致的扁平 dev map，to_dict() 提供 nested 视图；state provider info=to_qml()，snapshot 额外返回 canonical；golden 等价测试覆盖读序/device/cal_keymap/config_fp/layout/adv/keys/perkey/slots/board/limits。QML limits 去硬编码（Remap/Advanced/Lighting/Keys/PerKey/Calibration/Test/Macro 取 dev，缺数据回退旧常量；MacroPage 用 macroSlots、CalibrationPage 用 matrixKeys、LightingPage 用 limits.lighting 语义数组），像素回归 14 页最大差异 0.036%；backend 标签清理（n68.RATE_NAMES/decode_action 迁 catalogs.rate_name/decode_action，直接 n68 引用 34→31；剩余 identity/family、legacy fallback、本地 dump/restore、raw Hid fallback）；新增 QML 发布收尾自检 objectName 检查 → 434 PASS。**nested canonical 已迁移 10 页 + shell（Main/DeviceLanding；页面 Lighting/Remap/Advanced/Keys/Performance/PerKey/Calibration/Test/Macro/Config）**：backend canonicalState Property → LightingPage 已 canonical-only（删除 `property var dev`/`onDevChanged` 与所有 flat fallback，只读 canonical.status/lighting/catalogs/limits/capabilities；Main 不再给 LightingPage 传 dev）；其余 9 页仍 canonical 优先、逐字段回退扁平 dev、再回退 NANO68 常量；QML harness FakeBackend 的 canonicalState 从 fake dev 派生并 notify=updated（setCaps 后导航门控可刷新）；整体 flat 层仍未删除，空/旧 backend/无设备行为不变。MacroPage/ConfigPage 本轮接入（范围有限）：Macro 取 canonical.status.ok/limits.macroSlots（dev 回退）、宏数据仍独立走 backend.readMacros（canonical 无 macros 段）；Config 取 canonical.status.ok/capabilities（dev 回退）、profiles/本地文件仍按原逻辑；**shell 已迁移（Main/DeviceLanding）**：Main 绑定 canonical（导航 `capabilityEnabled` 优先 `canonical.capabilities`、home polling/`deviceReady` 优先 `canonical.status.ok`、侧栏「已连接·固件」优先 `canonical.status.version`）；DeviceLanding 增加 canonical 属性（active 固件版本 fallback 优先 `canonical.status.version`；卡片仍来自 `backend.devices`）；Main/DeviceLanding 的 dev 主要用于 fallback/兼容；**仍未迁移**：SettingsPage 等（DeviceLanding/Main shell 已迁移）（flat fallback 保留）；QML 灯效语义数组/校准矩阵/宏槽数已由 dev.limits 数据驱动，剩余常量集中在 backend legacy 与 identity/family |
| 收尾体验缺口（固件提示/本地数据/提交哈希/首次默认值/点击穿透） | 已完成（v1.115.0）：固件提示参数化（firmware_tested；基础 NANO68=1.10 一次性提示，Pro/Plus 不启用）；关于页清空本地数据两步危险确认（删 %LOCALAPPDATA% 下 LibreLions，不碰键盘配置，下次启动执行/失败重试）；版本行提交哈希（git short hash/—，LIBRELIONS_COMMIT 覆盖）；首次启动默认主题跟随系统/配色默认紫/语言按 QLocale；设置页输入 blocker 修复卡片 hover/点击穿透；Pro/Plus 默认名 model-aware；Pro/Plus 保持可写（无真机验证，写入前备份） |
| NANO68 Pro/Plus 无识别与实验性提示 | 已实现（v1.114.0，实验性）：官方 bundle 确认 Pro/Plus 共用 Fire controller，只白名单 base 0x1064 + Pro 7 PID + Plus 0x1101（Ultra/LL 排除）；n68 NANO68_FAMILY/family_info/product_id_for_path，device_paths/dump/restore/adapter 按 family PID；DeviceCard 左上「实验性」角标 + 进入配置前 LModal 警告（HusCheckBox「不再提示」按 model 写入 ui-settings experimentalAcknowledged，不勾选每次提示）；16 项测试 → 400。**限制**：Pro/Plus 无真机验证（仅官方同 controller 证据），写入前备份；Ultra 未发布不白名单；QML 型号硬编码仍在 |
| NANO68 功能实现仍绑在 backend、无 provider 层 | Phase 1 已完成（v1.113.0）：`app/devices/features/nano68/`（约 2476 行）实现 Nano68Features + 9 域 provider（state/lighting/perkey/performance/remap/travel+shaft/advanced/macros+monitor/calibration/backup+restore+factory，stateless、session 由 backend 传入）+ catalogs；`Nano68Adapter.features(path)` 返回真实 facade，FakeAdapter 支持 features/raw_hid；backend 4837→4270，只保留编排/策略与同名旧 shim；QML DeviceCard identityWarning、守卫消息 T()+英文翻译；101 项测试 → 384。**仍未完成**：backend 残余 n68 接触点（legacy fallback/_device_hid/decode_action 文案/本地数据工具/set_io_observer）、高级键/restore 极端回滚与路径重绑编排、第二型号全功能、QML 型号常量硬编码、caps 为静态声明、守卫仅非 NANO68 fake 子集可见（CanonicalState 已于 v1.115 完整投影，见上一行） |
| 功能层无抽象、无法按型号/能力门控 | Phase 0 已完成（v1.112.0，非完整迁移；功能实现已于 v1.113.0 Phase 1 迁入 providers，见上一行）：新增 `app/devices/features/` 契约骨架（FeatureProvider/9 领域 ABC 全 NotImplemented/DeviceFeatures/CanonicalState 骨架/KeyboardSession）；`DeviceCapabilities` 增 detail/点号 supports/to_qml_dict（to_dict 仍 8 粗键）；backend capabilities Property + dev.capabilities/limits/schema/identity + 47 槽 `_feature_guard`；QML Main/Lighting/Keys/Config 按 caps 显隐（旧后端全显示、缺细分回退粗根）；46 项测试 → 283。**未完成**：真实 feature 仍在 backend 直连 n68、Nano68Adapter.features(path) 返回 None、CanonicalState 仅骨架、第二型号全功能未做、Phase 1+ 才迁移 45 槽/2400 行；caps 为静态声明非设备上报；守卫消息英文未 i18n |
| 拔掉/选择失败被自动切到其他键盘 | 已修正（v1.111.3）：移除 `_auto_select_active`/`_select_failover_path`/`_failover_active_path`；active 被拔掉（2 次 poll，同 serial 重枚举可 rebind 除外）只清空并回首页，不自动选另一把；`_check_home_arrival`/refresh/refreshDevices 无 active 时不自动选、不读任意键盘；selectDevice 失败 previous 在则恢复、不在则清空（不切别的），QML 留主页 toast；30 项测试，总数 237 |
| serial 不唯一时多设备身份/数据冲突 | 已处理（v1.111.3）：HID serial 只是 USB 描述符字符串（真机 2024-04-25 像批次/日期），多设备 present 同 serial 时用路径限定 effective uid `serial:<serial>#p:<sha1(path)[:8]>` 隔离卡片/名称/profile，并带 `identity_ambiguous`/`identityWarning`（每 serial warning 一次）；冲突出现/消失时 active 的 serial-only profile/名称往返迁移，历史共用目录无法拆分时保留+warning；无 serial 仍 path hash。限制：冲突身份会随出现/消失变化，历史共用数据无法拆分 |
| 设备名/profile 目录随 USB 口变化、旧数据未迁移 | 已实现（v1.111.2）：n68 UID serial 非空 → `serial:<serial>`（换口/重枚举稳定），无 serial → `no-serial:<sha1(lower(path))[:12]>`；legacy_device_uid 仅供迁移；backend 首次识别 active 时自动迁移旧 profile 目录（`os.replace`，新目录已存在则保留新、旧不删）与 devices.json 旧 uid 名称（新已存在保留新）；每对每进程一次、重启后 no-op；失败 log 不影响连接；21 项 UID/迁移测试 → 207 PASS；真机单设备用临时 LOCALAPPDATA 副本验证（旧 uid→serial、目录迁移、二次启动不重复） |
| 多设备共用全局产品级锁、无法并行 | 已实现（v1.111.1）：n68.py 按物理设备生成 named mutex（serial 优先；无 serial 用 path hash；名字 `Global\\LibreLions-NANO68-DeviceLock-v2-<hash>` 不泄露 path），多锁账本按名独立 handle/depth/owner；不同 key 跨线程/进程可并行、同 key 串行；Hid 开 handle/HidD 读 serial 后取锁，Nano68 重入同一把；`N68_DEVICE_LOCK_NAME` 可强制单锁，`device_lock()` 默认产品锁为 legacy/test helper；新增 18 项锁测试 → 186 PASS |
| 单设备假设过强、无多设备首页/HAL | 部分实现（v1.111.0，实验性）：多设备首页（devices/activeDeviceId/selectDevice、DeviceCard、0/1/多台响应式 Flow）、每设备独立 profile（按 uid）、app/devices/ HAL（KeyboardAdapter discovery/identity/session + Nano68Adapter + FakeAdapter + registry）；selectDevice 失败回滚、active 拔出 failover、path 重枚举、同路径换机重 probe、断连卡 TTL；434 项测试（含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能）/i18n 17/visual **44 图** PASS。**未完成**：无第二真机/Pro/Plus 真机、双设备时序未验证；CanonicalState nested 已迁移 10 页 + shell（其余页面仍扁平兼容）；backend 残余 n68 接触点/旧 shim/路径回滚编排；QML 灯效语义数组/校准矩阵/宏槽数已数据驱动；capabilities 静态声明；打包/CI/签名/自动更新暂缓；日志不上传 |
| 多设备热插拔/失败切换可靠性 | 已实现基础保障（v1.111.0，fake/patched 验证）：active 拔出 2 次 poll 后清空并回首页（v1.111.3 移除自动 failover）、selectDevice 读状态失败回滚旧 active/previous 不在则清空（v1.111.3 不切别的）、USB path 重枚举按 serial（其次 uid）重绑定、同路径换机 absent→present 清 identity 重 probe、非 active 断连卡 TTL 清理；v1.111.1 起锁按设备 serial/path 分；真机双设备时序未验证 |
| 最小窗口下灯效页重进保留旧滚动位置 | 已修复（v1.110.4）：LightingPage.onVisibleChanged（visible=true）在 syncFromDev/清 dirty 后置 `if (pageFlick) pageFlick.contentY = 0`；无 UI/截图变化，102 + 17 检查全 PASS |
| 选择当前语言出现加载/无谓动作 | 已修复（v1.110.3）：SettingsPage 比较 code===i18n.language 直接忽略；I18n.setLanguage 同语言返回 {changed:false}，不保存文件/不装 translator/不重启；i18n_check 新增「同语言选择是真正 no-op（文件字节不变）」 |
| 切换语言后「默认紫」变成「自定义」 | 已修复（v1.110.3）：原 setLanguage 现场 install_translator+retranslate 触发 LSegmented 回调误存 accentMode=custom；现切换只保存 uiLanguage → 自动重启新进程加载，不现场 retranslate，配色字段保持；i18n_check 新增「切换语言保留 accentMode」（17 项 PASS）；用户当前已恢复 default |
| 退出/重启时日志出现成批 QML `Cannot read property ... of null` 警告 | 已修复（v1.110.2）：根因是进程退出时 QML context 对象（backend/themeBridge/i18n）先于 QML 引擎销毁；新增 aboutToQuit `teardown_qml()` 先关根窗口并销毁引擎再 `backend.shutdown()`，关闭期 QML 警告降 DEBUG；--selftest/--shots 的 QML WARNING 数 0（修复前 12 条），无 UI 变化，main.py 295→323 行 |
| 英文 Travel 右栏截断 / 改键切分类列表消失 / 语言切换需手动重启 | 已修复（v1.110.1）：KeysPage 轴体下拉一行 + 应用按钮另起一行占满宽度、说明换行、三个批量按钮 Flow 自适应（右栏 380 无溢出）；语言切换改为保存 uiLanguage 后自动重启（释放单实例锁 + QProcess.startDetached → 新进程到主页，失败 toast 手动重启），使 backend.keyOptions group 与 QML 语言一致（Remap System 25 项正常）；TS 762 条 0 unfinished/qm 91618 字节；102 + i18n 15 PASS |
| 界面仅中文、无 English | 已实现（v1.110.0）：设置页语言下拉（zh_CN 默认 / en_US）由 app/i18n.py 桥驱动，uiLanguage 持久化到 ui-settings.json（保留其它字段），需重启生效（设置页提示）；启动按语言安装 QTranslator（en_US 加载 librelions_en_US.qm）；QML 493 处 qsTr、backend 426 处 T()、23 个 n68 动态标签 seed；TS 762 条 0 unfinished + .qm 91.6 KB；tools/build_i18n.py 提取/编译；tests/i18n_check.py 15 项 PASS |
| 键盘底部行有空位 / 设备页空状态提示偏心 | 已修正（v1.109.1）：layout.json 底行 SPACE 7u、RAlt/@FN/RCtrl x10/11/12、方向键 x13/14/15，16 列无空洞（所有键盘形象共用该 layout）；DeviceLanding 空状态 `verticalCenterOffset: -24` 使连接提示视觉居中；已知空状态具体像素未截图验证（设备在线时无法进入），layout 数据已校验 16 列无洞 |
| P1-4 HID 长操作冻结主线程 | 已完成（v1.109.0）：单 QThread + _HidOpWorker；applyPerfAsync/factoryResetAsync 立即返回 pending，operationStarted/operationFinished 信号收尾，n68 observer 经 ioActivityChanged 队列信号回主线程；fake 慢操作 1.86s/2.66s 期间主线程心跳 40/57 次、最大间隔 <60ms，无跨线程警告；评审后加固：worker 结果 dict/emit 异常回传失败不卡死、shutdown 清理在途 async/busy 状态、移除 asyncStageChanged 死信号；普通短读写仍主线程，backup/restore 仍同步 |
| CLI/GUI 设备级互斥缺失（P2） | 已完成（v1.109.0）：Windows 命名 mutex（默认 Global\\LibreLions-NANO68-DeviceLock-v1，4s 超时 DeviceBusyError，崩溃自动 abandoned 释放，同线程可重入，env 可覆盖）；跨进程超时 0.7/8.6s、崩溃 0.08s 释放、CLI info 失败提示清晰；GUI 设 1.0s 锁超时（CLI 默认 4s）；3 项离线锁回归；官方网页驱动不参与该锁 |
| P1-C 回归测试与截图覆盖不足 | 已完成（v1.109.0）：tests/run_tests.py 新增 40 项（fuzz/帧边界/load_dump/orphan_slots/collect_all）与 3 项设备锁回归（同线程重入/跨进程超时/子进程退出后获取）→ 59→102 项全通过；--shots-dark + 设置/关于/许可截图（浅 14 + 暗 14）；visual_check.py 37 图/14 对结构检查 PASS |
| 恢复出厂卡片背景/按钮尺寸再微调 | 已调整（v1.108.2）：卡片背景改 transparent（保留 colorBorder 细边框）；按钮 sizeHint small、文案改全称「恢复出厂设置」；固定红强调与两步确认逻辑不变 |
| 恢复出厂卡片样式突兀 / 单击即执行风险 | 已调整（v1.108.1）：卡片改普通卡片底色与正常标题「恢复出厂」；按钮/弹窗图标/确认按钮固定 #E5484D（hover #F06A6A / active #C93C42，白字，不跟随主题）；两步确认（「恢复出厂设置」→「二次确认」明确校准数据不可从备份应用），仅第二步确认才调用 backend.factoryReset |
| 缺少整机恢复出厂入口 | 已实现（v1.108）：协议 0xEE 空 payload（官方 bundle FactoryDataReset）；CLI `factory-reset` 默认 dry-run、`--apply` 先完整备份再发送；backend 新增 `factoryReset` slot（备份→发送→等待恢复→刷新，返回 saved）；GUI 配置页「危险操作」卡片 + danger LModal 二次确认；已按用户授权真机验证：配置重置、info 正常；校准状态未验证（0xAA 不可读，cal status 需按键采样，不可备份） |
| 「清空列表」toast 文案不够明确 | 已优化（v1.107）：旧「列表已清空，要保存再点一下」→ 新「已清空编辑列表（未写入设备），点「保存宏」后生效」；语义不变（仍只清本地编辑列表，保存宏才写设备） |
| 宏页最小窗口拖拽中断 / 拖拽后回顶部 / 清空即写设备 | 已修复（v1.106）：拖拽命中层固定在列表视口左侧（不随 delegate 回收，按 contentY+mouse.y 行高 44 计算行号），自动滚动/ghost 不变；finishStepDrag 记录插入下标，forceLayout 后 positionViewAtIndex(..., ListView.Center) 定位到插入点；「清空列表」只清当前编辑列表并 refreshDirty、不写设备（toast 提示，保存时才写） |
| v1.104 回归：常规忙碌遮罩丢失转圈 | 已修正（v1.105）：v1.104 的 showSpinner 绑定为 initialLoading，导致除初始加载外的设备读取/写入遮罩都无转圈；改为 `!applyingAppearance || initialLoading`——仅主题/配色「应用中…」无转圈，常规设备忙碌与初始加载保留转圈；其余遮罩样式/文案/覆盖/拦截不变 |
| 配色无默认紫 / 取色器拖动卡顿 / 主题切换像卡死 / DKS 区间缺底色 | 已调整（v1.104）：配色分段改 3 段（默认紫/跟随系统/自定义），ThemeBridge 新增 default 模式 #722ED1 并持久化 accentMode=default；LColorPicker 新增 committed（关闭后提交，拖动不重算主题）；Main 新增 applyAppearance（BusyOverlay 无转圈「应用中…」，30ms 后重算、40ms 后关闭），SettingsPage 与标题栏主题按钮统一走该路径；DKS 区间恢复 colorFillQuaternary 浅灰底、仅去掉边框 |
| 清除 × 命中区小 / DKS 区间常驻外框 / 宏页停留上次槽位 / 分段配色不统一 | 已细化（v1.103）：新增 LSelect（右侧透明命中层整行高、约 30px/自适应，仅悬停有值生效）替换 8 个可清除下拉；DKS 区间 1-4 格未选中透明、选中/拖选主色块+白字；MacroPage 每次进入先重置 M1 再静默重读；新增 LSegmented（灰轨道 + colorPrimary 选中胶囊/白字）替换设置页两个分段选择器 |
| 下拉框清除语义混乱 / 主题配色按钮分散 | 已处理（v1.102）：16 个 HusSelect 按空状态合法性分 8 保留 × / 8 clearEnabled:false（只显示箭头）；修复 AdvancedPage 点选后 currentIndex 绑定断开（syncFormSelects 命令式回写）；设置页 5 个 HusButton 改为两个 HusSegmented（主题 3 段/配色 2 段、block 等宽、双向同步且仅用户点击保存一次），LColorPicker 保留、语言下拉不可清除 |
| 许可查看器重建时白闪/空白 | 已优化（v1.101）：重建期间显示无边框/无背景小号「加载中…」占位（18px 主色旋转图标 + 12px colorTextTertiary，至少 80ms）；新查看器 opacity 0→1 160ms OutCubic 淡入（关闭动画直接显示）；loading/viewerOpacity/fadeIn/loadGeneration 状态机与代次校验丢弃旧 Timer；真实窗口时序验证 PASS，总过渡约 0.24–0.34s |
| 许可文本滚动后切换条目白屏（v1.99 未彻底修复） | 已彻底修复（v1.100）：真实窗口诊断确认真实 Flickable 不在 parent 链（v1.99 的 contentY 复位为空操作）且滚动态换 text 渲染不可靠；改为每次切换条目用 Loader 销毁并重建 HusTextArea（新实例 contentY=0、无滚动/渲染残留），同条目跳过、不同条目即使文本相同也重建；真实窗口两个复现场景 PASS，右键菜单/复制/全选/主题颜色回归 PASS；重建瞬间可能有短暂空白/一帧过渡 |
| 许可文本滚动后切换条目显示不全/空白 | 已修复（v1.99；真实 Windows 窗口仍复现，v1.100 改为重建查看器彻底修复）：根因是 `scrollToBeginning()` 只复位 cursorPosition 未复位内部 ScrollView contentY，且文本相同时提前 return；修复为 shownEntryIndex 守卫 + resetTextScroll 沿 parent 链复位 contentY + showEntry 先复位后换文本、布局后 Qt.callLater 兜底 + applyCatalog 打开时 shownEntryIndex=-1；验证长→短/短→长/同长度/连续切换/重开后均从顶部展示 |
| 许可文本区选中文字/边框配色不统一 | 已微调（v1.98）：亮色选中文字 #ffffff（品牌主色选区上提高可读性）、暗色保持主题默认 #f3f3f3；边框始终为主题灰 `colorBorder`（亮 #26000000 / 暗 #26f3f3f3），hover/focus/选中不再变主色；选区底色、右键菜单、框选、滚动、Esc 不变 |
| 许可窗口版权措辞不准确 / 文本区无复制入口 | 已修正（v1.97）：版权措辞改为「版权归各自的著作权人所有，详见其源码文件头部声明」（关于页/许可窗口/THIRD_PARTY_NOTICES）；许可列表 license 字段精简为三选项（选择说明只在正文合规块）；许可文本区新增 HusContextMenu 右键菜单（复制/全选，无选中复制置灰、已全选只显示复制） |
| PySide6 三选一许可未说明 | 已补齐（v1.96）：核实 PySide6-Essentials/shiboken6 METADATA 为 LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only；关于页与许可窗口明确三选项及本项目选择（LGPL-3.0 动态链接）；窗口依次附 LGPL-3.0/GPL-3.0/GPL-2.0 全文；新增 licenses/GPL-2.0.txt（licenses 共 9 份）；THIRD_PARTY_NOTICES §1 同步 |
| LGPL-3.0 动态链接合规说明不完整 | 已补齐（v1.95）：关于卡新增 Qt/PySide6（LGPL-3.0 动态链接）醒目声明；许可窗口 Qt 条目增加「合规提示」块（受 LGPL-3.0 约束、共享库可替换、Qt 版权、LGPL+GPL 全文、源码链接）；THIRD_PARTY_NOTICES §1 补充分发要点（携带 LICENSE/licenses/THIRD_PARTY_NOTICES、onedir、in-app 声明、不得限制替换/反向调试） |
| 关于页缺少完整第三方许可声明 | 已实现（v1.94）：版权卡改「项目许可证：Apache License 2.0」；新增「开源许可声明」LModal（info tone、940 宽、左侧 9 个第三方项目列表 + 右侧只读等宽全文、可滚动、单按钮关闭）；backend 只读 licenseCatalog()（无设备 IO，读仓库 LICENSE/licenses/docs，缺失给提示不抛错）；新增 colorama/win32-setctime/Python 许可证文本并更新 THIRD_PARTY_NOTICES |
| 忙碌遮罩只盖内容区、不盖标题栏 | 已修复（v1.93）：BusyOverlay 改为 Overlay 层 T.Popup，覆盖整个窗口（含自绘标题栏）+ 全屏 MouseArea；忙碌期间标题栏/窗口按钮 QML 点击被拦截；行为/颜色/文案不变。已知限制：原生 WM_NCHITTEST 使标题栏空白处仍可拖动窗口 |
| 「保存并离开」弹窗与忙碌遮罩重叠 | 已修复（v1.92）：LModal 新增 `closeForWork()`（无动画立即关闭）；保存并离开与其余会触发设备写入的 10 个确认弹窗统一改为「先关闭弹窗 → `Qt.callLater` 执行写入/跳转」，失败留页 + toast；AdvancedPage 冗余私有项删除 |
| 弹窗样式/按钮顺序不统一 | 已统一（v1.91）：新增 LModal 通用外壳（继承 HusModal）；tone 图标 none/info/warning/danger、副标题走 description、按钮顺序 [取消][次操作][确认(主色)] 且 NoFocus；16 个 HusModal 全部迁移（none 3 / info 3 / warning 8 / danger 2），objectName 保留 |
| 宏页进入闪全屏加载遮罩 | 已修复（v1.90）：新增 `backend.readMacrosQuiet()` 静默读取（不显示遮罩、仍真实读设备、失败处理不变），宏页进入改走静默读；显式「重新读取」仍用 `readMacros()` 并显示加载提示 |
| 灯效/宏页未保存修改易丢失 | 已实现保护（v1.89）：进入页面重置为设备状态（灯效 syncFromDev / 宏 readMacros）；离开/切子页/切宏槽位弹「配置未保存」（留在此页/放弃并离开/保存并离开），记录原目标并在保存或放弃后跳转；保存走 savePending（applyLight/writeMacro），失败留在本页；点当前页/同宏/断连不弹窗 |
| 改键「重置（无功能）」选项易误解为恢复默认 | 已改名（v1.88）：完整名「写空键（无功能）」、短名「写空键」；token NONE 与行为不变（写入 FF 00 00 空键、无输出），与「恢复默认键值」按钮（读设备出厂默认恢复该层）区分 |
| P1 数字键改键被写成字母（O→4 变 A） | 已修复（v1.87）：`resolve_key()` 改为 KC 名字优先、十进制回退在后；裸数字 0-9 → KC_0..KC_9（4→0x21、0→0x27），原始键码用 0x 前缀；GUI/CLI 均修复，新增 4 项回归测试 |
| P1-3 全键盘测试页 | 已完成（v1.83 实现、v1.84 重构、v1.85 细节调整、v1.86 入口/提示调整）：TestPage 全屏覆盖层改为本地 Qt 按键事件（不产生设备 I/O、不与键盘通信）；v1.85 起键盘图为固定物理布局（backend.testLayout() 读 app/layout.json，无设备也可用、可测键 67、@FN 显示 FN）、副标题改「按下键盘上的按键进行测试。」、统计面板（APM 3 秒/清空）、移除右上角「返回首页」按钮；键帽按下缩小（scale 0.93）/松开回弹、三态；v1.86 入口移至主页右下角齿轮左侧 12px、重进清空统计、三行提示文案、标题右移 14px；面包屑/标题栏首页按钮关闭（Esc 作为可测试按键计入统计）+ 与设置层互斥；v1.109 起 --shots 浅 14 页 / --shots-dark 暗 14 页，均含键盘测试页 |
| P1-8 高级键写入非事务性 + 孤儿槽位无清理 | 已完成（v1.82 后端 + v1.83 GUI）：bindMT/bindDKS/bindTGL/bindPair 失败自动回滚旧 keymap/槽位/travel，回滚失败自动清理孤儿槽位；`n68.py` 提供 `orphan_slots()` / `clean-orphans`，backend 提供 `orphanReport()` / `cleanOrphanSlots()`；高级键页检测到孤儿时显示 warning +「清理」按钮（确认后调用） |
| P1-6 亮色模式逐页回归 | 已完成（v1.109.0）：--shots 浅色 14 页 + --shots-dark 暗色 14 页（设备选择 + 9 配置页 + 设置/关于/许可 + 键盘测试），visual_check.py 检查 39 图/14 组亮暗对（含 2 张 fake 多设备证据）PASS |
| dump schema 校验 | 已完成（v1.82）：dump 带 `schema=1`，旧备份兼容、未来 schema 被拒绝；离线测试覆盖 |
| 配置文件可靠性 | 已完成（v1.82）：本地配置档 JSON 原子写（临时文件 + `os.replace`）；后端用 loguru 记录写失败/回滚/清理 |
| 测试 | 离线测试 434 项（含多设备/HAL/锁/UID/选择 + Phase 0/1 + 家族/实验性 + CanonicalState/QML limits/收尾功能）+ i18n check 17 项，全通过（v1.109 新增 40 项 fuzz/帧边界/load_dump 12/orphan_slots 5/collect_all 5，另 3 项设备锁回归；v1.110 新增 i18n_check 15 项，v1.110.3 再加 2 项（同语言 no-op/切换保留 accentMode）→ 17 项；visual_check 37 图/14 对 PASS） |
| 仍开放 | 多设备/HAL 实验性（无第二把真机、真机双设备时序未验证；NANO68 9 域 provider 已迁移（Phase 1），CanonicalState 已完整投影（v1.115）且 nested 已迁移 10 页 + shell，backend 仍保留 legacy n68 fallback/旧 shim/路径回滚编排，第二型号全功能未做；capabilities 已驱动 QML 门控但为静态声明非设备上报；QML 灯效语义数组/校准矩阵/宏槽数已数据驱动；nested canonical 已迁移 10 页 + shell（Main/DeviceLanding）（SettingsPage 等（DeviceLanding/Main shell 已迁移）待迁移）；锁已按 serial/path 分设备（不同键盘可并行、同键盘串行；无 serial 重枚举会换锁；`N68_DEVICE_LOCK_NAME` 可强制单锁）；uid serial 已稳定并自动迁移旧 profile/名称（无 serial 仍按 path；升级前已换口可能反推不到旧 uid；新旧冲突旧不删不合并）；重复 serial 已用路径限定身份隔离（冲突出现/消失身份会变化，历史共用数据无法拆分时保留）；failover 约 2 次 poll ≤5s）；普通 HID 短读写仍在主线程、backup/restore 仍同步（GUI 无入口）、官方网页驱动不参与设备锁、async 自动化覆盖仍限于 fake harness（设备锁有 3 项离线回归）、视觉检查为结构级 smoke 非 golden、i18n 只做 zh_CN/en_US 且切换语言立即重启回主页（同语言直接忽略；自动拉起失败时需手动）、n68 CLI/backend 日志/缺失许可证兜底文案仍中文、动态数量文案用 key(s)/slot(s) 简化、英文截图未入 docs、应答 cmd/addr 匹配、打包/CI（暂缓：用户明确暂不考虑发布打包） |
