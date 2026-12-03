# -*- coding: utf-8 -*-
"""Step 2 — build the glossary that the rest of the pipeline is locked to.

    python scripts/extract_terms.py --source work/source.json \
        --glossary assets/glossary-seed.json --out work/glossary.json

Three sources of entries, in descending authority:
  seed     — curated by a human, always `locked`
  acronym  — detected in the text, `proposed` until a translator fills the target
  phrase   — repeated 2-4 word noun phrases, also `proposed`

`locked` entries are enforced by audit.py; `proposed` entries are only reported,
so an empty target can never silently pass as a translation decision.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402

ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,6}s?\b")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']+")
COMMON_ACRONYMS = {"THE", "AND", "FOR", "WITH", "FROM", "THIS", "THAT", "ALL", "NOT"}


def term_regex(term: str, case_sensitive: bool):
    escaped = re.escape(term)
    escaped = escaped.replace(r"\ ", r"\s+")
    pattern = r"(?<![A-Za-z])%s(?![A-Za-z])" % escaped
    return re.compile(pattern, 0 if case_sensitive else re.I)


def count_occurrences(term: str, segments, case_sensitive=False):
    rx = term_regex(term, case_sensitive)
    hits = []
    for seg in segments:
        found = len(rx.findall(seg["text"]))
        if found:
            hits.append({"segment_id": seg["segment_id"], "count": found})
    return hits


def phrase_candidates(segments, existing_lower, limit=30):
    counter = Counter()
    where = defaultdict(set)
    for seg in segments:
        words = WORD_RE.findall(seg["text"])
        lowered = [w.lower() for w in words]
        for size in (4, 3, 2):
            for i in range(len(words) - size + 1):
                gram = lowered[i:i + size]
                if gram[0] in T.STOPWORDS or gram[-1] in T.STOPWORDS:
                    continue
                if all(w in T.STOPWORDS for w in gram):
                    continue
                if any(len(w) < 2 for w in gram):
                    continue
                phrase = " ".join(gram)
                if phrase in existing_lower:
                    continue
                counter[phrase] += 1
                where[phrase].add(seg["segment_id"])

    # Keep the longest form when a shorter n-gram always appears inside it.
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    kept = []
    for phrase, count in ranked:
        if count < 2:
            continue
        if any(phrase != other and (" %s " % phrase) in (" %s " % other) and counter[other] >= count
               for other, _ in ranked[:80]):
            continue
        kept.append((phrase, count, sorted(where[phrase])))
        if len(kept) >= limit:
            break
    return kept


def main() -> int:
    ap = argparse.ArgumentParser(description="Build a locked glossary from source text.")
    ap.add_argument("--source", required=True)
    ap.add_argument("--glossary", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-lang", default="zh")
    ap.add_argument("--max-proposed", type=int, default=30)
    args = ap.parse_args()

    source = T.read_json(args.source)
    segments = [b for b in source["blocks"] if b["translatable"]]
    segments = [{"segment_id": "P%03d" % i, "text": b["text"]} for i, b in enumerate(segments, 1)]

    seed = T.read_json(args.glossary)
    if isinstance(seed, dict):
        seed = seed.get("entries", [])

    entries = []
    seen = set()
    for item in seed:
        src = (item.get("source") or "").strip()
        if not src or src.lower() in seen:
            continue
        seen.add(src.lower())
        hits = count_occurrences(src, segments, item.get("case_sensitive", False))
        entries.append({
            "id": "T%03d" % (len(entries) + 1),
            "source": src,
            "target": item.get("target", ""),
            "status": "locked" if item.get("target") else "proposed",
            "case_sensitive": bool(item.get("case_sensitive", False)),
            "variants": item.get("variants", []),
            "domain": item.get("domain", ""),
            "origin": "seed",
            "occurrences": sum(h["count"] for h in hits),
            "segments": [h["segment_id"] for h in hits],
        })

    acronym_counter = Counter()
    acronym_segments = defaultdict(set)
    for seg in segments:
        for token in ACRONYM_RE.findall(seg["text"]):
            if token.upper() in COMMON_ACRONYMS or len(token) < 2:
                continue
            acronym_counter[token] += 1
            acronym_segments[token].add(seg["segment_id"])

    for token, count in sorted(acronym_counter.items()):
        if token.lower() in seen:
            continue
        seen.add(token.lower())
        entries.append({
            "id": "T%03d" % (len(entries) + 1),
            "source": token,
            "target": "",
            "status": "proposed",
            "case_sensitive": True,
            "variants": [],
            "domain": "",
            "origin": "acronym",
            "occurrences": count,
            "segments": sorted(acronym_segments[token]),
        })

    existing = {e["source"].lower() for e in entries}
    for phrase, count, seg_ids in phrase_candidates(segments, existing, args.max_proposed):
        if phrase.lower() in existing:
            continue
        existing.add(phrase.lower())
        entries.append({
            "id": "T%03d" % (len(entries) + 1),
            "source": phrase,
            "target": "",
            "status": "proposed",
            "case_sensitive": False,
            "variants": [],
            "domain": "",
            "origin": "phrase",
            "occurrences": count,
            "segments": seg_ids,
        })

    locked = [e for e in entries if e["status"] == "locked"]
    glossary = {
        "case_id": source.get("case_id", ""),
        "target_language": args.target_lang,
        "entries": entries,
        "stats": {
            "total": len(entries),
            "locked": len(locked),
            "proposed": len(entries) - len(locked),
            "seed_hits": sum(1 for e in entries if e["origin"] == "seed" and e["occurrences"]),
            "coverage_segments": len({sid for e in locked for sid in e["segments"]}),
        },
    }
    T.write_json(args.out, glossary)

    # Human-editable review sheet: translator fills `target` and flips status.
    csv_path = os.path.splitext(args.out)[0] + ".csv"
    with open(csv_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id,source,target,status,origin,occurrences,segments\n")
        for e in entries:
            fh.write('"%s","%s","%s",%s,%s,%d,"%s"\n' % (
                e["id"], e["source"].replace('"', '""'), e["target"].replace('"', '""'),
                e["status"], e["origin"], e["occurrences"], " ".join(e["segments"])))

    print("TERMS: %d entries (%d locked, %d proposed); %d locked terms occur in text"
          % (len(entries), len(locked), len(entries) - len(locked), glossary["stats"]["seed_hits"]))
    print("  review sheet: %s" % csv_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
