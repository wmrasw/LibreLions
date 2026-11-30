<p align="center">
  <img src="assets/app-icon.png" width="96" height="96" alt="LibreLions icon">
</p>

<h1 align="center">LibreLions</h1>

<p align="center">
  面向 MADLIONS NANO68 系列的 Windows 本地配置工具
</p>

<p align="center">
  <img alt="version" src="https://img.shields.io/badge/version-1.0.1-722ed1">
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4">
  <img alt="license" src="https://img.shields.io/badge/license-Apache--2.0-blue">
  <img alt="status" src="https://img.shields.io/badge/status-pre--release-orange">
  <img alt="CI" src="https://github.com/wmrasw/LibreLions/actions/workflows/ci.yml/badge.svg">
  <img alt="release workflow" src="https://github.com/wmrasw/LibreLions/actions/workflows/release.yml/badge.svg">
</p>

LibreLions 是一个**非官方、离线**的 NANO68 本地配置工具，使用 PySide6 + QML 构建，直接通过 Windows HID 与键盘通信。

不需要安装厂商网页驱动，不需要联网账号，也不会上传配置或日志。

> 本项目与美加狮（Madlions）无关联，不代表官方授权或背书，不提供固件刷写。

<p align="center"><strong>简体中文</strong> | <a href="README.en.md">English</a></p>

## 界面预览

| 设备首页 | 灯效配置 |
| --- | --- |
| <img src="docs/ui-devices.png" alt="设备首页"> | <img src="docs/ui-lighting.png" alt="灯效配置"> |

| 改键 | 本地配置 |
| --- | --- |
| <img src="docs/ui-remap.png" alt="改键"> | <img src="docs/ui-config.png" alt="本地配置"> |

## 功能

- **改键**：4 层改键，支持普通键、FN、媒体键、鼠标键、宏和高级键。
- **灯效**：主灯、箱灯、逐键 RGB，支持模式、亮度、速度、方向和颜色。
- **行程**：按下/抬起 RT、触发/重置死区、单键和批量设置。
- **性能**：轮询率、防抖、性能模式、轴体和断触优化。
- **高级键**：MT、DKS、TGL、RS、OKS、SOCD。
- **宏**：编辑、录制、保存、清除，可绑定到按键。
- **校准**：实时行程显示、开始校准、保存校准。
- **本地配置**：新建、保存当前、导入、导出、应用、重命名、删除。
- **恢复出厂**：带确认和自动备份。
- **键盘测试**：按键可视化与行程测试。
- **中英文界面**、明暗主题、离线运行。

## 支持设备

| 型号 | 状态 | 说明 |
| --- | --- | --- |
| NANO68 基础型号 | ✅ 已验证 | 固件 1.10，本机真实设备验证 |
| NANO68 Pro | 🧪 实验性 | PID 白名单内，无真机验证 |
| NANO68 Plus | 🧪 实验性 | PID 白名单内，无真机验证 |
| NANO68 Ultra / LL | ❌ 不支持 | 未列入支持范围 |

Pro/Plus 写入前请先备份完整配置。多设备支持为实验性，尚未做双设备真机验证。

## 与 OpenMAD 的区别

