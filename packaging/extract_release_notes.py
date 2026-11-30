#!/usr/bin/env python3
"""Extract the release-notes body for one CHANGELOG.md version.

Usage:
    python packaging/extract_release_notes.py 1.0.0
    python packaging/extract_release_notes.py Unreleased

The output is the Markdown body after the matching "## [version]" heading,
up to the next version heading.  It is suitable for a GitHub Release body.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys


ROOT = pathlib.Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
HEADING = re.compile(r"^## \[([^\]]+)\](?:\s+-\s+.*)?$", re.MULTILINE)


def extract(version: str, text: str) -> str:
    wanted = version.strip().lstrip("vV")
    matches = list(HEADING.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() != wanted.lower():
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        return text[start:end].strip()
    raise SystemExit(f"version section not found in {CHANGELOG}: {version}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="version without leading v, or Unreleased")
    args = parser.parse_args()
    try:
        text = CHANGELOG.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cannot read {CHANGELOG}: {exc}", file=sys.stderr)
        return 1
    print(extract(args.version, text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
