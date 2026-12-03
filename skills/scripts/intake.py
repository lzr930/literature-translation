# -*- coding: utf-8 -*-
"""Step 1 — read the case material and cut it into addressable blocks.

    python scripts/intake.py --input case.md --out work --case-id case-01

Writes work/source.json, work/segments.jsonl and work/intake-report.json.
Refuses to guess: a PDF without an extractable text layer is reported as a
failure with a reason, never silently treated as empty text.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translib as T  # noqa: E402


def pdf_to_text(path: str):
    """Best-effort text layer extraction. Returns (text, method, warning)."""
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                capture_output=True, timeout=120,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.decode("utf-8", "replace"), "pdftotext", None
        except Exception as exc:  # pragma: no cover - environment dependent
            pass
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(path)
        pages = [(page.extract_text() or "") for page in reader.pages]
        text = "\n\n".join(pages)
        if text.strip():
            return text, "pypdf", None
        return "", "pypdf", "PDF has no extractable text layer (scanned image?)"
    except Exception as exc:
        return "", "none", "no PDF text extractor available: %s" % exc


def load_material(path: str):
    ext = os.path.splitext(path)[1].lower()
    warnings = []
    if ext == ".pdf":
        text, method, warning = pdf_to_text(path)
        if warning:
            warnings.append(warning)
        if not text.strip():
            return "", method, warnings
        return text, method, warnings
    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        return "", "none", ["image input needs OCR; this skill does not fabricate text from pixels"]
    return T.read_text(path), "text", warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Split a case document into blocks.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="work")
    ap.add_argument("--case-id", default="")
    ap.add_argument("--source-lang", default="auto", choices=["auto", "en", "zh"])
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    raw, method, warnings = load_material(args.input)
    case_id = args.case_id or os.path.splitext(os.path.basename(args.input))[0]

    if not raw.strip():
        report = {
            "case_id": case_id,
            "status": "failed",
            "reason": warnings[0] if warnings else "input has no text",
            "input": args.input,
            "extractor": method,
            "warnings": warnings,
        }
        T.write_json(os.path.join(args.out, "intake-report.json"), report)
        print("INTAKE: FAILED — %s" % report["reason"])
        return 2

    if "⟦S" in raw:
        warnings.append("source already contains ⟦Sxx⟧-shaped text; placeholders may collide")

    blocks = T.split_blocks(raw)
    translatable = [b for b in blocks if b["translatable"]]

    for block in blocks:
        block["source_sha256"] = T.sha256_text(block["text"])

    language = args.source_lang if args.source_lang != "auto" else T.guess_language(raw)
    total_chars = sum(len(b["text"]) for b in blocks)

    source = {
        "case_id": case_id,
        "input_path": T.display_path(args.input),
        "input_sha256": T.sha256_file(args.input),
        "extractor": method,
        "language": language,
        "char_count": total_chars,
        "block_count": len(blocks),
        "translatable_count": len(translatable),
        "blocks": blocks,
    }
    T.write_json(os.path.join(args.out, "source.json"), source)

    segments = []
    for index, block in enumerate(translatable, 1):
        segments.append({
            "segment_id": "P%03d" % index,
            "block_id": block["id"],
            "type": block["type"],
            "level": block.get("level", 0),
            "text": block["text"],
            "sentences": block.get("sentences", 0),
            "chars": len(block["text"]),
            "sha256": block["source_sha256"],
        })
    T.write_jsonl(os.path.join(args.out, "segments.jsonl"), segments)

    counts = {}
    for block in blocks:
        counts[block["type"]] = counts.get(block["type"], 0) + 1

    if total_chars < 200:
        warnings.append("short input (%d chars): results are a smoke test, not a paper-scale translation" % total_chars)
    if language == "mixed":
        warnings.append("source mixes CJK and Latin script; confirm the intended translation direction")
    if counts.get("table"):
        warnings.append("%d table block(s): cell alignment is checked by column count only" % counts["table"])
    if not translatable:
        warnings.append("no translatable blocks found")

    report = {
        "case_id": case_id,
        "status": "ok" if translatable else "failed",
        "input": args.input,
        "extractor": method,
        "language": language,
        "chars": total_chars,
        "blocks": len(blocks),
        "translatable_blocks": len(translatable),
        "block_types": counts,
        "warnings": warnings,
    }
    T.write_json(os.path.join(args.out, "intake-report.json"), report)

    print("INTAKE: %s — %d blocks (%d translatable), %d chars, lang=%s"
          % (report["status"], len(blocks), len(translatable), total_chars, language))
    for warning in warnings:
        print("  warning: %s" % warning)
    return 0 if translatable else 2


if __name__ == "__main__":
    raise SystemExit(main())
