# -*- coding: utf-8 -*-
"""Step 6 — audit the translation against the source, span by span.

    python scripts/audit.py --source work/source.json --applied work/applied.json \
        --glossary work/glossary.json --out work/qa-report.json

Errors are things that make the translation wrong (dropped placeholder, changed
number, missing segment, inconsistent locked term). Warnings are things a human
should look at (length ratio, acronym not carried over, undecided term). Exit 0
means no errors; --strict also fails on warnings.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402

LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def norm_for_match(text: str) -> str:
    return re.sub(r"\s+", "", T.nfkc(text or "")).lower()


def term_regex(term: str, case_sensitive: bool):
    escaped = re.escape(term).replace(r"\ ", r"\s+")
    return re.compile(r"(?<![A-Za-z])%s(?![A-Za-z])" % escaped,
                      0 if case_sensitive else re.I)


def table_shape(text: str):
    rows = [line for line in (text or "").split("\n") if line.strip().startswith("|")]
    cols = []
    for row in rows:
        cells = [c for c in row.strip().strip("|").split("|")]
        cols.append(len(cells))
    return len(rows), cols


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit a translation against its source.")
    ap.add_argument("--source", required=True)
    ap.add_argument("--applied", required=True)
    ap.add_argument("--glossary", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-lang", default="zh")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    source = T.read_json(args.source)
    applied = T.read_json(args.applied)
    glossary = T.read_json(args.glossary)

    src_blocks = [b for b in source["blocks"] if b["translatable"]]
    seg_rows = applied["segments"]
    checks = []

    def record(check_id, severity, ok, detail, segments=None):
        checks.append({
            "id": check_id,
            "severity": severity,
            "status": "pass" if ok else "fail",
            "detail": detail,
            "segments": segments or [],
        })

    ids = [s["segment_id"] for s in seg_rows]
    missing = [s["segment_id"] for s in seg_rows if s["status"] == "missing"]
    record("COVERAGE", "error", not missing,
           "all %d segments translated" % len(seg_rows) if not missing
           else "%d segment(s) missing" % len(missing), missing)

    expected_ids = ["P%03d" % i for i in range(1, len(seg_rows) + 1)]
    record("ORDER", "error", ids == expected_ids,
           "segment ids are contiguous and ordered" if ids == expected_ids
           else "ids are not the expected P001..P%03d sequence" % len(seg_rows), [])

    mismatch = [s["segment_id"] for s in seg_rows
                if s["status"] == "placeholder_mismatch"]
    detail = []
    for seg in seg_rows:
        r = seg.get("restore", {})
        if r.get("missing"):
            detail.append("%s missing %s" % (seg["segment_id"], ",".join(r["missing"])))
        if r.get("unknown"):
            detail.append("%s invented %s" % (seg["segment_id"], ",".join(r["unknown"])))
        if r.get("duplicated"):
            detail.append("%s duplicated %s" % (seg["segment_id"], ",".join(r["duplicated"])))
    record("PLACEHOLDER", "error", not mismatch,
           "; ".join(detail) if detail else "every protected span restored exactly once", mismatch)

    number_issues = []
    citation_issues = []
    crossref_issues = []
    table_issues = []
    untranslated = []
    length_issues = []
    sentence_issues = []

    for seg, block in zip(seg_rows, src_blocks):
        if seg["status"] == "missing":
            continue
        src, tgt = block["text"], seg["target"]

        src_numbers, tgt_numbers = T.number_counter(src), T.number_counter(T.nfkc(tgt))
        if src_numbers != tgt_numbers:
            lost = src_numbers - tgt_numbers
            added = tgt_numbers - src_numbers
            number_issues.append("%s lost=%s added=%s" % (
                seg["segment_id"], dict(lost), dict(added)))

        src_cites, tgt_cites = T.citations(src), T.citations(tgt)
        if sorted(src_cites) != sorted(tgt_cites):
            citation_issues.append("%s source=%s target=%s" % (
                seg["segment_id"], src_cites, tgt_cites))

        src_refs, tgt_refs = T.crossrefs(src), T.crossrefs(tgt)
        if sorted(src_refs) != sorted(tgt_refs):
            crossref_issues.append("%s source=%s target=%s" % (
                seg["segment_id"], src_refs, tgt_refs))

        if block["type"] == "table":
            s_rows, s_cols = table_shape(src)
            t_rows, t_cols = table_shape(tgt)
            if s_rows != t_rows or s_cols != t_cols:
                table_issues.append("%s rows %d→%d cols %s→%s" % (
                    seg["segment_id"], s_rows, t_rows, s_cols, t_cols))

        if T.has_cjk(src) and len(src) > 20:
            pass
        elif args.target_lang == "zh" and len(src) > 30 and not T.has_cjk(tgt):
            untranslated.append(seg["segment_id"])
        elif norm_for_match(src) == norm_for_match(tgt) and len(src) > 10:
            untranslated.append(seg["segment_id"])

        if args.target_lang == "zh" and len(src) >= 40:
            ratio = len(tgt) / max(1, len(src))
            if ratio < 0.15 or ratio > 1.6:
                length_issues.append("%s %.2f" % (seg["segment_id"], ratio))

        s_sent = T.sentence_count(src)
        t_sent = T.sentence_count(tgt)
        if s_sent >= 2 and abs(t_sent - s_sent) > max(1, s_sent // 3):
            sentence_issues.append("%s %d→%d" % (seg["segment_id"], s_sent, t_sent))

    record("NUMBERS", "error", not number_issues,
           "; ".join(number_issues[:8]) if number_issues else "numeric surface forms preserved",
           [x.split()[0] for x in number_issues])
    record("CITATIONS", "error", not citation_issues,
           "; ".join(citation_issues[:8]) if citation_issues else "citation markers preserved",
           [x.split()[0] for x in citation_issues])
    record("CROSSREFS", "error", not crossref_issues,
           "; ".join(crossref_issues[:8]) if crossref_issues else "figure/table/section refs preserved",
           [x.split()[0] for x in crossref_issues])
    record("TABLE_SHAPE", "error", not table_issues,
           "; ".join(table_issues[:8]) if table_issues else "table row/column counts preserved",
           [x.split()[0] for x in table_issues])
    record("UNTRANSLATED", "error", not untranslated,
           ",".join(untranslated) if untranslated else "no segment left in the source language",
           untranslated)
    record("LENGTH_RATIO", "warning", not length_issues,
           "; ".join(length_issues[:8]) if length_issues else "target/source length within 0.15–1.6",
           [x.split()[0] for x in length_issues])
    record("SENTENCE_PARITY", "warning", not sentence_issues,
           "; ".join(sentence_issues[:8]) if sentence_issues else "sentence counts track the source",
           [x.split()[0] for x in sentence_issues])

    # ---- glossary enforcement
    term_errors = []
    term_checked = 0
    locked = [e for e in glossary["entries"] if e["status"] == "locked" and e.get("target")]
    for entry in locked:
        rx = term_regex(entry["source"], entry.get("case_sensitive", False))
        for seg, block in zip(seg_rows, src_blocks):
            if seg["status"] == "missing" or not rx.search(block["text"]):
                continue
            term_checked += 1
            target_norm = norm_for_match(seg["target"])
            wanted = norm_for_match(entry["target"])
            if wanted not in target_norm:
                term_errors.append("%s %r→%r absent" % (seg["segment_id"], entry["source"], entry["target"]))
            for variant in entry.get("variants", []):
                if norm_for_match(variant) in target_norm and norm_for_match(variant) != wanted:
                    term_errors.append("%s forbidden variant %r" % (seg["segment_id"], variant))
    record("GLOSSARY_LOCKED", "error", not term_errors,
           "; ".join(term_errors[:8]) if term_errors else "%d locked term occurrences honoured" % term_checked,
           sorted({x.split()[0] for x in term_errors}))

    # ---- acronyms carried over
    acronym_issues = []
    for seg, block in zip(seg_rows, src_blocks):
        if seg["status"] == "missing":
            continue
        for token in set(re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", block["text"])):
            if token in {"A", "I"}:
                continue
            if token not in seg["target"]:
                acronym_issues.append("%s %s" % (seg["segment_id"], token))
    record("ACRONYMS", "warning", not acronym_issues,
           "; ".join(acronym_issues[:8]) if acronym_issues else "acronyms carried into the target",
           sorted({x.split()[0] for x in acronym_issues}))

    undecided = [e["id"] for e in glossary["entries"]
                 if e["status"] == "proposed" and not e.get("target")]
    record("GLOSSARY_PROPOSED", "warning", not undecided,
           "%d proposed term(s) still without a target: %s" % (len(undecided), ",".join(undecided[:10]))
           if undecided else "every proposed term has a target or was dropped", [])

    uncertain = []
    for seg in seg_rows:
        note = (seg.get("notes") or "").strip()
        if note.upper().startswith("UNCERTAIN"):
            uncertain.append({"segment_id": seg["segment_id"], "note": note})

    errors = [c for c in checks if c["severity"] == "error" and c["status"] == "fail"]
    warnings = [c for c in checks if c["severity"] == "warning" and c["status"] == "fail"]
    stats = {
        "segments": len(seg_rows),
        "translated": sum(1 for s in seg_rows if s["status"] != "missing"),
        "source_chars": sum(len(b["text"]) for b in src_blocks),
        "target_chars": sum(len(s["target"]) for s in seg_rows),
        "locked_terms": len(locked),
        "term_occurrences_checked": term_checked,
        "uncertain_items": len(uncertain),
    }
    report = {
        "case_id": source.get("case_id", ""),
        "passed": not errors,
        "strict_passed": not errors and not warnings,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "checks": checks,
        "stats": stats,
        "uncertain": uncertain,
    }
    T.write_json(args.out, report)

    print("AUDIT: %s — %d errors, %d warnings (%d segments, %d chars)"
          % ("PASS" if report["passed"] else "FAIL", len(errors), len(warnings),
             stats["segments"], stats["target_chars"]))
    for check in errors + warnings:
        print("  [%s] %-18s %s" % (check["severity"], check["id"], check["detail"][:160]))
    if args.strict and warnings:
        return 1
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
