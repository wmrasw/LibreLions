# LibreLions — NANO68 控制中心

> 当前状态、版本与交接说明见 **HANDOFF.md**。本文件部分内容仍是早期 v0.2 记录，页面/功能表可能过时。

Madlions NANO68（VID:PID `373B:1064`）的第三方开源本地驱动/配置软件。协议由官方网页驱动逆向并实机验证，离线运行、不需要管理员权限。

## 技术栈

- **语言**：Python 3.10+
- **GUI**：PySide6 6.11+（Qt for Python，LGPLv3）+ QML
- **组件库**：PyHuskarUI 0.7（Ant Design for QML，Apache-2.0）/ HuskarUI（MIT）
- **键盘图**：68 键 65% 物理布局（16×5 单位），自绘 QML 键帽，支持 4 层切换、多选、参数小字与悬浮提示
- **驱动核心**：`n68.py`，仅用 Python 标准库（ctypes Win32 HID）

## 目录结构

```text
nano68/
├─ app/                     # PySide6 + QML 图形界面
│  ├─ main.py               # 入口：QGuiApplication + HuskarUI 主题 + 引擎（--selftest / --shots）
│  ├─ backend.py            # QObject 桥接：QML <-> n68.py
│  └─ qml/
│     ├─ Main.qml           # HusWindow（无边框标题栏）+ HusMenu 侧边栏 + 页面栈
│     ├─ components/        # DeviceLanding 设备选择页 + 公共组件
│     ├─ pages/             # 改键 / 灯效(自定义键灯子页) / 行程(性能子页) / 高级键 / 宏 / 校准 / 配置
├─ n68.py                   # 驱动核心 + CLI（仅标准库）
├─ run_app.py / start.bat   # 图形界面启动
├─ install.bat              # 一次性安装依赖
├─ requirements.txt         # PySide6-Essentials / PyHuskarUI / loguru
├─ README.md                # 使用 + 协议文档（CC BY 4.0）
├─ REPORT.md                # 逆向记录（CC BY 4.0）
├─ LICENSE                  # Apache License 2.0
├─ THIRD_PARTY_NOTICES.md   # 第三方组件与 LGPL 合规说明
├─ licenses/                # LGPLv3 / GPLv3 / PyHuskarUI / HuskarUI / loguru 许可证文本
├─ docs/                    # 界面截图 + CC BY 4.0 文本
├─ backups/                 # 设备状态备份（本地，不入库）
├─ captures/                # 协议抓包（本地，不入库）
└─ archive/                 # 历史归档（旧 tkinter GUI、探针脚本、官方 bundle 分析副本；不入库）
```

## UI 改动约定（2026-11-25）

后续如果调整页面顺序、侧栏分组或控件排列，尽量保持这些约定：

- 页面只接收 dev 快照、调用 backend.*，不直接碰 HID。
- 任何显示设备当前值的控件（滑条/开关/输入框/下拉/取色器）在 dev 变化后必须显式同步一次；不能只依赖初次绑定，否则用户拖动过控件后绑定会失效。
- 所有设备读写自动触发布局顶层的忙碌遮罩；页面不需要自己再做全屏 loading。
- 多键/全部写入必须保留确认框；危险绑定必须先经 backend.isFactoryResetToken 判断。
- 新增或移动页面时同步更新：Main.qml 的 pageIndex/pageTitle/StackLayout、app/main.py 的 PAGE_KEYS、README 页面列表、docs/ui-*.png。
- 颜色优先用 HusTheme；Canvas 用明暗两套调色板，并在主题切换时 requestPaint。
- 文本与按钮不要依赖空格键触发；交互控件默认 focusPolicy: Qt.NoFocus，除非明确需要键盘输入。

## 快速开始

```bat
install.bat        :: 一次性安装依赖（PySide6-Essentials + PyHuskarUI）
start.bat          :: 启动 LibreLions
```

或手动：

```bat
pip install -r requirements.txt
python run_app.py
```

CLI（无第三方依赖）：

```bat
python n68.py -h
python n68.py info
python n68.py dump --out backups/my.json
```

## 架构

```text
QML 界面（Main.qml + pages/*，HuskarUI/Ant Design 组件）
        │  QVariantMap 数据 / 信号 / 槽
Backend(QObject)（app/backend.py）
        │  直接调用
n68.py（Hid / Nano68 / collect_all / write_all / ...）
        │  HID 65 字节报告（0x55 写 / 0xAA 应答）
NANO68 键盘
```

