#!/usr/bin/env python3
"""LibreLions Qt 翻译提取 / 编译脚本（只依赖 PySide6 自带的 lupdate/lrelease 与标准库）。

用法（在仓库根目录或任意目录执行均可）：
    python tools/build_i18n.py            # 提取 app 源字符串到 .ts，再编译出 .qm
    python tools/build_i18n.py --extract  # 只运行 lupdate 生成/更新 .ts
    python tools/build_i18n.py --compile  # 只把现有 .ts 编译为 .qm（不重新提取）

提取范围：
  * app/qml/**/*.qml 中所有 qsTr() 源字符串（lupdate 原生支持）；
  * app/**/*.py 中直接调用的 QCoreApplication.translate(...)（lupdate 原生支持）；
  * app/**/*.py 中自定义 helper T("...") 的字符串字面量：lupdate 不认识 T()，
    本脚本用 ast 解析后合并进 Backend 上下文，并用 extracomment 标记区分；
    已有翻译在每次重新提取时保留。

产物：app/translations/librelions_en_US.ts 与 librelions_en_US.qm。
翻译内容由后续任务填充；本脚本不使用第三方库（PySide6 工具链除外）。
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
QML_DIR = APP_DIR / "qml"
TRANSLATIONS_DIR = APP_DIR / "translations"
TS_PATH = TRANSLATIONS_DIR / "librelions_en_US.ts"
QM_PATH = TRANSLATIONS_DIR / "librelions_en_US.qm"

# 与 app/i18n.py 中 T_CONTEXT 保持一致；运行时从 i18n.py 读取以便同步修改。
DEFAULT_T_CONTEXT = "Backend"
# T() 合并条目的标记；--extract 前先按它捕获既有翻译，lupdate 之后再合并回来。
T_MARKER = "LibreLions T() auto-extracted by tools/build_i18n.py"

# lupdate 原生的 Python 翻译调用（命中这些模式的文件才交给 lupdate 扫描）。
_NATIVE_PY_TRANS_RE = re.compile(r"QCoreApplication\s*\.\s*translate\s*\(|\.\s*tr\s*\(")


def _tool_path(name: str) -> str:
    """定位 PySide6 命令行工具（PATH / Scripts 目录）。"""
    candidates = [shutil.which(name), shutil.which(name + ".exe")]
    scripts_dir = Path(sys.executable).resolve().parent / "Scripts"
    for suffix in (".exe", ""):
        candidates.append(str(scripts_dir / (name + suffix)))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    raise SystemExit(
        "找不到 %s；请先 pip install PySide6-Essentials（或 PySide6）并确认 Scripts 目录在 PATH 中"
        % name
    )


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _qml_files() -> list[Path]:
    """app/qml 下全部 .qml（排序保证 lupdate 输入稳定）。"""
    return sorted(QML_DIR.rglob("*.qml"))


def _python_files() -> list[Path]:
    """app 下全部 .py（跳过 __pycache__）。"""
    files = []
    for path in sorted(APP_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        files.append(path)
    return files


def _t_literals(path: Path) -> list[tuple[str, int, str]]:
    """用 ast 提取一个 Python 文件里 T("字面量") 的 (文件, 行号, 字符串)。"""
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return []
    if "T(" not in source:
        return []
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        print("跳过无法解析的 Python 文件 %s：%s" % (_rel(path), exc), file=sys.stderr)
        return []
    found: list[tuple[str, int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Name) and func.id == "T"):
            continue
        if not node.args:
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value:
            found.append((_rel(path), node.lineno, arg.value))
    return found


def _scan_python() -> tuple[list[Path], list[tuple[str, int, str]]]:
    """返回 (需要交给 lupdate 的 py 文件, T() 字面量列表)。"""
    native_files: list[Path] = []
    literals: list[tuple[str, int, str]] = []
    seen: set[str] = set()
    for path in _python_files():
        try:
            source = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if _NATIVE_PY_TRANS_RE.search(source):
            native_files.append(path)
        for filename, lineno, text in _t_literals(path):
            if text in seen:
                continue
            seen.add(text)
            literals.append((filename, lineno, text))
    return native_files, literals


def _t_context() -> str:
    """从 app/i18n.py 读取 T_CONTEXT，保持与运行时一致。"""
    i18n_path = APP_DIR / "i18n.py"
    try:
        text = i18n_path.read_text(encoding="utf-8")
    except OSError:
        return DEFAULT_T_CONTEXT
    match = re.search(r'^T_CONTEXT\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else DEFAULT_T_CONTEXT


def _load_ts() -> ET.ElementTree | None:
    if not TS_PATH.is_file():
        return None
    try:
        return ET.parse(str(TS_PATH))
    except ET.ParseError as exc:
        print("警告：现有 .ts 解析失败（将被覆盖）：%s" % exc, file=sys.stderr)
        return None


def _find_context(root: ET.Element, context: str) -> ET.Element | None:
    for ctx in root.findall("context"):
        name = ctx.find("name")
        if name is not None and (name.text or "") == context:
            return ctx
    return None


def _capture_t_messages(context: str) -> dict[str, dict]:
    """提取前保存 T() 条目的既有翻译，避免 lupdate 删除未知来源条目时丢翻译。"""
    tree = _load_ts()
    if tree is None:
        return {}
    ctx = _find_context(tree.getroot(), context)
    if ctx is None:
        return {}
    captured: dict[str, dict] = {}
    for message in ctx.findall("message"):
        extra = message.find("extracomment")
        if extra is None or (extra.text or "") != T_MARKER:
            continue
        source = message.find("source")
        if source is None or not source.text:
            continue
        translation = message.find("translation")
        captured[source.text] = {
            "text": (translation.text or "") if translation is not None else "",
            "type": translation.get("type") if translation is not None else None,
        }
    return captured


def _sort_contexts(root: ET.Element) -> None:
    contexts = root.findall("context")
    if not contexts:
        return
    ordered = sorted(contexts, key=lambda ctx: (ctx.findtext("name") or ""))
    for ctx in contexts:
        root.remove(ctx)
    for ctx in ordered:
        root.append(ctx)


def _write_ts(tree: ET.ElementTree) -> None:
    """写回 .ts：保留 Qt 期望的 XML 声明与 <!DOCTYPE TS>，缩进稳定。"""
    root = tree.getroot()
    _sort_contexts(root)
    ET.indent(tree, space="    ")
    raw = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    decl_end = raw.find("?>")
    body = raw[decl_end + 2:].lstrip("\n") if decl_end >= 0 else raw
    content = '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n' + body
    if not content.endswith("\n"):
        content += "\n"
    TRANSLATIONS_DIR.mkdir(parents=True, exist_ok=True)
    TS_PATH.write_text(content, encoding="utf-8", newline="\n")


def _merge_t_messages(literals: list[tuple[str, int, str]], context: str,
                      captured: dict[str, dict]) -> int:
    """把 T() 字面量合并进 .ts 的 Backend 上下文（保留既有翻译），返回新增条数。"""
    tree = _load_ts()
    if tree is None:
        tree = ET.ElementTree(ET.Element("TS", {"version": "2.1"}))
    root = tree.getroot()
    ctx = _find_context(root, context)
    if ctx is None:
        ctx = ET.SubElement(root, "context")
        ET.SubElement(ctx, "name").text = context
    # lupdate 正常会删掉它不认识的条目，这里兜底清理上一次残留的 T() 条目。
    for message in list(ctx.findall("message")):
        extra = message.find("extracomment")
        if extra is not None and (extra.text or "") == T_MARKER:
            ctx.remove(message)
    existing: set[str] = set()
    for message in ctx.findall("message"):
        source = message.find("source")
        if source is not None and source.text:
            existing.add(source.text)
    added = 0
    for filename, lineno, text in literals:
        if text in existing:
            continue
        message = ET.SubElement(ctx, "message")
        ET.SubElement(message, "location", {"filename": filename, "line": str(lineno)})
        ET.SubElement(message, "source").text = text
        ET.SubElement(message, "extracomment").text = T_MARKER
        translation = ET.SubElement(message, "translation")
        saved = captured.get(text)
        if saved and saved.get("text"):
            # 保留既有翻译：非空译文默认已完成的（无 type 属性）不能重新标成
            # unfinished，否则 lrelease 会把它当未翻译丢弃。
            translation.text = saved["text"]
            saved_type = saved.get("type")
            if saved_type in ("vanished", "obsolete"):
                translation.set("type", "unfinished")
            elif saved_type:
                translation.set("type", saved_type)
        else:
            translation.set("type", "unfinished")
        existing.add(text)
        added += 1
    _write_ts(tree)
    return added


def _run(cmd: list[str], tool: str) -> str:
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise SystemExit("%s 失败（退出码 %d）：\n%s" % (tool, proc.returncode, output.strip()))
    if output.strip():
        print(output.strip())
    return output


def extract() -> None:
    """运行 lupdate 更新 .ts，并合并 T() 字面量。"""
    qml_files = _qml_files()
    native_files, literals = _scan_python()
    if not qml_files and not native_files:
        raise SystemExit("没有找到任何可提取的 qsTr()/translate() 源文件")
    TRANSLATIONS_DIR.mkdir(parents=True, exist_ok=True)
    context = _t_context()
    captured = _capture_t_messages(context)
    lupdate = _tool_path("pyside6-lupdate")
    sources = [str(path) for path in qml_files + native_files]
    cmd = [lupdate, *sources, "-ts", str(TS_PATH), "-no-obsolete", "-locations", "relative"]
    print("lupdate：%d 个 QML 文件，%d 个 Python 文件" % (len(qml_files), len(native_files)))
    _run(cmd, "pyside6-lupdate")
    added = _merge_t_messages(literals, context, captured)
    print("T() 字面量：%d 条（新增 %d 条），上下文 %s -> %s"
          % (len(literals), added, context, _rel(TS_PATH)))


def compile_qm() -> None:
    """运行 lrelease 把 .ts 编译为 .qm。"""
    if not TS_PATH.is_file():
        raise SystemExit("找不到 %s，请先运行 python tools/build_i18n.py --extract" % _rel(TS_PATH))
    lrelease = _tool_path("pyside6-lrelease")
    _run([lrelease, str(TS_PATH), "-qm", str(QM_PATH)], "pyside6-lrelease")
    if not QM_PATH.is_file():
        raise SystemExit("lrelease 未生成 %s" % _rel(QM_PATH))
    print("已生成 %s（%d 字节）" % (_rel(QM_PATH), QM_PATH.stat().st_size))


def main() -> int:
    parser = argparse.ArgumentParser(description="LibreLions Qt 翻译提取/编译")
    parser.add_argument("--extract", action="store_true", help="只运行 lupdate 生成/更新 .ts")
    parser.add_argument("--compile", action="store_true", help="只把现有 .ts 编译为 .qm")
    args = parser.parse_args()
    if args.extract and args.compile:
        parser.error("--extract 与 --compile 不能同时使用（默认两者都执行）")
    if args.extract:
        extract()
        return 0
    if args.compile:
        compile_qm()
        return 0
    extract()
    compile_qm()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
