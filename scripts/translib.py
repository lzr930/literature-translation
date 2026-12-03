# -*- coding: utf-8 -*-
"""Shared primitives for the literature-translation skill.

Standard library only. Every function here is deterministic: the same source
text and the same glossary always produce byte-identical intermediate files,
which is what makes the audit report reproducible.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections import Counter

VERSION = "1.0.1"

PLACEHOLDER_RE = re.compile(r"⟦(S\d{2,})⟧")

# Ordered: earlier patterns win, later ones never see masked text.
DEFAULT_PATTERNS = [
    {"id": "display_math", "label": "equation", "regex": r"\$\$[\s\S]{1,600}?\$\$"},
    {"id": "inline_math", "label": "equation", "regex": r"(?<!\\)\$[^$\n]{1,200}\$"},
    {"id": "latex_cite", "label": "citation", "regex": r"\\cite[a-zA-Z]*\{[^}]{0,200}\}"},
    {"id": "bracket_cite", "label": "citation", "regex": r"\[\d{1,3}(?:\s*[-,–]\s*\d{1,3})*\]"},
    {"id": "author_year", "label": "citation",
     "regex": r"\([A-Z][A-Za-z\-']+(?:\s+(?:et\s+al\.|and\s+[A-Z][A-Za-z\-']+))?,?\s+(?:19|20)\d{2}[a-z]?\)"},
    {"id": "crossref", "label": "crossref",
     "regex": r"\b(?:Fig(?:ure)?s?\.?|Tables?|Tab\.|Eqs?\.?|Equations?|Sections?|Sec\.|Supplementary\s+(?:Fig(?:ure)?|Table)\.?)\s*\d+[A-Za-z]?(?:\s?\([a-z0-9]\))?(?:\s?(?:and|,|–|-)\s?\d+[A-Za-z]?)?"},
    {"id": "doi", "label": "doi", "regex": r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b"},
    {"id": "url", "label": "url", "regex": r"https?://[^\s)\]>]+"},
    {"id": "pvalue", "label": "statistic", "regex": r"\b(?:\bp\s?[<>=≤≥]\s?0?\.\d+|\b95%\s?CI\b|\bn\s?=\s?\d+)"},
    {"id": "number_unit", "label": "quantity",
     "regex": r"(?<![\w.])[−+\-]?\d+(?:[.,]\d+)?(?:\s?[x×]\s?10\^?[−+\-]?\d+)?\s?"
              r"(?:%|‰|°C|K|Pa|kPa|MPa|GPa|nm|µm|μm|mm|cm|m|km|nL|µL|μL|mL|L|ng|µg|μg|mg|g|kg|"
              r"mol|mmol|µmol|μmol|nM|µM|μM|mM|M|Hz|kHz|MHz|GHz|s|ms|µs|μs|min|h|d|eV|keV|MeV|GeV|"
              r"W|kW|mW|V|mV|A|mA|Ω|ohm|rpm|Da|kDa|bp|kb|wt%|at%|vol%|at\.%|wt\.%)"
              r"(?:[23](?:\/(?:g|kg|L|mL|mol))?)?(?![A-Za-z])"},
    {"id": "pure_number", "label": "number", "regex": r"(?<![\w.])[−+\-]?\d+(?:\.\d+)?(?![\w.])"},
]

STOPWORDS = set("""
a an the of and or in on at to for from by with without into onto over under
is are was were be been being this that these those as such than then thus
we our their its it they them which who whom whose can could may might must
should shall will would do does did not no nor but if while where when how
using used use show shows shown found observed reported however moreover
also both each other more most less least very well between among within
""".split())

IMAGE_EXT = {".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image"}


# ---------------------------------------------------------------- text basics

def read_text(path: str) -> str:
    """Read UTF-8 with a GB18030 fallback, strip a BOM, normalise newlines."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2 or None, sort_keys=False)
        fh.write("\n")


