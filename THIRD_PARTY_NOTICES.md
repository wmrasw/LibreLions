# 第三方组件与许可证声明（Third-Party Notices）

LibreLions 代码以 **Apache License 2.0** 发布（见 `LICENSE`）。
文档（`README.md`、`REPORT.md`、`PROJECT.md`、`docs/`）以 **CC BY 4.0** 发布（见 `docs/LICENSE-CC-BY-4.0.txt`）。

本项目为**非官方**第三方工具，与美加狮（Madlions）无关联，未分发其固件或官方网页驱动代码。

应用内「软件设置 → 关于 LibreLions → 开源许可声明」窗口会完整展示以下**运行时**第三方项目的许可证文本，文本直接读取本仓库 `LICENSE`、`licenses/` 与 `docs/` 下的文件，离线可用，与本文列出的文件一一对应。构建/打包工具单列于第 9 节，不属于应用运行时依赖，因此不在应用内许可窗口展示。

---

## 1. PySide6 / Qt for Python — LGPL-3.0

- 包：`PySide6-Essentials`、`shiboken6`
- 许可证：PySide6 / shiboken6 自身提供三种开源许可选项（另有 Qt 商业许可）：
  - GNU Lesser General Public License v3.0（LGPL-3.0-only）
  - GNU General Public License v2.0（GPL-2.0-only）
  - GNU General Public License v3.0（GPL-3.0-only）

  **本项目选择 LGPL-3.0**，Qt 库也按 LGPL-3.0 使用。随附许可证全文：`licenses/LGPL-3.0.txt`、`licenses/GPL-3.0.txt`、`licenses/GPL-2.0.txt`。
- 使用的 Qt 模块：QtCore、QtGui、QtQml、QtQuick、QtQuickControls2、QtQuickTemplates2、QtQuickLayouts、QtSvg（均为 LGPLv3）
- 未使用 GPL-only 模块（如 QtCharts、QtDataVisualization、QtWebEngine），未静态链接 Qt。

**合规要点（二进制分发时）**：

1. 以动态链接方式使用 PySide6/Qt（本项目在三选一许可中选择 LGPL-3.0），保持库文件（.pyd/.dll）为独立、可替换文件；用户可以用接口兼容的修改版本替换；
2. 分发包中附带 `LICENSE`、LGPLv3（及所引用的 GPLv3）许可证文本、本声明文件（`THIRD_PARTY_NOTICES.md`）与 `licenses/` 目录；
3. 使用可替换库文件的目录布局（例如 PyInstaller `--onedir`），不要用隐藏 Qt 库的单文件（onefile）打包；
4. 应用内需有醒目声明：本软件使用 Qt / PySide6，库及其使用受 LGPL-3.0 约束，并给出许可证与源码获取方式。当前在「软件设置 → 关于 LibreLions」（关于卡与「开源许可声明」窗口）中展示，含：
   - PySide6 / Qt for Python 及所使用的 Qt 库的版权归各自的著作权人所有（详见其源码文件头部声明）；
   - LGPL-3.0 与 GPL-3.0 全文；
   - Qt 许可说明与源码获取链接：<https://www.qt.io/qt-licensing>、<https://code.qt.io/>；
5. 不要添加限制用户修改/替换 Qt/PySide6 库或反向调试这些修改的条款；若要静态链接 Qt，必须同时提供目标文件等安装信息，或改用 Qt 商业许可。

Qt 许可说明：<https://www.qt.io/qt-licensing>

## 2. PyHuskarUI — Apache-2.0

- 包：`pyhuskarui`（<https://github.com/mengps/PyHuskarUI>）
- 许可证：Apache License 2.0（`licenses/PyHuskarUI-Apache-2.0.txt`）

## 3. HuskarUI QML 组件 — MIT

- <https://github.com/mengps/HuskarUI>
- 许可证：MIT（`licenses/HuskarUI-MIT.txt`）

## 4. loguru — MIT

- <https://github.com/Delgan/loguru>
- 许可证：MIT（`licenses/loguru-MIT.txt`）

## 5. colorama — BSD-3-Clause

- 包：`colorama`（<https://github.com/tartley/colorama>）
- 许可证：BSD 3-Clause "New" or "Revised" License（`licenses/colorama-BSD-3-Clause.txt`）
- 用途：终端彩色输出（仅 Windows 平台的间接依赖）。

## 6. win32-setctime — MIT

- <https://pypi.org/project/win32-setctime/>
- 许可证：MIT（`licenses/win32-setctime-MIT.txt`）

## 7. Python 标准库 — PSF License

- <https://docs.python.org/3/license.html>
- 许可证：Python Software Foundation License（`licenses/Python-PSF-LICENSE.txt`）

## 8. 字体

- 界面使用系统字体（Microsoft YaHei UI / Segoe UI），未捆绑字体文件。

## 9. 构建/打包工具（不属于运行时依赖，不在应用内许可窗口展示）

### Nuitka — AGPL-3.0 + Runtime Library Exception 1.0

- 版本：`4.4`（本机构建环境）
- 用途：把 LibreLions Python/QML 程序编译为 Windows standalone 可执行文件
- 许可证：GNU Affero General Public License v3，附 **Nuitka Runtime Library Exception 1.0**
- 许可证全文：`licenses/Nuitka-AGPL-3.0.txt`
- Runtime Exception 全文：`licenses/Nuitka-Runtime-Exception.txt`
- NOTICE：`licenses/Nuitka-NOTICE.txt`
- 项目主页：<https://nuitka.net/>
- 说明：Nuitka Runtime Library Exception 允许把 Nuitka 编译产生的 Target Code 按使用者选择的条款分发；LibreLions 仍按 Apache-2.0 发布，不因使用 Nuitka 而变成 AGPL。便携包只包含编译产物，不包含 Nuitka 编译器本身。

### Inno Setup — Inno Setup License

- 版本：`6.7.3`（本机构建环境）
- 用途：生成 Windows 安装包/卸载器
- 许可证：Inno Setup License（自由使用、修改和再分发；保留版权声明与网站地址）
- 许可证全文：`licenses/Inno-Setup-License.txt`
- 项目主页：<https://jrsoftware.org/>
- 说明：Inno Setup 只作为构建/安装工具使用，不是 LibreLions 的运行时依赖；本机安装包不包含 Inno Setup 编译器本身。
- 安装界面简体中文翻译：`packaging/ChineseSimplified.isl`，维护者 Zhenghan Yang (Kira)，来源 <https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation>；仅构建时使用。

## 10. 项目图像资源

- `assets/nano68-product.png`
  - 来源：ChatGPT 生成，由项目所有者提供给 LibreLions；
  - 无第三方版权声明，不属于厂商官方产品图，也不代表官方授权/背书；
  - 用途：首页设备卡片的产品示意图，随源码和打包产物分发。

