# LibreLions 交接说明（HANDOFF）

> 当前版本：**v1.81**（2026-11-26）。新对话优先读本文件 + README.md；PROJECT.md 已同步到 v1.81，审计/路线见 AUDIT.md / ROADMAP.md。

## 1. 项目与运行

- 项目：Madlions NANO68（USB `373B:1064`，固件 1.10）的第三方离线本地驱动。
- 代码：Python 3.10+ / PySide6 / PyHuskarUI QML / `n68.py` HID 核心。
- 启动：`python run_app.py` 或 `start.bat`。
- 当前版本入口：`app/main.py` 的 `setApplicationVersion("1.81.0")`；离线测试 47 项。
- 文档版本：README / PROJECT / AUDIT / ROADMAP / REVIEW 均为 v1.81（REVIEW.md 保留 v0.38 历史正文，文末 §13 为截至 v1.81 的修复状态）。

### 本轮 v1.81 改动（2026-11-26）

- 文档同步：README / PROJECT / AUDIT / ROADMAP / HANDOFF / REVIEW 统一到 v1.81（行数、@Slot/信号数、页面清单、测试数 47、速度公式、keymap 类型、cal 命令等）。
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
- 47 项离线测试保持全通过。

## 2. 当前 UI 结构/约定

- 侧栏顺序：改键 → 灯效 → 行程 → 高级键 → 宏 → 校准 → 配置。
- 灯效子页：自定义键灯；行程子页：性能。
- 设置页是主页右下角齿轮打开的独立全屏内容层，不占侧栏：
  - 顶部面包屑：首页 › 软件设置；点首页返回主页。
  - 左栏：界面设置 / 关于 LibreLions。
  - 每次打开设置都强制回到「界面设置」，即使上次停在「关于」。
  - 打开设置、切换设置子页都调用 Main 的 `resetFocus()`。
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

- `app/qml/Main.qml`：窗口、侧栏、页面栈、页面切换/首页过渡、设置层、焦点/滚动重置。
- `app/qml/pages/SettingsPage.qml`：设置页 UI、面包屑、主题/配色控件、关于页。
- `app/qml/components/DeviceLanding.qml`：设备主页 + 右下角设置齿轮。
- `app/qml/pages/ConfigPage.qml`：本地配置、导入/导出（含导出文件名预填）。
- `app/qml/components/LColorPicker.qml`：HusColorPicker 包装；禁用时变灰。
- `app/theme_bridge.py`：系统强调色/自定义强调色桥接、应用主题主色、持久化。
- `app/ui_settings.py`：`ui-settings.json` 读写（themeMode/accentMode/customAccent）。
- `app/main.py`：版本、启动、主题初始化、`themeBridge` context property。
- `app/backend.py`：QML ↔ n68.py；新增 `appVersion()`、`openLogFolder()`、主题设置槽。
- `app/qml/pages/SettingsPage.qml` 的 `githubUrl` 目前硬编码为 `https://github.com/wmrasw/LibreLions`，发布前请和用户确认。

## 4. 验证命令

```bash
python tests/run_tests.py     # 47 项离线测试，无需设备
python -m app --shots         # 10 个页面截图，需要设备连接
```

- 当前测试结果：全通过。
- `--shots` 不包含设置页；`docs/ui-settings.png` 是单独用 QML harness 生成的。
- 本机当前存在 `%LOCALAPPDATA%\LibreLions\ui-settings.json`（用户本地主题/强调色设置），不要随意删除或覆盖。

## 5. 设备状态/风险（重要）

