# -*- coding: utf-8 -*-
"""Step 4 — render the translation request the agent actually sends.

    python scripts/render_prompt.py --protected work/protected.json \
        --glossary work/glossary.json --segments all --out work/prompts

Produces one markdown prompt per batch (default 6000 chars). The prompt carries
only what the translator needs: the locked glossary subset that occurs in this
batch, the previous paragraph's last sentence for continuity, style rules, and
the exact JSONL shape expected back. Nothing about the answer is pre-written.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402


def parse_range(spec: str, ids):
    if not spec or spec == "all":
        return list(ids)
    chosen = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(P\d{3})\s*-\s*(P\d{3})$", part)
        if m:
            lo, hi = m.group(1), m.group(2)
            chosen.extend(i for i in ids if lo <= i <= hi)
        elif part in ids:
            chosen.append(part)
        else:
            raise SystemExit("unknown segment selector: %s" % part)
    return [i for i in ids if i in set(chosen)]


def batches(segments, max_chars):
    current, size = [], 0
    for seg in segments:
        length = len(seg["masked"]) + 40
        if current and size + length > max_chars:
            yield current
            current, size = [], 0
        current.append(seg)
        size += length
    if current:
        yield current


def main() -> int:
    ap = argparse.ArgumentParser(description="Render translation prompts.")
    ap.add_argument("--protected", required=True)
    ap.add_argument("--glossary", required=True)
    ap.add_argument("--segments", default="all")
    ap.add_argument("--out", default="work/prompts")
    ap.add_argument("--target-lang", default="zh")
    ap.add_argument("--max-chars", type=int, default=6000)
    ap.add_argument("--style", default="")
    args = ap.parse_args()

    protected = T.read_json(args.protected)
    glossary = T.read_json(args.glossary)
    segments = protected["segments"]
    ids = [s["segment_id"] for s in segments]
    wanted = parse_range(args.segments, ids)
    selected = [s for s in segments if s["segment_id"] in set(wanted)]

    locked = [e for e in glossary["entries"] if e["status"] == "locked" and e.get("target")]
    style_rules = []
    if args.style and os.path.exists(args.style):
        data = T.read_json(args.style)
        style_rules = data.get("rules", data if isinstance(data, list) else [])

    os.makedirs(args.out, exist_ok=True)
    written = []
    seg_map = {s["segment_id"]: s for s in segments}

    for number, batch in enumerate(batches(selected, args.max_chars), 1):
        first, last = batch[0]["segment_id"], batch[-1]["segment_id"]
        name = "%s-%s.md" % (first, last)
        path = os.path.join(args.out, name)

        in_batch = " ".join(s["masked"] for s in batch)
        terms = [e for e in locked if re.search(re.escape(e["source"]), in_batch, re.I)]

        lines = []
        lines.append("# Translation request — segments %s..%s" % (first, last))
        lines.append("")
        lines.append("Translate the source segments below into %s." % args.target_lang)
        lines.append("")
        lines.append("## Hard rules")
        lines.append("")
        lines.append("1. Return exactly one JSON object per segment, one per line, no prose around them.")
        lines.append("2. Keep every ⟦Sxx⟧ placeholder verbatim and in place. Do not translate, renumber, move or drop one.")
        lines.append("3. Use the locked glossary exactly. A different rendering of a locked term is a defect.")
        lines.append("4. Do not add facts, numbers, citations or cross-references that are absent from the source.")
        lines.append("5. Preserve paragraph boundaries: one output object per input segment, same id.")
        lines.append("6. If a phrase cannot be translated with confidence, translate it and add a note starting with `UNCERTAIN:`.")
        lines.append("7. Do not merge, split or reorder segments, even when a sentence continues across a boundary.")
        lines.append("")
        lines.append("## Output shape")
        lines.append("")
        lines.append("```jsonl")
        lines.append('{"id": "%s", "target": "译文……", "notes": ""}' % first)
        lines.append("```")
        lines.append("")

        if terms:
            lines.append("## Locked glossary for this batch")
            lines.append("")
            lines.append("| source | target |")
            lines.append("|---|---|")
            for entry in terms:
                lines.append("| %s | %s |" % (entry["source"], entry["target"]))
            lines.append("")

        if style_rules:
            lines.append("## Style rules")
            lines.append("")
            for rule in style_rules[:12]:
                if isinstance(rule, dict):
                    lines.append("- %s: %s" % (rule.get("id", ""), rule.get("rule", "")))
                else:
                    lines.append("- %s" % rule)
            lines.append("")

        lines.append("## Source segments")
        lines.append("")
        for seg in batch:
            lines.append("### %s · %s" % (seg["segment_id"], seg["type"]))
            lines.append("")
            lines.append(seg["masked"])
            lines.append("")

        prev = seg_map.get(batch[0]["segment_id"])
        idx = ids.index(batch[0]["segment_id"]) if batch[0]["segment_id"] in ids else 0
        if idx > 0:
            before = segments[idx - 1]
            tail = T.normalise_space(before["masked"])[-160:]
            lines.append("## Continuity (previous segment, already translated)")
            lines.append("")
            lines.append("…%s" % tail)
            lines.append("")

        text = "\n".join(lines).rstrip() + "\n"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        written.append({"file": path, "first": first, "last": last,
                        "segments": len(batch), "chars": len(text), "glossary_terms": len(terms)})

    print("PROMPTS: %d batch(es) → %s" % (len(written), args.out))
    for item in written:
        print("  %s..%s  %d segs  %d chars  %d locked terms"
              % (item["first"], item["last"], item["segments"], item["chars"], item["glossary_terms"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
