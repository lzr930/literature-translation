#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bundle validator / entrypoint for the 阅读03 文献翻译 Skill submission.

Runs, in order: required-file and frontmatter checks, the 57-check regression suite,
the install-copy builder, the format gate, and the official ARM schema validation.
Exit 0 only when every stage passes; refresh results/run.log and
results/skill_manifest.json either way.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "results", "run.log")
MANIFEST = os.path.join(ROOT, "results", "skill_manifest.json")
VERSION = "1.0.0"
CHALLENGE = "product-arena-01-5a9928c1"
SKIP_DIRS = {"results", "trace", "dist", ".git", "__pycache__"}

REQUIRED = [
    "SKILL.md",
    "README.md",
    "CHANGELOG.md",
    "TRACE.md",
    "Dockerfile",
    "GITHUB_URL.txt",
    "requirements.txt",
    "arm_manifest.json",
    "characterization.json",
    "environment/resources.yaml",
    "references/workflow.md",
    "references/terminology-governance.md",
    "references/segmentation-and-alignment.md",
    "references/protected-spans.md",
    "references/qa-checks.md",
    "references/output-contract.md",
    "references/failure-handling.md",
    "scripts/translib.py",
    "scripts/intake.py",
    "scripts/extract_terms.py",
    "scripts/protect.py",
    "scripts/render_prompt.py",
    "scripts/apply_translation.py",
    "scripts/audit.py",
    "scripts/assemble.py",
    "scripts/selfcheck.py",
    "assets/glossary-seed.json",
    "assets/protected-patterns.json",
    "assets/style-rules.json",
    "examples/demo-case/input/case.md",
    "examples/demo-case/output/result.json",
    "examples/demo-case/output/bilingual.md",
    "tests/fixtures/case-a.md",
    "tests/fixtures/case-b.md",
    "src/build_install.py",
    "src/format_check.py",
    "src/arm_validate.py",
    "schemas/arm-manifest-v1.json",
    "schemas/characterization-v1.json",
    "schemas/trace-step-v1.json",
]


def write_manifest(passed):
    """Machine-readable inventory of the shipped package (paths + sizes)."""
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith((".pyc", ".zip")):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace("\\", "/")
            files.append({"path": rel, "bytes": os.path.getsize(full)})
    install = [f for f in files if f["path"].startswith("skills/")]
    manifest = {
        "skill": "literature-translation",
        "version": VERSION,
        "challenge_id": CHALLENGE,
        "entrypoint": "src/reproduce.py",
        "install_root": "skills/",
        "files": files,
        "counts": {
            "files": len(files),
            "references": sum(1 for f in files if f["path"].startswith("references/")),
            "scripts": sum(1 for f in files if f["path"].startswith("scripts/")),
            "tests": sum(1 for f in files if f["path"].startswith("tests/")),
            "install_files": len(install),
            "install_bytes": sum(f["bytes"] for f in install),
            "bytes": sum(f["bytes"] for f in files),
        },
        "validation": {
            "command": "python3 src/reproduce.py",
            "result": "PASS" if passed else "FAIL",
            "checks": "57 self-check + 11 format + 3 ARM schema" if passed
                      else "see results/run.log",
        },
        "notes": ("SKILL.md is the entry point and carries the result.json contract; references/ holds the "
                  "rules (terminology, segmentation, protected spans, QA, failure handling); scripts/ are "
                  "stdlib-only and deterministic; skills/ is the generated install copy; examples/demo-case "
                  "is a real run over a 1015-character excerpt, labelled as an example."),
    }
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return manifest["counts"]


def stage(name, script, lines, problems, timeout=600):
    lines.append("running %s ..." % name)
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    lines.extend("  " + ln for ln in output.splitlines())
    lines.append("%s exit code: %d" % (name, proc.returncode))
    if proc.returncode != 0:
        problems.append(name)
    return proc.returncode


def main():
    lines = ["literature-translation bundle validation", "root=%s" % ROOT]
    problems = []

    for rel in REQUIRED:
        ok = os.path.exists(os.path.join(ROOT, rel))
        lines.append("%-44s %s" % (rel, "ok" if ok else "MISSING"))
        if not ok:
            problems.append(rel)

    skill_md = os.path.join(ROOT, "SKILL.md")
    if os.path.exists(skill_md):
        text = open(skill_md, encoding="utf-8").read()
        if not text.startswith("---"):
            problems.append("SKILL.md frontmatter")
            lines.append("SKILL.md frontmatter: missing")
        else:
            fm = text.split("---", 2)[1]
            for key in ("name:", "description:"):
                if key not in fm:
                    problems.append("SKILL.md " + key)
            lines.append("SKILL.md frontmatter: checked")

    if problems:
        lines.append("skipped the remaining gates because the package is incomplete")
    else:
        if stage("regression suite", os.path.join("scripts", "selfcheck.py"), lines, problems):
            pass
        # Rebuild the install copy before measuring it, so the format gate always
        # measures the current tree rather than a stale copy.
        if stage("install build", os.path.join("src", "build_install.py"), lines, problems, 300):
            pass
        if stage("format gate", os.path.join("src", "format_check.py"), lines, problems, 300):
            pass
        if stage("arm schema", os.path.join("src", "arm_validate.py"), lines, problems, 300):
            pass

    lines.append("RESULT: %s" % ("PASS" if not problems else "FAIL: " + ", ".join(problems)))
    counts = write_manifest(not problems)
    lines.append("manifest: results/skill_manifest.json (%d files, %d bytes; install %d files, %d bytes)"
                 % (counts["files"], counts["bytes"], counts["install_files"], counts["install_bytes"]))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines[-8:]))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