def read_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_rows(path: str):
    """Read rows from a JSON array, a wrapper object, or a legacy JSONL file.

    Shipped artifacts are JSON arrays: the submission precheck rejects .jsonl as
    an unsupported Skill resource (the --outputs tree is copied into both
    outputs/ and results/, so one bad file is reported twice). JSONL stays
    readable because models and older intermediate files still emit it.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if not text.strip():
        return []
    if text.lstrip()[0] in "[{":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for key in ("rows", "translations", "segments", "items", "data"):
                if isinstance(obj.get(key), list):
                    return obj[key]
            return [obj]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def write_rows(path: str, rows) -> None:
    """Write a JSON array. The only writer format the platform accepts."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(list(rows), fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# Backwards-compatible names for callers written against the JSONL API.
read_jsonl = read_rows
write_jsonl = write_rows


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def display_path(path: str) -> str:
    """Portable path for reports: relative to cwd when possible, else the basename.

    Absolute author paths must never leak into result.json: a reviewer on another
    machine cannot resolve them and cannot tell a real input from a local fixture.
    """
    try:
        rel = os.path.relpath(os.path.abspath(path), os.getcwd())
    except (ValueError, OSError):
        return os.path.basename(path)
    if rel.startswith(".."):
        return os.path.basename(path)
    return rel.replace(os.sep, "/")


def cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    letters = sum(1 for ch in text if ch.isalpha())
    return cjk / letters if letters else 0.0


def guess_language(text: str) -> str:
    ratio = cjk_ratio(text)
    if ratio > 0.5:
        return "zh"
    if ratio > 0.15:
        return "mixed"
    return "en"


def normalise_space(text: str) -> str:
    return re.sub(r"[ \t\u00a0]+", " ", text).strip()


def sentence_count(text: str) -> int:
    """Count sentence-final marks; CJK marks split without needing a space."""
    stripped = normalise_space(text)
    if not stripped:
        return 0
    parts = re.split(r"(?<=[。！？])|(?<=[.!?])(?=\s|$)", stripped)
    parts = [p for p in parts if p.strip()]
    return max(1, len(parts))


# ------------------------------------------------------------------- blocks

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d{1,2}[.)])\s+")
TABLE_RE = re.compile(r"^\s*\|.*\|\s*$")
CAPTION_RE = re.compile(r"^\s*(?:Figure|Fig\.?|Table|Tab\.|Scheme)\s*\d+", re.I)


def split_blocks(text: str):
    """Split markdown/plain text into ordered, individually addressable blocks.

    Every block gets a stable id (B001...). `translatable` is independent of the
    id so that equations and code still occupy a position in the alignment.
    """
    lines = text.split("\n")
    blocks = []
    i = 0
    n = len(lines)

    def add(kind, body, extra=None):
        block = {
            "id": "B%03d" % (len(blocks) + 1),
            "type": kind,
            "text": body.strip("\n"),
            "translatable": kind not in ("code", "equation"),
        }
        if extra:
            block.update(extra)
        blocks.append(block)

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        if line.strip().startswith("```"):
            fence = line.strip()[:3]
            body = [line]
            i += 1
            while i < n and not lines[i].strip().startswith(fence):
                body.append(lines[i])
                i += 1
            if i < n:
                body.append(lines[i])
                i += 1
            add("code", "\n".join(body))
            continue

        m = HEADING_RE.match(line)
        if m:
            add("heading", line, {"level": len(m.group(1))})
            i += 1
            continue

        if line.strip().startswith("$$"):
            body = [line]
            if line.strip().count("$$") < 2:
                i += 1
                while i < n:
                    body.append(lines[i])
                    if "$$" in lines[i]:
                        break
                    i += 1
            i += 1
            add("equation", "\n".join(body))
            continue

        if TABLE_RE.match(line):
            body = []
            while i < n and TABLE_RE.match(lines[i]):
                body.append(lines[i])
                i += 1
            add("table", "\n".join(body), {"rows": len(body)})
            continue

        if LIST_RE.match(line):
            body = [line]
            i += 1
            while i < n and lines[i].strip() and not (
                HEADING_RE.match(lines[i]) or TABLE_RE.match(lines[i])
                or LIST_RE.match(lines[i]) or lines[i].strip().startswith("```")
            ):
                body.append(lines[i])
                i += 1
            add("list_item", "\n".join(body))
            continue

        if CAPTION_RE.match(line):
            body = [line]
            i += 1
            while i < n and lines[i].strip() and not HEADING_RE.match(lines[i]):
                body.append(lines[i])
                i += 1
            add("caption", "\n".join(body))
            continue

        body = [line]
        i += 1
        while i < n and lines[i].strip() and not (
            HEADING_RE.match(lines[i]) or TABLE_RE.match(lines[i])
            or LIST_RE.match(lines[i]) or lines[i].strip().startswith("```")
            or CAPTION_RE.match(lines[i]) or lines[i].strip().startswith("$$")
        ):
            body.append(lines[i])
            i += 1
        add("para", "\n".join(body))

    for block in blocks:
        block["sentences"] = sentence_count(block["text"]) if block["translatable"] else 0
    return blocks


