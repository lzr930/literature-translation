#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Format gate for the skill bundle: JSON, YAML shape, frontmatter, links, size rules.

Stdlib only. Exit 0 only when every check passes; write results/format-check.json.
This gate is wired into src/reproduce.py, so a broken link, an unparseable JSON file
or a package that grew past the platform limits fails the build instead of relying on
someone eyeballing it.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "results", "format-check.json")
INSTALL_DIR = os.path.join(ROOT, "skills")

SKILL_NAME = "literature-translation"

# Platform packaging rules for the installable skill package.
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "dist"}
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^##\s+1\.\s", re.MULTILINE)


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith((".pyc", ".pyo")):
                continue
            full = os.path.join(dirpath, name)
            yield os.path.relpath(full, root).replace("\\", "/"), full


def check_json(checks):
    bad = []
    count = 0
    for rel, full in walk(ROOT):
        if not rel.endswith(".json"):
            continue
        count += 1
        try:
            with open(full, encoding="utf-8") as fh:
                json.load(fh)
        except Exception as exc:
            bad.append("%s: %s" % (rel, exc))
    checks.append({"check": "json-parse", "files": count, "ok": not bad, "problems": bad})


def check_jsonl(checks):
    bad = []
    rows = 0
    for rel, full in walk(ROOT):
        if not rel.endswith(".jsonl"):
            continue
        with open(full, encoding="utf-8") as fh:
            for no, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                rows += 1
                try:
                    json.loads(line)
                except Exception as exc:
                    bad.append("%s:%d %s" % (rel, no, exc))
    checks.append({"check": "jsonl-parse", "rows": rows, "ok": not bad, "problems": bad})


def check_yaml_shape(checks):
    rel = "environment/resources.yaml"
    full = os.path.join(ROOT, rel)
    problems = []
    if not os.path.exists(full):
        problems.append("missing " + rel)
    else:
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
        if not text.startswith("#") and not text.startswith("schema:"):
            problems.append("unexpected header")
        for key in ("schema:", "skill:", "runtime:", "files:", "outputs:"):
            if key not in text:
                problems.append("missing key %s" % key.strip(":"))
        if "\t" in text:
            problems.append("tab character (YAML forbids tabs for indentation)")
        if "schema: weekly-skill.resources/1" not in text:
            problems.append("schema is not weekly-skill.resources/1")
        # every declared file must exist, so the manifest cannot rot
        for match in re.finditer(r"^\s+- path:\s*(\S+)\s*$", text, re.MULTILINE):
            target = os.path.normpath(os.path.join(ROOT, "environment", match.group(1)))
            if not os.path.exists(target):
                problems.append("declared file missing: " + match.group(1))
    checks.append({"check": "yaml-shape", "file": rel, "ok": not problems, "problems": problems})


def check_frontmatter(checks):
    problems = []
    full = os.path.join(ROOT, "SKILL.md")
    with open(full, encoding="utf-8") as fh:
        text = fh.read()
    if not text.startswith("---\n"):
        problems.append("SKILL.md does not open with ---")
    else:
        fm = text.split("---", 2)[1]
        for key in ("name:", "description:"):
            if key not in fm:
                problems.append("frontmatter missing " + key)
        if ("name: " + SKILL_NAME) not in fm:
            problems.append("frontmatter name mismatch")
        description = fm.split("description:", 1)[-1].strip()
        if len(description) < 80:
            problems.append("description too short to trigger reliably")
        if "Do not use" not in description and "不要" not in description:
            problems.append("description has no negative boundary")
    checks.append({"check": "skill-frontmatter", "ok": not problems, "problems": problems})


def check_readme_shape(checks):
    problems = []
    full = os.path.join(ROOT, "README.md")
    with open(full, encoding="utf-8") as fh:
        text = fh.read()
    if not HEADING.search(text):
        problems.append("README has no numbered section (## 1. ...)")
    for needed in ("src/reproduce.py", "SKILL.md"):
        if needed not in text:
            problems.append("README does not mention " + needed)
    checks.append({"check": "readme-shape", "ok": not problems, "problems": problems})


def check_links(checks):
    problems = []
    scanned = 0
    for rel, full in walk(ROOT):
        if not rel.endswith(".md"):
            continue
        scanned += 1
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
        for target in MD_LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0].strip()
            if not clean:
                continue
            resolved = os.path.normpath(os.path.join(os.path.dirname(full), clean))
            if not os.path.exists(resolved):
                problems.append("%s -> %s" % (rel, target))
    checks.append({"check": "markdown-links", "files": scanned, "ok": not problems,
                   "problems": problems})


def check_install_size(checks):
    problems = []
    files = [(rel, full) for rel, full in walk(INSTALL_DIR)] if os.path.isdir(INSTALL_DIR) else []
    total = 0
    biggest = ("", 0)
    for rel, full in files:
        size = os.path.getsize(full)
        total += size
        if size > biggest[1]:
            biggest = (rel, size)
        if size > MAX_FILE_BYTES:
            problems.append("%s is %d B (> %d)" % (rel, size, MAX_FILE_BYTES))
        if os.path.islink(full):
            problems.append("%s is a symlink" % rel)
    if not files:
        problems.append("skills/ install copy is missing")
    if not os.path.exists(os.path.join(INSTALL_DIR, "SKILL.md")):
        problems.append("skills/SKILL.md missing: install would not trigger")
    if len(files) > MAX_FILES:
        problems.append("%d files (> %d)" % (len(files), MAX_FILES))
    if total > MAX_TOTAL_BYTES:
        problems.append("%d B total (> %d)" % (total, MAX_TOTAL_BYTES))
    checks.append({"check": "install-package-size", "dir": "skills/", "files": len(files),
                   "total_bytes": total, "largest": {"path": biggest[0], "bytes": biggest[1]},
                   "limits": {"files": MAX_FILES, "file_bytes": MAX_FILE_BYTES,
                              "total_bytes": MAX_TOTAL_BYTES},
                   "ok": not problems, "problems": problems})