- 设备 I/O 目前在主线程同步执行（单次约 0.3-1s；切换轮询率会等待 USB 重枚举并自动重连）。
- 所有写操作：读当前值 → 写入 → 回读校验 → 失败用 HusMessage 提示。
- `python -m app --selftest`：启动后截图到 docs/ui-main.png 并退出。
- `python -m app --shots`：依次切换 9 个页面截图到 docs/ui-<page>.png。
- `python tests/run_tests.py`：离线协议测试（帧/应答/动作/行程/DKS/宏/校准会话/校准恢复策略），不需要连接键盘。

## 已实现（v0.2 界面）

| 页面 | 状态 |
|---|---|
| 设备 | ✅ 设备信息/当前状态/快捷跳转/刷新 |
| 灯效 | ✅ 主灯模式/亮度/速度/全彩/自定义颜色/箱灯，读写回校验 |
| 键灯 | ✅ 键盘图逐键取色、全部填充/关闭、切换到自定义模式（写入回读校验） |
| 按键 | ✅ 键盘图（68 键/4 层，点击选择）+ 改键 + 恢复出厂 + 行程/RT/死区编辑 + 每键 RT/连续 RT + 换轴（含隐藏编码）+ 断触优化 + 实时行程预览（胶囊含 RT 标记 + 折线图，总行程按轴体表；预览与 RT 开关解耦） |
| 性能 | ✅ 轮询率/防抖（USB 重枚举自动重连） |
| 高级键 | ✅ 键盘图选键 + MT/DKS（开下/下底/开上/上顶 + 1-4 个动作 + 4 区间拖选）/TGL/RS/OKS/SOCD/宏绑定 + 槽位占用 + 解除（写入回读校验） |
| 宏 | ✅ M1-M10 步骤编辑 + 键盘录制（自动追加按下/抬起与实际间隔）；保存/清空/回读校验；绑定在高级键页 |
| 校准 | ✅ 官方流程校准页：实时上报开关 + 开始/保存 + 键盘图实时按压深度（0xA0 调试报告） |
| 备份 | ✅ 路径备份/还原 + 自动 pre-restore 快照 |

## 路线图

1. **改键增强**：组合键（Ctrl+C 等）、按键搜索、层复制/清空。
2. **打包**：PyInstaller onedir（满足 LGPL 可替换库要求），不要单文件隐藏 Qt。
3. **健壮性**：设备 I/O 线程化、掉线自动重连提示、操作日志。

## 许可证与合规

- 代码：**Apache License 2.0**（`LICENSE`）。
- 文档：**CC BY 4.0**（`docs/LICENSE-CC-BY-4.0.txt`）。
- 第三方组件：`THIRD_PARTY_NOTICES.md`、`licenses/`。
- PySide6/Qt 为 **LGPLv3**：本项目以动态链接方式使用，未静态链接；二进制分发必须使用可替换库文件的目录布局（onedir）、附带 LGPLv3 文本并允许用户替换 Qt 库；不使用 GPL-only 的 Qt 模块。
- 本项目为非官方工具，与 Madlions（美加狮）无关联。

## 安全约定

- 所有写操作必须显式点击按钮；写入前读取当前值，写入后回读校验。
- 校准/还原属于高风险操作，界面均带二次确认；还原前自动保存 pre-restore 快照。
- 校准数据固件不可读取/备份，误操作只能重新校准（固件限制，非软件缺陷）。
- 同一时间只允许一个程序操作键盘（GUI 与 CLI 不要同时运行）。

## 已知限制

- 仅 Windows；基于固件 1.10（其它固件版本字段可能不同）。
- GUI 设备 I/O 在主线程同步执行，单次操作 0.3-2s（长操作期间界面无响应），后续版本迁移到工作线程。
- 校准数据固件不可读取/备份，误校准只能重新校准。
- 校准原始数据不可导出；恢复出厂（0xEE）/bootloader/固件刷写不做。
- 多配置档：本机型固件不支持设备侧多档，配置档以本地备份文件模拟。

## 发布前检查

- 确认 `git status` 不包含本地材料：`archive/`（官方 bundle、探针脚本）、`backups/`（设备备份）、`captures/`（抓包）、`*.bin`、`pre-cal-*.json`、`.cal-session.json`（.gitignore 已覆盖）。
- 确认 LICENSE / NOTICE / THIRD_PARTY_NOTICES.md / licenses/ 齐全。
- 运行 `python tests/run_tests.py` 与 `python -m app --selftest`。
- 二进制分发使用 PyInstaller --onedir，并保留可替换的 Qt/PySide6 库文件（LGPLv3 要求）。

