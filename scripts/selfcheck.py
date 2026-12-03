# -*- coding: utf-8 -*-
"""Regression gate for literature-translation.

    python scripts/selfcheck.py

Runs the real CLI scripts over shipped fixtures, then feeds deliberately broken
translations through the audit to prove the checks actually fire. Prints
`SELFCHECK: N checks, M failed` and exits non-zero on any failure.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SCRIPTS)
import translib as T  # noqa: E402

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print("  %-38s %s%s" % (name, "ok" if ok else "FAIL", (" — " + detail) if detail and not ok else ""))


def run(script, *args):
    cmd = [sys.executable, os.path.join(SCRIPTS, script)] + list(args)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def load_rows(path):
    return T.read_rows(path)


def save_rows(path, rows):
    T.write_rows(path, rows)
    return path


def mutate(rows, seg_id, fn):
    out = []
    for row in rows:
        if row["id"] == seg_id:
            row = dict(row)
            row["target"] = fn(row["target"])
        out.append(row)
    return out


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="lit-trans-")
    try:
        # ---------------------------------------------------------- assets
        patterns = T.read_json(os.path.join(ROOT, "assets", "protected-patterns.json"))["patterns"]
        defaults = T.DEFAULT_PATTERNS
        check("patterns.json == translib defaults",
              [p["regex"] for p in patterns] == [p["regex"] for p in defaults],
              "pattern drift between asset and code")
        check("pattern count >= 10", len(patterns) >= 10, str(len(patterns)))

        seed = T.read_json(os.path.join(ROOT, "assets", "glossary-seed.json"))["entries"]
        check("seed glossary >= 60 entries", len(seed) >= 60, str(len(seed)))
        check("seed targets are non-empty", all(e.get("target") for e in seed))
        check("seed sources unique", len({e["source"].lower() for e in seed}) == len(seed))

        # ------------------------------------------------------ case A flow
        wa = os.path.join(tmp, "a")
        code, out = run("intake.py", "--input", os.path.join(FIXTURES, "case-a.md"),
                        "--out", wa, "--case-id", "case-a")
        check("intake case-a exits 0", code == 0, out[-200:])
        source = T.read_json(os.path.join(wa, "source.json"))
        check("case-a has 5 blocks", source["block_count"] == 5, str(source["block_count"]))
        check("case-a language detected as en", source["language"] == "en", source["language"])
        segs = T.read_jsonl(os.path.join(wa, "segments.json"))
        check("segments are P001..P005", [s["segment_id"] for s in segs] == ["P%03d" % i for i in range(1, 6)])
        check("every block has a sha256", all(len(b.get("source_sha256", "")) == 64 for b in source["blocks"]))

        code, out = run("extract_terms.py", "--source", os.path.join(wa, "source.json"),
                        "--glossary", os.path.join(ROOT, "assets", "glossary-seed.json"),
                        "--out", os.path.join(wa, "glossary.json"))
        check("extract_terms exits 0", code == 0, out[-200:])
        glossary = T.read_json(os.path.join(wa, "glossary.json"))
        ids = [e["id"] for e in glossary["entries"]]
        check("glossary ids unique", len(ids) == len(set(ids)))
        check("locked terms all have targets",
              all(e["target"] for e in glossary["entries"] if e["status"] == "locked"))
        check("glossary csv written", os.path.exists(os.path.join(wa, "glossary.csv")))

        code, out = run("protect.py", "--source", os.path.join(wa, "source.json"),
                        "--patterns", os.path.join(ROOT, "assets", "protected-patterns.json"),
                        "--out", os.path.join(wa, "protected.json"),
                        "--report", os.path.join(wa, "protection-report.json"))
        check("protect case-a exits 0", code == 0, out[-200:])
        protected = T.read_json(os.path.join(wa, "protected.json"))
        placeholders = [s["placeholder"] for seg in protected["segments"] for s in seg["spans"]]
        check("placeholders are unique", len(placeholders) == len(set(placeholders)))
        check("citation+quantity+crossref protected",
              all(k in protected["totals"] for k in ("citation", "quantity", "crossref")),
              str(protected["totals"]))
        check("protected digits removed from mask",
              "62.3" not in protected["segments"][2]["masked"])

        # determinism: same source, second run, same masked bytes
        wb = os.path.join(tmp, "a2")
        run("intake.py", "--input", os.path.join(FIXTURES, "case-a.md"), "--out", wb, "--case-id", "case-a")
        run("protect.py", "--source", os.path.join(wb, "source.json"),
            "--patterns", os.path.join(ROOT, "assets", "protected-patterns.json"),
            "--out", os.path.join(wb, "protected.json"))
        second = T.read_json(os.path.join(wb, "protected.json"))
        check("protection is deterministic",
              [s["masked"] for s in protected["segments"]] == [s["masked"] for s in second["segments"]])

        # render prompt
        code, out = run("render_prompt.py", "--protected", os.path.join(wa, "protected.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--segments", "all", "--out", os.path.join(wa, "prompts"))
        check("render_prompt exits 0", code == 0, out[-200:])
        prompt_files = sorted(os.listdir(os.path.join(wa, "prompts")))
        check("prompt file produced", len(prompt_files) == 1, str(prompt_files))
        prompt_text = open(os.path.join(wa, "prompts", prompt_files[0]), encoding="utf-8").read()
        check("prompt carries placeholders", "⟦S11⟧" in prompt_text)
        check("prompt carries locked glossary", "透射电子显微镜" in prompt_text or "薄膜" in prompt_text)
        check("prompt does not leak a finished translation", "退火温度对" not in prompt_text)

        # valid translation
        trans = os.path.join(FIXTURES, "case-a.translations.json")
        code, out = run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
                        "--translations", trans, "--out", os.path.join(wa, "applied.json"))
        check("apply valid exits 0", code == 0, out[-200:])
        applied = T.read_json(os.path.join(wa, "applied.json"))
        check("5/5 segments applied", applied["stats"]["translated"] == 5, str(applied["stats"]))

        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(wa, "applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(wa, "qa-report.json"))
        check("valid translation audits clean", code == 0, out[-300:])
        qa = T.read_json(os.path.join(wa, "qa-report.json"))
        check("audit reports zero errors", qa["error_count"] == 0, str(qa["error_count"]))

        code, out = run("assemble.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(wa, "applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--qa", os.path.join(wa, "qa-report.json"),
                        "--out", os.path.join(wa, "output"))
        check("assemble exits 0", code == 0, out[-200:])
        result = T.read_json(os.path.join(wa, "output", "result.json"))
        check("result status success", result["status"] == "success", result["status"])
        check("result has 5 segments", len(result["segments"]) == 5, str(len(result["segments"])))
        check("result target has no raw placeholders",
              not any("⟦S" in s["target"] for s in result["segments"]))
        check("result keeps case_id", result["case_id"] == "case-a", result["case_id"])
        check("bilingual.md written", os.path.exists(os.path.join(wa, "output", "bilingual.md")))
        align_rows = list(csv.reader(open(os.path.join(wa, "output", "alignment.csv"), encoding="utf-8")))
        check("alignment.csv has header + 5 rows", len(align_rows) == 6, len(align_rows))
        check("alignment.csv keeps five columns", all(len(r) == 5 for r in align_rows), [len(r) for r in align_rows])
        check("source_chars is counted", result["stats"]["source_chars"] > 0,
              str(result["stats"]["source_chars"]))
        recorded = result["source"]["path"]
        check("result path is portable",
              not os.path.isabs(recorded) and ":" not in recorded and "\\" not in recorded,
              recorded)

        # ---------------------------------------------------- negative cases
        base_rows = load_rows(trans)

        rows = mutate(base_rows, "P003", lambda s: s.replace("⟦S13⟧", "⟦S13⟧0"))
        path = save_rows(os.path.join(tmp, "bad-number.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-number-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-number-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-number-qa.json"))
        check("changed number is an error", code == 1 and "NUMBERS" in out)

        rows = mutate(base_rows, "P003", lambda s: s.replace("比表面积", "比表面"))
        path = save_rows(os.path.join(tmp, "bad-term.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-term-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-term-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-term-qa.json"))
        check("variant of locked term is an error", code == 1 and "GLOSSARY_LOCKED" in out)

        rows = mutate(base_rows, "P003", lambda s: s.replace("⟦S02⟧", ""))
        path = save_rows(os.path.join(tmp, "bad-ph.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-ph-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-ph-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-ph-qa.json"))
        check("dropped placeholder is an error", code == 1 and "PLACEHOLDER" in out)

        rows = mutate(base_rows, "P003", lambda s: s + "⟦S99⟧")
        path = save_rows(os.path.join(tmp, "bad-unknown.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-unknown-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-unknown-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-unknown-qa.json"))
        check("invented placeholder is an error", code == 1 and "PLACEHOLDER" in out)

        rows = [r for r in base_rows if r["id"] != "P005"]
        path = save_rows(os.path.join(tmp, "bad-missing.json"), rows)
        code, _ = run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
                      "--translations", path, "--out", os.path.join(tmp, "bad-missing-applied.json"))
        check("missing segment makes apply exit 1", code == 1)
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-missing-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-missing-qa.json"))
        check("missing segment is a coverage error", code == 1 and "COVERAGE" in out)

        rows = base_rows + [dict(base_rows[0])]
        path = save_rows(os.path.join(tmp, "dup.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "dup-applied.json"))
        dup = T.read_json(os.path.join(tmp, "dup-applied.json"))
        check("duplicate id is reported", "P001" in dup["stats"]["duplicates"], str(dup["stats"]["duplicates"]))

        rows = mutate(base_rows, "P002", lambda s: "## Abstract")
        path = save_rows(os.path.join(tmp, "bad-untrans.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wa, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-untrans-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wa, "source.json"),
                        "--applied", os.path.join(tmp, "bad-untrans-applied.json"),
                        "--glossary", os.path.join(wa, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-untrans-qa.json"))
        check("untranslated segment is an error", code == 1 and "UNTRANSLATED" in out)

        # ------------------------------------------------------ case B flow
        wc = os.path.join(tmp, "b")
        run("intake.py", "--input", os.path.join(FIXTURES, "case-b.md"),
            "--out", wc, "--case-id", "case-b")
        source_b = T.read_json(os.path.join(wc, "source.json"))
        types = [b["type"] for b in source_b["blocks"]]
        check("case-b contains a table", "table" in types, str(types))
        check("case-b equation is not translatable",
              any(b["type"] == "equation" and not b["translatable"] for b in source_b["blocks"]))
        run("extract_terms.py", "--source", os.path.join(wc, "source.json"),
            "--glossary", os.path.join(ROOT, "assets", "glossary-seed.json"),
            "--out", os.path.join(wc, "glossary.json"))
        run("protect.py", "--source", os.path.join(wc, "source.json"),
            "--patterns", os.path.join(ROOT, "assets", "protected-patterns.json"),
            "--out", os.path.join(wc, "protected.json"))
        code, out = run("apply_translation.py", "--protected", os.path.join(wc, "protected.json"),
                        "--translations", os.path.join(FIXTURES, "case-b.translations.json"),
                        "--out", os.path.join(wc, "applied.json"))
        check("case-b applies cleanly", code == 0, out[-200:])
        code, out = run("audit.py", "--source", os.path.join(wc, "source.json"),
                        "--applied", os.path.join(wc, "applied.json"),
                        "--glossary", os.path.join(wc, "glossary.json"),
                        "--out", os.path.join(wc, "qa-report.json"))
        check("case-b audits clean", code == 0, out[-300:])

        rows = mutate(load_rows(os.path.join(FIXTURES, "case-b.translations.json")),
                      "P005", lambda s: "\n".join(s.split("\n")[:-1]))
        path = save_rows(os.path.join(tmp, "bad-table.json"), rows)
        run("apply_translation.py", "--protected", os.path.join(wc, "protected.json"),
            "--translations", path, "--out", os.path.join(tmp, "bad-table-applied.json"))
        code, out = run("audit.py", "--source", os.path.join(wc, "source.json"),
                        "--applied", os.path.join(tmp, "bad-table-applied.json"),
                        "--glossary", os.path.join(wc, "glossary.json"),
                        "--out", os.path.join(tmp, "bad-table-qa.json"))
        check("dropped table row is an error", code == 1 and "TABLE_SHAPE" in out)

        # -------------------------------------------------------- primitives
        check("sentence_count english", T.sentence_count("A. B. C.") == 3, str(T.sentence_count("A. B. C.")))
        check("sentence_count chinese", T.sentence_count("甲。乙。丙。") == 3, str(T.sentence_count("甲。乙。丙。")))
        check("citation ranges expand", T.citations("[3-5]") == ["3", "4", "5"], str(T.citations("[3-5]")))
        check("numbers normalise minus", T.numbers("−1.5") == ["-1.5"], str(T.numbers("−1.5")))
        check("guess_language zh", T.guess_language("本文报道了一种新方法。") == "zh")

        gb = os.path.join(tmp, "gb.txt")
        with open(gb, "wb") as fh:
            fh.write("中文编码测试。".encode("gb18030"))
        check("gb18030 fallback", T.read_text(gb).startswith("中文"), T.read_text(gb)[:20])

        empty = os.path.join(tmp, "empty.txt")
        open(empty, "w", encoding="utf-8").close()
        code, out = run("intake.py", "--input", empty, "--out", os.path.join(tmp, "empty-out"))
        check("empty input fails honestly", code == 2 and "FAILED" in out, out[-120:])

        # ------------------------------------------------------------- report
        failed = [c for c in CHECKS if not c[1]]
        print()
        print("SELFCHECK: %d checks, %d failed" % (len(CHECKS), len(failed)))
        if failed:
            for name, _ok, detail in failed:
                print("  - %s %s" % (name, detail))
            return 1
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
