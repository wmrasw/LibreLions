"""LibreLions screenshot visual check (standalone, not part of run_tests.py).

Reads docs/ui-*.png and verifies that the committed screenshots are real,
non-blank captures: sensible dimensions, enough luminance variance and
non-background pixels, matching light/dark pairs with a clear theme
difference, and the settings/about/license pages present in both themes.

Run:  python tests/visual_check.py
Exit code 0 = PASS, 1 = at least one FAIL.
"""
from __future__ import annotations

import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")

# --shots 生成的 11 个普通页面 + 3 个设置/关于/许可覆盖层页面。
SHOT_KEYS = ["devices", "lighting", "perkey", "remap", "keys", "performance",
             "advanced", "macro", "calibration", "config", "test"]
EXTRA_KEYS = ["settings", "settings-about", "license"]
REQUIRED_KEYS = SHOT_KEYS + EXTRA_KEYS

# 采样宽度：整页缩放后逐像素统计（160px 宽对 68 键布局足够敏感，且跑得很快）。
SAMPLE_WIDTH = 160
DIM_MIN_W, DIM_MAX_W = 1000, 5000
DIM_MIN_H, DIM_MAX_H = 700, 4000
ASPECT_MIN, ASPECT_MAX = 0.40, 2.20
MIN_LUMA_STD = 4.0          # 纯色/近纯色画面方差接近 0
MIN_NONBLANK_RATIO = 0.012  # 与主背景色明显不同的像素占比下限
PAIR_MIN_MEAN_DELTA = 40.0  # 亮色页平均亮度应显著高于暗色页
PAIR_MIN_DIFF_RATIO = 0.35  # 同页亮/暗逐像素差异比例下限
LUMA_DIFF_THRESHOLD = 20.0

FAILS = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (("  " + detail) if detail else ""))
    if not cond:
        FAILS.append(name)


def _sample_image(path):
    """Return per-image statistics or (None, reason)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    img = QImage(path)
    if img.isNull():
        return None, "cannot load PNG"
    width, height = img.width(), img.height()
    thumb = img.scaledToWidth(SAMPLE_WIDTH, Qt.SmoothTransformation)
    if thumb.isNull():
        return None, "cannot scale PNG"
    counts = {}
    lums = []
    for y in range(thumb.height()):
        for x in range(thumb.width()):
            color = thumb.pixelColor(x, y)
            r, g, b = color.red(), color.green(), color.blue()
            lums.append(0.299 * r + 0.587 * g + 0.114 * b)
            key = (round(r / 16), round(g / 16), round(b / 16))
            counts[key] = counts.get(key, 0) + 1
    total = len(lums)
    dominant = max(counts.values()) / total
    return {
        "path": path,
        "width": width,
        "height": height,
        "mean": statistics.fmean(lums),
        "std": statistics.pstdev(lums),
        "dominant": dominant,
        "nonblank": 1.0 - dominant,
        "lums": lums,
        "thumb_size": (thumb.width(), thumb.height()),
    }, ""


def _format_stats(stats) -> str:
    return ("%dx%d mean=%.1f std=%.1f nonblank=%.3f"
            % (stats["width"], stats["height"], stats["mean"],
               stats["std"], stats["nonblank"]))


def _page_key(filename: str):
    """ui-<key>[-dark].png -> (key, is_dark) or (None, False)."""
    if not (filename.startswith("ui-") and filename.endswith(".png")):
        return None, False
    stem = filename[len("ui-"):-len(".png")]
    if stem.endswith("-dark"):
        return stem[:-len("-dark")], True
    return stem, False


def main() -> int:
    print("LibreLions visual screenshot check")
    print("docs dir:", DOCS)
    if not os.path.isdir(DOCS):
        print("FAIL  docs directory missing:", DOCS)
        return 1
    try:
        from PySide6.QtGui import QImage  # noqa: F401 - imported to fail fast with a clear message
    except ImportError:
        print("FAIL  PySide6 is required to read PNG screenshots")
        return 1

    files = sorted(name for name in os.listdir(DOCS)
                   if name.startswith("ui-") and name.endswith(".png"))
    if not files:
        print("FAIL  no docs/ui-*.png screenshots found")
        return 1

    stats = {}
    for name in files:
        path = os.path.join(DOCS, name)
        data, reason = _sample_image(path)
        if data is None:
            check("image load %s" % name, False, reason)
            continue
        stats[name] = data
        size_ok = (DIM_MIN_W <= data["width"] <= DIM_MAX_W
                   and DIM_MIN_H <= data["height"] <= DIM_MAX_H)
        ratio = data["width"] / data["height"] if data["height"] else 0
        ratio_ok = ASPECT_MIN <= ratio <= ASPECT_MAX
        content_ok = (data["std"] >= MIN_LUMA_STD
                      and data["nonblank"] >= MIN_NONBLANK_RATIO)
        check("image %s" % name,
              size_ok and ratio_ok and content_ok,
              _format_stats(data) + (" size/ratio" if not (size_ok and ratio_ok) else "")
              + (" blank" if not content_ok else ""))

    # ---- light/dark pairs: same page must differ clearly ----
    pair_fail = 0
    pair_count = 0
    for key in REQUIRED_KEYS:
        light_name = "ui-%s.png" % key
        dark_name = "ui-%s-dark.png" % key
        if light_name not in stats or dark_name not in stats:
            continue
        pair_count += 1
        light, dark = stats[light_name], stats[dark_name]
        if light["thumb_size"] != dark["thumb_size"]:
            check("pair %s light/dark sampled size" % key, False,
                  "%s vs %s" % (light["thumb_size"], dark["thumb_size"]))
            pair_fail += 1
            continue
        mean_delta = light["mean"] - dark["mean"]
        diff_ratio = (sum(1 for a, b in zip(light["lums"], dark["lums"])
                          if abs(a - b) >= LUMA_DIFF_THRESHOLD) / len(light["lums"]))
        ok = mean_delta >= PAIR_MIN_MEAN_DELTA and diff_ratio >= PAIR_MIN_DIFF_RATIO
        if not ok:
            pair_fail += 1
        check("pair %s light/dark difference" % key, ok,
              "light_mean=%.1f dark_mean=%.1f delta=%.1f diff=%.3f"
              % (light["mean"], dark["mean"], mean_delta, diff_ratio))
    check("light/dark pairs found", pair_count == len(REQUIRED_KEYS),
          "%d/%d pairs" % (pair_count, len(REQUIRED_KEYS)))

    # ---- required settings / about / license pages exist in both themes ----
    missing = []
    for key in EXTRA_KEYS:
        for name in ("ui-%s.png" % key, "ui-%s-dark.png" % key):
            if name not in stats:
                missing.append(name)
    check("settings/about/license shots present", not missing,
          "missing: " + ", ".join(missing) if missing else
          "%d files" % (2 * len(EXTRA_KEYS)))

    # ---- the pre-existing home page screenshot is still shipped ----
    check("ui-main.png present", "ui-main.png" in stats)

    print()
    print("SUMMARY  images=%d  pairs=%d  required_extras=%d  failed=%d"
          % (len(stats), pair_count, 2 * len(EXTRA_KEYS), len(FAILS)))
    if FAILS:
        print("FAIL: %d visual check(s) failed: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("PASS: all visual checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
