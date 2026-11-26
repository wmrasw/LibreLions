# 第三方组件与许可证声明（Third-Party Notices）

LibreLions 代码以 **Apache License 2.0** 发布（见 `LICENSE`）。
文档（`README.md`、`REPORT.md`、`PROJECT.md`、`docs/`）以 **CC BY 4.0** 发布（见 `docs/LICENSE-CC-BY-4.0.txt`）。

本项目为**非官方**第三方工具，与美加狮（Madlions）无关联，未分发其固件或官方网页驱动代码。

---

## 1. PySide6 / Qt for Python — LGPL-3.0

- 包：`PySide6-Essentials`、`shiboken6`
- 许可证：GNU Lesser General Public License v3.0（`licenses/LGPL-3.0.txt`，并参考 `licenses/GPL-3.0.txt`）
- 使用的 Qt 模块：QtCore、QtGui、QtQml、QtQuick、QtQuickControls2、QtQuickTemplates2、QtQuickLayouts、QtSvg（均为 LGPLv3）
- 未使用 GPL-only 模块（如 QtCharts、QtDataVisualization、QtWebEngine），未静态链接 Qt。

**合规要点（二进制分发时）**：

1. 以动态链接方式使用 PySide6/Qt，保持库文件可替换；
2. 分发包中附带 LGPLv3（及所引用的 GPLv3）许可证文本与本节声明；
3. 使用可替换库文件的目录布局（例如 PyInstaller `--onedir`），不要用隐藏 Qt 库的单文件打包；
4. 提供重新链接/替换 Qt 库所需的信息（本项目源码与构建脚本即为等效信息）；
5. 若要静态链接 Qt，必须同时提供目标文件等安装信息，或改用 Qt 商业许可。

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

## 5. win32-setctime — MIT

- <https://pypi.org/project/win32-setctime/>

## 6. Python 标准库 — PSF License

- <https://docs.python.org/3/license.html>

## 7. 字体

- 界面使用系统字体（Microsoft YaHei UI / Segoe UI），未捆绑字体文件。

