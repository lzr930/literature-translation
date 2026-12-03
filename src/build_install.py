#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild skills/ — the installable copy the platform mounts at /skills/weekly-skill.

The copy is generated, never hand-edited: whatever lands in skills/ is exactly what
the root bundle ships. src/format_check.py then measures this directory against the
platform packaging limits, so the measured package and the installed package cannot
drift apart.

Stdlib only. Exit 0 on success.
"""

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "skills")

# Everything the Skill needs at run time, and nothing else: no dist/, no schemas/,
# no trace/, no build scripts. Keeping this list explicit is the point — a reviewer
# can see exactly what gets installed.
INCLUDE_FILES = ["SKILL.md", "README.md", "CHANGELOG.md", "GITHUB_URL.txt"]
INCLUDE_DIRS = ["references", "scripts", "assets", "examples", "tests"]
SKIP = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIX = (".pyc", ".pyo")
# The weekly-skill resource validator accepts text resources only: table files such as
# .tsv/.csv come back as "unsupported Skill resource". Runtime deliverables are written
# to /app/output independently, so the install copy ships the JSON/JSONL form instead.
INSTALL_SKIP_SUFFIX = (".tsv", ".csv", ".xlsx", ".xls", ".png", ".jpg", ".pdf")


def copy_tree(rel_dir):
    src_root = os.path.join(ROOT, rel_dir)
    dst_root = os.path.join(INSTALL, rel_dir)
    count = 0
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        rel = os.path.relpath(dirpath, src_root)
        target = dst_root if rel == "." else os.path.join(dst_root, rel)
        os.makedirs(target, exist_ok=True)
        for name in sorted(filenames):
            if name.endswith(SKIP_SUFFIX) or name.endswith(INSTALL_SKIP_SUFFIX):
                continue
            shutil.copy2(os.path.join(dirpath, name), os.path.join(target, name))
            count += 1
    return count


def main():
    if os.path.isdir(INSTALL):
        shutil.rmtree(INSTALL)
    os.makedirs(INSTALL)

    count = 0
    missing = []
    for name in INCLUDE_FILES:
        src = os.path.join(ROOT, name)
        if not os.path.exists(src):
            missing.append(name)
            continue
        shutil.copy2(src, os.path.join(INSTALL, name))
        count += 1
    for rel in INCLUDE_DIRS:
        if not os.path.isdir(os.path.join(ROOT, rel)):
            missing.append(rel + "/")
            continue
        count += copy_tree(rel)

    if missing:
        print("BUILD FAILED: missing %s" % ", ".join(missing))
        return 1
    if not os.path.exists(os.path.join(INSTALL, "SKILL.md")):
        print("BUILD FAILED: skills/SKILL.md missing (install would not trigger)")
        return 1

    print("BUILD: skills/ <- %d files" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
