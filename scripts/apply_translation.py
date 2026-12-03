# -*- coding: utf-8 -*-
"""Step 5 — merge the returned translations and restore protected spans.

    python scripts/apply_translation.py --protected work/protected.json \
        --translations work/translations.jsonl --out work/applied.json

Missing segments stay missing (`status: missing`) instead of being filled with
the source text, so a gap in the translation can never look like a finished one.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Restore placeholders and merge translations.")
    ap.add_argument("--protected", required=True)
    ap.add_argument("--translations", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    protected = T.read_json(args.protected)
    submitted = T.read_jsonl(args.translations)

    by_id = {}
    duplicates = []
    for row in submitted:
        sid = row.get("id") or row.get("segment_id")
        if not sid:
            continue
        if sid in by_id:
            duplicates.append(sid)
        by_id[sid] = row

    applied = []
    missing = []
    for seg in protected["segments"]:
        sid = seg["segment_id"]
        row = by_id.get(sid)
        if not row or not str(row.get("target", "")).strip():
            missing.append(sid)
            applied.append({
                "segment_id": sid,
                "type": seg["type"],
                "status": "missing",
                "source": seg["masked"],
                "target_masked": "",
                "target": "",
                "spans": seg["spans"],
                "restore": {"missing": [], "duplicated": [], "unknown": [],
                            "expected": len(seg["spans"]), "seen": 0},
                "notes": "",
            })
            continue

        target_masked = str(row["target"])
        restored, restore = T.restore_text(target_masked, seg["spans"])
        status = "ok"
        if restore["missing"] or restore["unknown"] or restore["duplicated"]:
            status = "placeholder_mismatch"

        applied.append({
            "segment_id": sid,
            "type": seg["type"],
            "status": status,
            "source": seg["masked"],
            "target_masked": target_masked,
            "target": restored,
            "spans": seg["spans"],
            "restore": restore,
            "notes": str(row.get("notes", "") or ""),
            "source_chars": len(seg["masked"]),
            "target_chars": len(target_masked),
            "source_sentences": T.sentence_count(seg["masked"]),
            "target_sentences": T.sentence_count(restored),
        })

    extra = sorted(set(by_id) - {s["segment_id"] for s in protected["segments"]})
    payload = {
        "case_id": protected.get("case_id", ""),
        "segments": applied,
        "stats": {
            "expected": len(protected["segments"]),
            "translated": len(applied) - len(missing),
            "missing": len(missing),
            "placeholder_mismatch": sum(1 for a in applied if a["status"] == "placeholder_mismatch"),
            "duplicates": duplicates,
            "unknown_ids": extra,
        },
        "missing_ids": missing,
    }
    T.write_json(args.out, payload)

    print("APPLY: %d/%d translated, %d missing, %d placeholder mismatches"
          % (payload["stats"]["translated"], payload["stats"]["expected"],
             len(missing), payload["stats"]["placeholder_mismatch"]))
    if duplicates:
        print("  warning: duplicate ids in translations file: %s" % ", ".join(sorted(set(duplicates))))
    if extra:
        print("  warning: ids not in source: %s" % ", ".join(extra))
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
