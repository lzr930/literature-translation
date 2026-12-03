# -*- coding: utf-8 -*-
"""Step 3 — mask numbers, citations, equations and cross-references.

    python scripts/protect.py --source work/source.json \
        --patterns assets/protected-patterns.json --out work/protected.json

The mask is what the translator is allowed to see. Restoration happens only
after the translation comes back, and audit.py compares every restored span
against the source, so a dropped citation or an edited number is a hard error
rather than a matter of opinion.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402


def load_patterns(path: str):
    if path and os.path.exists(path):
        data = T.read_json(path)
        return data.get("patterns", T.DEFAULT_PATTERNS) if isinstance(data, dict) else data
    return T.DEFAULT_PATTERNS


def main() -> int:
    ap = argparse.ArgumentParser(description="Mask non-translatable spans.")
    ap.add_argument("--source", required=True)
    ap.add_argument("--patterns", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    source = T.read_json(args.source)
    patterns = load_patterns(args.patterns)
    compiled = T.compile_patterns(patterns)

    segments = []
    totals = Counter()
    index = 1
    for block in source["blocks"]:
        if not block["translatable"]:
            continue
        masked, spans = T.protect_text(block["text"], compiled, index)
        index += len(spans)
        counts = Counter(span["label"] for span in spans)
        totals.update(counts)
        segments.append({
            "segment_id": "P%03d" % (len(segments) + 1),
            "block_id": block["id"],
            "type": block["type"],
            "masked": masked,
            "spans": spans,
            "counts": dict(counts),
        })

    payload = {
        "case_id": source.get("case_id", ""),
        "pattern_count": len(patterns),
        "segments": segments,
        "totals": dict(totals),
    }
    T.write_json(args.out, payload)

    report = {
        "case_id": source.get("case_id", ""),
        "segments": len(segments),
        "protected_spans": sum(totals.values()),
        "by_label": dict(totals),
        "segments_without_protection": [s["segment_id"] for s in segments if not s["spans"]],
        "patterns": [p["id"] for p in patterns],
    }
    if args.report:
        T.write_json(args.report, report)

    print("PROTECT: %d spans across %d segments %s"
          % (sum(totals.values()), len(segments), json.dumps(dict(totals), ensure_ascii=False)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
