#!/usr/bin/env python3
"""LibreLions English i18n completeness checks (no device access).

Run:  python tests/i18n_check.py
"""
import glob
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# 隔离用户设置：i18n 在 import 时读取 LOCALAPPDATA，必须在这之前替换。
TMP = tempfile.mkdtemp(prefix="librelions-i18n-")
os.environ["LOCALAPPDATA"] = TMP
os.makedirs(os.path.join(TMP, "LibreLions"), exist_ok=True)
with open(os.path.join(TMP, "LibreLions", "ui-settings.json"), "w", encoding="utf-8") as fh:
    json.dump({"uiLanguage": "en_US"}, fh)

import app.i18n as i18n  # noqa: E402
from app.i18n import T, current_language  # noqa: E402

FAILS = []
CJK = re.compile(r"[\u4e00-\u9fff]")


def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    if not cond:
        FAILS.append(name)


check("isolated uiLanguage=en_US loaded", i18n.load_ui_language() == "en_US")
check("current language en_US", current_language() == "en_US")
check("qm loads", i18n.find_translation_file("en_US") is not None)
from PySide6.QtCore import QTranslator  # noqa: E402
_q = QTranslator()
check("QTranslator loads qm", _q.load(i18n.find_translation_file("en_US")))

check("T backend message", T("设备未连接") == "Device not connected")
check("T format message", T("已保存配置：%s") == "Profile saved: %s")
check("T group", T("字母") == "Letters" and T("普通层") == "Base layer")
check("T dynamic n68 label", T("侧灯亮度+") == "Side brightness +")

from app.backend import _key_options, _short_label  # noqa: E402

_opts = _key_options()
_bad = [o for o in _opts
        if CJK.search(str(o.get("label", "")) + str(o.get("short", "")) + str(o.get("group", "")))]
check("backend key options fully English", len(_opts) > 100 and not _bad)
check("backend dynamic labels English",
      not any(CJK.search(_short_label(x)) for x in
              ("fn:侧灯亮度+", "fn:灯效模式循环", "fn:长按恢复出厂", "media:play_pause", "mouse:left")))

# TS completeness
TS = os.path.join(ROOT, "app", "translations", "librelions_en_US.ts")
tree = ET.parse(TS)
root = tree.getroot()
messages = []
unfinished = 0
cjk_values = []
for ctx in root.findall("context"):
    cname = ctx.findtext("name") or ""
    for msg in ctx.findall("message"):
        src = msg.findtext("source") or ""
        tr_el = msg.find("translation")
        text = tr_el.text if tr_el is not None else ""
        if tr_el is not None and tr_el.get("type") == "unfinished":
            unfinished += 1
        if not (text or "").strip():
            unfinished += 1
        if text and CJK.search(text):
            cjk_values.append((cname, src, text))
        messages.append((cname, src, text))
check("TS has >= 750 messages", len(messages) >= 750)
check("TS has no unfinished/empty translations", unfinished == 0)
check("TS translations contain no CJK", not cjk_values)
by_src = {}
for c, s, t in messages:
    by_src.setdefault(s, set()).add(t)
GROUP = {"字母": "Letters", "数字": "Numbers", "功能": "Function", "功能键": "Function keys",
         "修饰键": "Modifier keys", "系统": "System", "宏": "Macros", "灯效": "Lighting",
         "扩展": "Extended", "普通层": "Base layer"}
bad_group = [s for s, t in GROUP.items() if by_src.get(s) != {t}]
check("cross-context group translations consistent", not bad_group)

# QML: every CJK literal outside comments/templates is wrapped in qsTr.
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
unwrapped = []
for path in glob.glob(os.path.join(ROOT, "app", "qml", "**", "*.qml"), recursive=True):
    src = open(path, encoding="utf-8").read()
    i = 0
    while i < len(src):
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = len(src) if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = len(src) if j < 0 else j + 2
            continue
        c = src[i]
        if c in ('"', "'"):
            j = i + 1
            esc = False
            while j < len(src):
                ch = src[j]
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == c:
                    break
                j += 1
            raw = src[i + 1:j]
            if CJK_RE.search(raw):
                prefix = src[max(0, i - 40):i]
                if not re.search(r"qsTr\s*\(\s*$", prefix):
                    unwrapped.append("%s:%d" % (os.path.relpath(path, ROOT), src.count("\n", 0, i) + 1))
            i = j + 1
            continue
        i += 1
check("QML CJK literals all wrapped in qsTr", not unwrapped)
if unwrapped:
    print("  unwrapped:", unwrapped[:10])

# Same-language selection must be a true no-op; switching language must not
# touch unrelated appearance settings (v1.110.3 regression).
_settings_file = os.path.join(TMP, "LibreLions", "ui-settings.json")
with open(_settings_file, encoding="utf-8") as _fh:
    _before_same = _fh.read()
_same_result = i18n.I18n().setLanguage("en_US")
with open(_settings_file, encoding="utf-8") as _fh:
    _after_same = _fh.read()
check("same language selection is a no-op",
      _same_result.get("changed") is False and _before_same == _after_same)

with open(_settings_file, "r+", encoding="utf-8") as _fh:
    _data = json.load(_fh)
    _data["accentMode"] = "default"
    _fh.seek(0)
    _fh.truncate()
    json.dump(_data, _fh)
_switch_result = i18n.I18n().setLanguage("zh_CN")
with open(_settings_file, encoding="utf-8") as _fh:
    _after_switch = json.load(_fh)
check("language switch preserves accent mode",
      _switch_result.get("changed") is True and _after_switch.get("accentMode") == "default")

print()
if FAILS:
    print("%d i18n check(s) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("all i18n checks passed")