# --------------------------------------------------------------- protection

def compile_patterns(patterns):
    compiled = []
    for item in patterns:
        compiled.append((item["id"], item["label"], re.compile(item["regex"], re.M)))
    return compiled


def protect_text(text: str, compiled, start_index: int = 1):
    """Mask non-translatable spans with ⟦Sxx⟧ placeholders.

    Returns (masked_text, spans). Spans keep the original surface form and its
    category, which is what the audit later compares against the translated
    segment after restoration.
    """
    spans = []
    masked = text
    counter = start_index

    def repl(label):
        nonlocal counter
        def _inner(match):
            nonlocal counter
            ph = "⟦S%02d⟧" % counter
            counter += 1
            spans.append({"placeholder": ph, "label": label, "text": match.group(0)})
            return ph
        return _inner

    for _pid, label, rx in compiled:
        masked = rx.sub(repl(label), masked)
    return masked, spans


def restore_text(masked: str, spans):
    """Put every protected span back; report placeholders that went missing."""
    by_id = {s["placeholder"].strip("⟦⟧"): s for s in spans}
    seen = Counter(PLACEHOLDER_RE.findall(masked))
    missing = [sid for sid in by_id if seen.get(sid, 0) == 0]
    duplicated = sorted(sid for sid, count in seen.items() if count > 1)
    unknown = sorted(sid for sid in seen if sid not in by_id)

    restored = masked
    for span in by_id.values():
        restored = restored.replace(span["placeholder"], span["text"])

    # Any placeholder the model invented stays visible so audit can flag it.
    return restored, {
        "missing": ["⟦%s⟧" % s for s in missing],
        "duplicated": ["⟦%s⟧" % s for s in duplicated],
        "unknown": ["⟦%s⟧" % s for s in unknown],
        "expected": len(by_id),
        "seen": sum(seen.values()),
    }


# ------------------------------------------------------------------ metrics

NUMBER_RE = re.compile(r"[−+\-]?\d+(?:[.,]\d+)?")


def numbers(text: str):
    """Normalised numeric surface forms, in reading order."""
    out = []
    for raw in NUMBER_RE.findall(text or ""):
        value = raw.replace("−", "-").replace(",", "")
        out.append(value)
    return out


def number_counter(text: str):
    return Counter(numbers(text))


def citations(text: str):
    out = re.findall(r"\\cite[a-zA-Z]*\{([^}]*)\}", text or "")
    out += re.findall(r"\[(\d{1,3}(?:\s*[-,–]\s*\d{1,3})*)\]", text or "")
    flat = []
    for item in out:
        for part in re.split(r"[,;]", item):
            part = part.strip()
            if not part:
                continue
            m = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", part)
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                if 0 < hi - lo <= 30:
                    flat.extend(str(x) for x in range(lo, hi + 1))
                    continue
            flat.append(part)
    return flat


def crossrefs(text: str):
    return [normalise_space(m.group(0)).lower()
            for m in re.finditer(r"\b(?:fig(?:ure)?s?\.?|tables?|tab\.|eqs?\.?|equations?|sections?|sec\.)\s*\d+[a-z]?",
                                 text or "", re.I)]


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text or "")


def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "")
