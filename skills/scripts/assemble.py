# -*- coding: utf-8 -*-
"""Step 7 — assemble the reviewable deliverables.

    python scripts/assemble.py --source work/source.json --applied work/applied.json \
        --glossary work/glossary.json --qa work/qa-report.json --out output

Writes result.json (the machine contract), bilingual.md (human review),
alignment.csv (paragraph-level mapping) and glossary.json (the locked decision
record). Nothing here calls a model: the same inputs give the same bytes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble bilingual deliverables.")
    ap.add_argument("--source", required=True)
    ap.add_argument("--applied", required=True)
    ap.add_argument("--glossary", required=True)
    ap.add_argument("--qa", required=True)
    ap.add_argument("--out", default="output")
    ap.add_argument("--case-id", default="")
    ap.add_argument("--target-lang", default="zh")
    ap.add_argument("--generated-at", default="")
    args = ap.parse_args()

    source = T.read_json(args.source)
    applied = T.read_json(args.applied)
    glossary = T.read_json(args.glossary)
    qa = T.read_json(args.qa)

    case_id = args.case_id or source.get("case_id", "")
    os.makedirs(args.out, exist_ok=True)

    src_blocks = [b for b in source["blocks"] if b["translatable"]]
    missing = applied["stats"]["missing"]
    translated = applied["stats"]["translated"]

    if translated == 0:
        status = "failed"
    elif missing or not qa.get("passed", False):
        status = "partial"
    else:
        status = "success"

    segments = []
    change_log = []
    for seg, block in zip(applied["segments"], src_blocks):
        spans = seg.get("spans", [])
        by_label = {}
        for span in spans:
            by_label[span["label"]] = by_label.get(span["label"], 0) + 1
        entry = {
            "id": seg["segment_id"],
            "block_id": block["id"],
            "type": block["type"],
            "status": seg["status"],
            "source": block["text"],
            "target": seg["target"],
            "notes": seg.get("notes", ""),
            "protected": by_label,
            "source_chars": len(block["text"]),
            "target_chars": len(seg["target"]),
        }
        segments.append(entry)
        if seg["status"] != "missing":
            change_log.append({
                "segment_id": seg["segment_id"],
                "preserved": by_label,
                "notes": seg.get("notes", ""),
            })

    result = {
        "schema_version": "literature-translation/1.0",
        "case_id": case_id,
        "skill": {"name": "literature-translation", "version": T.VERSION},
        "status": status,
        "target_language": args.target_lang,
        "source": {
            "path": source.get("input_path", ""),
            "sha256": source.get("input_sha256", ""),
            "language": source.get("language", ""),
            "chars": source.get("char_count", 0),
            "blocks": source.get("block_count", 0),
            "segments": len(src_blocks),
        },
        "stats": {
            "segments": len(segments),
            "translated": translated,
            "missing": missing,
            "source_chars": sum(len(s["source"]) for s in segments),
            "target_chars": sum(len(s["target"]) for s in segments),
            "placeholder_spans": sum(len(s.get("spans", [])) for s in applied["segments"]),
            "locked_terms": glossary["stats"]["locked"],
            "qa_errors": qa.get("error_count", 0),
            "qa_warnings": qa.get("warning_count", 0),
        },
        "segments": segments,
        "glossary": {
            "path": "glossary.json",
            "locked": glossary["stats"]["locked"],
            "proposed": glossary["stats"]["proposed"],
            "entries": glossary["entries"],
        },
        "qa": {
            "path": "qa-report.json",
            "passed": qa.get("passed", False),
            "strict_passed": qa.get("strict_passed", False),
            "errors": qa.get("error_count", 0),
            "warnings": qa.get("warning_count", 0),
            "checks": qa.get("checks", []),
        },
        "uncertainty": qa.get("uncertain", []),
        "change_log": change_log,
        "generated_at": args.generated_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "scripts/assemble.py",
    }
    T.write_json(os.path.join(args.out, "result.json"), result)
    T.write_json(os.path.join(args.out, "qa-report.json"), qa)
    T.write_json(os.path.join(args.out, "glossary.json"), glossary)

    # Human-facing bilingual view.
    lines = ["# Bilingual alignment — %s" % case_id, ""]
    lines.append("Source: `%s`  " % os.path.basename(source.get("input_path", "")))
    lines.append("Status: **%s** · %d/%d segments · %d errors · %d warnings"
                 % (status, translated, len(segments), qa.get("error_count", 0), qa.get("warning_count", 0)))
    lines.append("")
    for seg, block in zip(applied["segments"], src_blocks):
        header = "## %s · %s" % (seg["segment_id"], block["type"])
        if block.get("level"):
            header += " (H%d)" % block["level"]
        lines.append(header)
        lines.append("")
        lines.append("**原文 / Source**")
        lines.append("")
        lines.append(block["text"].strip())
        lines.append("")
        lines.append("**译文 / Target**")
        lines.append("")
        lines.append((seg["target"] or "⚠️ *未翻译 / not translated*").strip())
        lines.append("")
        if seg.get("spans"):
            labels = {}
            for span in seg["spans"]:
                labels[span["label"]] = labels.get(span["label"], 0) + 1
            lines.append("`preserved:` " + ", ".join("%s×%d" % (k, v) for k, v in sorted(labels.items())))
            lines.append("")
        if seg.get("notes"):
            lines.append("`note:` %s" % seg["notes"])
            lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("Generated by literature-translation %s on %s. Protected spans are restored from the "
                 "source after translation; numbers, citations and cross-references are verified by "
                 "`scripts/audit.py`." % (T.VERSION, result["generated_at"]))

    with open(os.path.join(args.out, "bilingual.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines).rstrip() + "\n")

    # CSV, not TSV: the platform precheck rejects .tsv as an unsupported Skill
    # resource, while .csv passes. One row per segment, quoted by the csv module so
    # tabs, commas and newlines survive inside a cell.
    import csv as _csv
    with open(os.path.join(args.out, "alignment.csv"), "w", encoding="utf-8", newline="") as fh:
        writer = _csv.writer(fh)
        writer.writerow(["segment_id", "type", "status", "source", "target"])
        for seg, block in zip(applied["segments"], src_blocks):
            writer.writerow([seg["segment_id"], block["type"], seg["status"],
                             block["text"], seg["target"]])

    print("ASSEMBLE: %s — %d segments, %d chars → %s"
          % (status, len(segments), result["stats"]["target_chars"], args.out))
    return 0 if status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