LibreLions 和 [OpenMAD](https://github.com/acciaw/OpenMAD) 是两个独立项目，不是重复实现同一个轮子：

- **目标设备不同**：OpenMAD 主要面向 MAD68 HE；LibreLions 面向 NANO68 基础型号（Pro/Plus 为实验性）。
- **控制器代系不同**：OpenMAD 面向 **DuckBread** 控制器系；LibreLions 面向 NANO68 的 **Arbiter** 控制器系（官方配置类 `_Nano68Profile extends Digital`，存档名 `arbiter-nano68-profile`，USB `373B:1064`）。两者协议和传输层不同。
- **架构不同**：OpenMAD 使用 Python 本地驱动 + 浏览器配置器；LibreLions 使用 PySide6/QML 原生 Windows 桌面界面。
- **验证范围不同**：LibreLions 的真机、配置、校准和崩溃恢复数据来自 NANO68；不复用 OpenMAD 代码，也不代表其立场。
- **选择建议**：MAD68 HE 用户优先查看 OpenMAD；NANO68 用户使用 LibreLions。

## 安装

### 安装包

发布后从 [Releases](https://github.com/wmrasw/LibreLions/releases) 下载：

```text
LibreLions-Setup-<version>.exe
```

- 支持简体中文和 English 安装界面；
- 支持“仅当前用户”和“所有用户”两种安装模式；
- 当前用户安装不需要管理员权限；
- 安装包当前未签名，Windows 可能提示“未知发布者”。

本机构建产物：

```text
build/installer/LibreLions-Setup-<version>.exe
```

### 便携版

```text
build/LibreLions-Portable-<version>.zip
```

解压即用。配置、日志和配置档保存在 `%LOCALAPPDATA%LibreLions`，因此它是免安装版，不是配置数据随身版。

### 从源码运行

需要 Windows 10/11 和 Python 3.10+：

```powershell
python -m pip install -r requirements.txt
python run_app.py
```

也可以双击 `install.bat` 安装依赖，再双击 `start.bat`。

## 下载

- 发布构建：[GitHub Releases](https://github.com/wmrasw/LibreLions/releases)
- 隐私政策：[PRIVACY.md](PRIVACY.md)

> 当前 `v1.0.1` 是**未签名稳定版**。Windows SmartScreen 可能提示未知发布者；请从 GitHub Releases 下载并核对 `SHA256SUMS.txt`，确认来源后再选择“更多信息 → 仍要运行”。

## 使用

### 图形界面

主界面包含：

```text
设备首页 / 改键 / 灯效 / 逐键 RGB / 行程 / 性能 / 高级键 / 宏 / 校准 / 配置 / 键盘测试
```

设置页提供界面语言、主题、关于、开源许可声明和本地数据清理。

### CLI

`n68.py` 只依赖 Python 标准库，适合快速检查和脚本化操作：

```powershell
python n68.py --help
python n68.py info
python n68.py dump --out backup.json
python n68.py map --layer 0
python n68.py keys
```

写操作默认是 dry-run，确认后加 `--apply`：

```powershell
python n68.py light --brightness 70 --apply
python n68.py remap 4 A --apply
python n68.py restore-all backup.json --apply --yes
```

> `restore-all` 是完整恢复；`restore` 只恢复 travel 块。CLI 是高级/辅助工具，完整功能以 GUI 为准。

## 配置与安全

- 写配置前建议先保存本地配置或执行 CLI dump；
- 校准数据固件不可读、不可备份，误校准只能重新校准；
- 恢复出厂会清空键盘配置，并可能影响校准；
- 使用前关闭官方网页驱动和其它 HID 工具；
- 同一把键盘同一时间只允许一个 LibreLions 进程操作；
- 日志只写本机，不上传、无遥测；
- 不提供固件刷写/bootloader 操作。

更多设备状态、基线指纹和真机验证记录见 [HANDOFF.md](docs/HANDOFF.md)。

## 构建与测试

```powershell
python tests/run_tests.py       # 450 checks
python tests/i18n_check.py      # 17 checks
python tests/visual_check.py    # 44 images / 14 pairs
python packaging/build_nuitka.py
python packaging/build_installer.py
```

构建产物：

```text
build/nuitka/LibreLions.dist/
build/LibreLions-Portable-<version>.zip
build/installer/LibreLions-Setup-<version>.exe
```

打包使用 Nuitka 4.4 + Inno Setup 6；构建工具说明见 [packaging/README.md](packaging/README.md)。

## 项目结构

| 目录 | 用途 |
| --- | --- |
| `app/` | Python backend、Qt 入口、QML 页面与组件 |
| `n68.py` | 独立 CLI / 协议驱动（仅标准库） |
| `tests/` | 离线检查、i18n、视觉检查 |
| `tools/` | 真机状态守卫与诊断工具 |
| `packaging/` | Nuitka/Inno Setup 构建与安装器文档 |
| `assets/` | 产品图、图标与来源说明 |
| `licenses/` | 第三方许可证全文 |
| `docs/` | 页面截图、CC BY 许可证、多设备说明 |

## 参与开发

开发前请阅读 [AGENTS.md](AGENTS.md)，其中包含构建/测试、真机安全、架构约束和发布规则。

项目结构、数据流和实现细节见 [PROJECT.md](docs/PROJECT.md)；当前审计与限制见 [AUDIT.md](docs/AUDIT.md)。

## 许可证

- 代码：[Apache License 2.0](LICENSE)
- 文档与截图：[CC BY 4.0](docs/LICENSE-CC-BY-4.0.txt)
- 第三方组件：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- 图片与图标来源：[assets/README.md](assets/README.md)

PySide6 / Qt 采用 LGPL-3.0 动态链接；PyHuskarUI 为 Apache-2.0；HuskarUI 为 MIT；loguru 为 MIT；colorama 为 BSD-3-Clause；win32-setctime 为 MIT。

## 状态

- 当前版本：**v1.0.1**（正式稳定版；v1.0.0 为 unsigned preview；更早的 1.116.x 为内部开发快照）
- 单项真机：NANO68 基础型号已验证
- 测试：**450 PASS** / i18n **17 PASS** / visual **44 图 14 对 PASS**
- 安装包：Nuitka + Inno Setup 已验证（中文/English）
- 干净环境：Windows 10 22H2 VMware VM 安装/启动/卸载正常（未进行直通键盘测试）
- CI：`main` push / PR 跑代码检查、离线测试和 i18n/visual
- CD：仅 `v*` tag 触发，构建安装包并创建 Release
- `v1.0.1` 为正式稳定版（未签名）；`v1.0.0` 保留为 unsigned preview

## 相关文档

- [HANDOFF.md](docs/HANDOFF.md) — 当前设备状态、真机验证、安全警告
- [PROJECT.md](docs/PROJECT.md) — 架构、目录与实现细节
- [AUDIT.md](docs/AUDIT.md) — 当前审计与已知限制
- [CHANGELOG.md](CHANGELOG.md) — 版本变更记录
- [PRIVACY.md](PRIVACY.md) — 隐私政策
- [ROADMAP.md](docs/ROADMAP.md) — 后续路线
- [REPORT.md](docs/REPORT.md) — 协议逆向记录
- [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md) — 多设备/HAL 设计（实验性）
- [packaging/README.md](packaging/README.md) — 构建与安装包说明
- [AGENTS.md](AGENTS.md) — 给开发代理的项目约定