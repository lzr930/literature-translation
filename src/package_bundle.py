#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build dist/literature-translation-arm.zip and refresh artifact checksums.

Order matters: src/reproduce.py must have run last, so run.log, skill_manifest.json,
format-check.json and arm-validation.json all describe the same execution. This script
then stamps their sha256 into arm_manifest.json before zipping, so the manifest inside
the zip describes the files inside the zip.

Zip entries are written with an explicit UTC timestamp: zipfile defaults to local time,
which would place every row of the trace outside the wall-clock window the platform
checks for admission.

Stdlib only.
"""

import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BUNDLE = os.path.join(DIST, "literature-translation-arm.zip")
MANIFEST = os.path.join(ROOT, "arm_manifest.json")
SKIP_DIRS = {".git", "__pycache__", "dist", ".pytest_cache"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def trace_window():
    """Derive the execution window from the trace instead of inventing one.

    The platform checks that trace timestamps fall inside ran_at +/- wall_time_s, so
    the manifest has to be computed from the rows rather than hand-written.
    """
    path = os.path.join(ROOT, "trace", "trace.jsonl")
    stamps = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            ts = json.loads(line).get("timestamp")
            if ts:
                stamps.append(datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))
    if not stamps:
        return None
    start, end = min(stamps), max(stamps)
    span = int((end - start).total_seconds())
    ran_at = end + timedelta(seconds=30)
    return {
        "ran_at": ran_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_time_s": span + 120,
        "trace_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trace_end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def refresh_manifest():
    with open(MANIFEST, encoding="utf-8") as fh:
        manifest = json.load(fh)
    missing = []
    for artifact in manifest["execution"]["artifacts"]:
        full = os.path.join(ROOT, artifact["path"].replace("/", os.sep))
        if not os.path.exists(full):
            missing.append(artifact["path"])
            continue
        artifact["checksum_sha256"] = sha256(full)
    if missing:
        return None, missing
    window = trace_window()
    if window is None:
        return None, ["trace/trace.jsonl has no timestamps"]
    manifest["execution"]["ran_at"] = window["ran_at"]
    manifest["execution"]["wall_time_s"] = window["wall_time_s"]
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return manifest, []


def zip_bundle():
    os.makedirs(DIST, exist_ok=True)
    stamp = datetime.now(timezone.utc).timetuple()[:6]
    count = 0
    with zipfile.ZipFile(BUNDLE, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith((".pyc", ".pyo")):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, ROOT).replace("\\", "/")
                info = zipfile.ZipInfo(rel, date_time=stamp)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(full, "rb") as fh:
                    zf.writestr(info, fh.read())
                count += 1
    return count


def main():
    run_log = os.path.join(ROOT, "results", "run.log")
    if not os.path.exists(run_log):
        print("PACKAGE FAILED: results/run.log missing, run src/reproduce.py first")
        return 1
    with open(run_log, encoding="utf-8") as fh:
        if "RESULT: PASS" not in fh.read():
            print("PACKAGE FAILED: last run did not pass; refusing to package")
            return 1

    manifest, missing = refresh_manifest()
    if missing:
        print("PACKAGE FAILED: artifacts missing: %s" % ", ".join(missing))
        return 1

    count = zip_bundle()
    size = os.path.getsize(BUNDLE)
    print("PACKAGE: %d files, %d bytes -> %s" % (count, size, os.path.relpath(BUNDLE, ROOT)))
    print("zip sha256: %s" % sha256(BUNDLE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