def check_manifest_paths(checks):
    problems = []
    with open(os.path.join(ROOT, "arm_manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    paths = [a["path"] for a in manifest.get("execution", {}).get("artifacts", [])]
    paths.append(manifest.get("characterization", {}).get("path", ""))
    paths.append(manifest.get("trace", ""))
    paths.append(manifest.get("entrypoint", ""))
    # results/ holds outputs of this same pipeline. They are written by later stages,
    # so requiring them to exist here would fail on a clean checkout. Instead, demand
    # that every results/ path be one this pipeline actually writes.
    generated = {
        "results/run.log", "results/skill_manifest.json",
        "results/format-check.json", "results/arm-validation.json",
    }
    deferred = []
    for rel in [p for p in paths if p]:
        exists = os.path.exists(os.path.join(ROOT, rel.replace("/", os.sep)))
        if exists:
            continue
        if rel.startswith("results/"):
            if rel in generated:
                deferred.append(rel)
            else:
                problems.append("arm_manifest declares results/ file this pipeline never writes: " + rel)
        else:
            problems.append("arm_manifest references missing " + rel)
    checks.append({"check": "arm-manifest-paths", "ok": not problems,
                   "deferred_to_this_run": deferred, "problems": problems})


def check_trace(checks):
    problems = []
    rows = 0
    last = 0
    with open(os.path.join(ROOT, "trace", "trace.jsonl"), encoding="utf-8") as fh:
        for no, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            rows += 1
            try:
                row = json.loads(line)
            except Exception as exc:
                problems.append("line %d: %s" % (no, exc))
                continue
            order = row.get("step_order")
            if not isinstance(order, int):
                problems.append("line %d: step_order not int" % no)
            elif order <= last:
                problems.append("line %d: step_order %d not increasing" % (no, order))
            else:
                last = order
            for key in ("step_type", "title"):
                if key not in row:
                    problems.append("line %d: missing %s" % (no, key))
    checks.append({"check": "trace-format", "rows": rows, "ok": not problems,
                   "problems": problems})


def check_text_hygiene(checks):
    problems = []
    for rel, full in walk(ROOT):
        try:
            with open(full, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            problems.append("%s: %s" % (rel, exc))
            continue
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append(rel + ": UTF-8 BOM")
        if b"\x00" in raw and not rel.endswith((".zip", ".png")):
            problems.append(rel + ": NUL byte (binary in text tree)")
        if rel.endswith((".md", ".py", ".json", ".jsonl", ".yaml", ".txt", ".tsv", ".csv")):
            try:
                raw.decode("utf-8")
            except UnicodeDecodeError:
                problems.append(rel + ": not valid UTF-8")
    checks.append({"check": "text-hygiene", "ok": not problems, "problems": problems})


# Types the submission precheck rejects ("unsupported Skill resource"). The
# --outputs tree is copied into both outputs/ and results/, so one bad file is
# reported twice; keep them out of the install copy entirely.
BANNED_IN_COPY = (".jsonl", ".tsv")


def check_resource_types(checks):
    problems = []
    root = os.path.join(ROOT, "skills")
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(names):
            if name.lower().endswith(BANNED_IN_COPY):
                rel = os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/")
                problems.append("unsupported resource type in install copy: " + rel)
    checks.append({"check": "resource-types", "ok": not problems, "problems": problems})


def check_demo_case(checks):
    problems = []
    base = os.path.join(ROOT, "examples", "demo-case")
    result_path = os.path.join(base, "output", "result.json")
    if not os.path.exists(result_path):
        problems.append("examples/demo-case/output/result.json missing")
    else:
        with open(result_path, encoding="utf-8") as fh:
            result = json.load(fh)
        for key in ("case_id", "status", "target_language", "segments", "glossary", "qa",
                    "uncertainty", "change_log"):
            if key not in result:
                problems.append("demo result.json missing " + key)
        recorded = result.get("source", {}).get("path", "")
        if not recorded:
            problems.append("demo result.json has no source.path")
        elif os.path.isabs(recorded) or ":" in recorded or "\\" in recorded:
            problems.append("demo source.path is not portable: " + recorded)
        if result.get("status") not in ("success", "partial", "failed"):
            problems.append("demo status not in the three tiers")
    for name in ("bilingual.md", "alignment.csv", "glossary.json", "qa-report.json"):
        if not os.path.exists(os.path.join(base, "output", name)):
            problems.append("demo output missing " + name)
    checks.append({"check": "demo-case", "ok": not problems, "problems": problems})


def main():
    checks = []
    check_json(checks)
    check_jsonl(checks)
    check_yaml_shape(checks)
    check_frontmatter(checks)
    check_readme_shape(checks)
    check_links(checks)
    check_install_size(checks)
    check_manifest_paths(checks)
    check_trace(checks)
    check_text_hygiene(checks)
    check_demo_case(checks)
    check_resource_types(checks)

    failures = [c for c in checks if not c["ok"]]
    for c in checks:
        print("%-24s %s" % (c["check"], "ok" if c["ok"] else "FAIL"))
        for p in c["problems"]:
            print("    -", p)

    report = {"result": "PASS" if not failures else "FAIL", "checks": checks,
              "failures": len(failures)}
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("FORMAT RESULT:", report["result"])
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