- 完整备份基线：`backups/FULL-BACKUP6.json`（func/travel/4 层键位/宏/灯效等）。
- **2026-11-26 20:28 已清理历史孤儿槽位，当前设备与基线完全一致**：固件 1.10（build Apr  7 2025,18:22:58）；func / app / travel / 4 层键位 / 宏 / DKS / 逐键 RGB / MT / TGL 全部与 FULL-BACKUP6 相同（整机指纹 `8e152910…`）；高级键占用 MT 0/32、DKS 0/32、TGL 0/32。
- 清理前状态与成因（2026-11-26 复核）：
  - 清理前 MT slot0=`10 00 06 14 00 19`、slot1=`10 00 19 14 00 06`（OKS C↔V 的槽位结构：本方动作 + `0x14 00 对方键码`），TGL slot0=`10 00 41`（动作=F8）；三者均无 keymap 条目引用（`python n68.py adv` 显示 `keymap entries with advanced types: 0`），但 UI 高级键页按槽位占用显示 MT 2/32、TGL 1/32，且整机指纹与 FULL-BACKUP6 不同。
  - **成因：v0.62（2026-11-25）之前的 CLI 改键/重绑路径（remap 及部分 bind-*）在写新 keymap 前没有释放旧高级键槽位**（README v0.62 记录了该修复）。残留字节形态正好是“OKS 配对 + TGL 绑定”写过的槽位数据，而 keymap 已被改回普通键、槽位未清。
  - 时间线证据：`backups/` 里 11-23 23:32 之前的全部备份 MT/TGL 均为 0；11-24 22:19 的代码快照 `backups/code-before-cal-20261124.zip` 中 n68.py 仍只有 1 处 `_release_advanced`（CLI 未释放）；11-26 17:45 的两份 pre-restore 快照已带这 3 个孤儿槽位（与 FULL-BACKUP6 仅差 MT/TGL）。因此残留产生于 11-24～11-25 的高级键手工测试，v0.62 修复后该缺陷不再产生孤儿槽位。
  - 清理前的完整备份：`backups/pre-orphan-clean-20261126-202850.json`（本地材料，不入库）。
- **残余风险**：高级键绑定不是事务性的——先写槽位块、再写 keymap（restore 则先写 4 层 keymap、再写 MT/TGL 块）；中途超时/断连/进程被杀仍可能留下孤儿槽位，目前没有自动检测/清理。建议后续加“绑定失败自动回滚 + 孤儿槽位检测/一键清理”。
- **不要为了“校验基线”直接 restore-all / 覆盖用户设备配置**。当前设备已与 FULL-BACKUP6 一致，无还原必要；只有用户明确要求恢复时才写。
- 本轮（v1.81）只改 UI/本地设置/文档，并对设备做了上述一次性清理；未改动任何功能配置。
- 设备读写仍可能被官方网页驱动/HID 工具抢占；同一时间只允许一个程序操作键盘。
- 主题/强调色/设置页相关代码不要重新引入已撤回的“设置页自身进场动画/额外 stop 逻辑”。

## 6. 建议后续

1. 全键盘测试页：用 0xA0 实时帧驱动全键盘热力图/深度条，不写设备。
2. HID I/O 迁到后台线程：备份/恢复/轮询率切换时界面不冻结，错误回传主线程。
3. 打包与 CI：PyInstaller onedir（LGPL 可替换库）、离线测试 + QML 冒烟。
4. 亮色模式逐页回归：设备选择页 + 9 个配置页亮色截图（本轮未做两套主题）。
5. 确认 GitHub 仓库地址是否需要修改/隐藏（SettingsPage 的 githubUrl 目前硬编码 `https://github.com/wmrasw/LibreLions`）。
6. 手动验证 Windows 原生保存对话框中导出文件名预填是否生效（不同文件选择器后端可能表现不同）。
7. 设置页截图可纳入 `--shots` 或单独生成脚本。
8. 语言目前只有简体中文；若要英文需补 i18n。
9. 发布前检查：LICENSE/NOTICE/THIRD_PARTY_NOTICES、PyInstaller onedir（LGPL 可替换库）；版本已统一 v1.81。

## 7. 新对话开场建议

> 先读 HANDOFF.md、README.md 和要改的 QML/Python 文件；不要覆盖设备配置，尤其不要直接 restore FULL-BACKUP6（当前设备已与基线一致，见 §5）；UI 改动后跑 tests/run_tests.py 和 app --shots，需要时生成设置页截图。
