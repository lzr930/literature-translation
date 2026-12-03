#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal JSON-Schema validator for the three ARM schemas vendored in schemas/.

Supports the keyword subset those schemas actually use: type, required, properties,
items, enum, minItems, minimum, additionalProperties=false. No third-party deps.
Exit 0 only when arm_manifest.json, characterization.json and every trace row validate.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMAS = os.path.join(ROOT, "schemas")
REPORT = os.path.join(ROOT, "results", "arm-validation.json")

TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}


def check(value, schema, path, errors, defs=None):
    if not isinstance(schema, dict):
        return
    if "$ref" in schema and defs:
        ref = schema["$ref"].split("/")[-1]
        check(value, defs.get(ref, {}), path, errors, defs)
        return

    expected = schema.get("type")
    if expected:
        names = expected if isinstance(expected, list) else [expected]
        py = tuple(TYPES[n] for n in names if n in TYPES)
        ok = isinstance(value, py)
        if isinstance(value, bool) and "boolean" not in names:
            ok = False
        if isinstance(value, int) and not isinstance(value, bool) and "integer" in names:
            ok = True
        if not ok:
            errors.append("%s: expected %s, got %s" % (path or "$", "/".join(names), type(value).__name__))
            return

    if "enum" in schema and value not in schema["enum"]:
        errors.append("%s: %r not in enum %s" % (path or "$", value, schema["enum"]))

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append("%s: shorter than %d" % (path or "$", schema["minLength"]))

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append("%s: %r < minimum %r" % (path or "$", value, schema["minimum"]))

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append("%s: fewer than %d items" % (path or "$", schema["minItems"]))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(value):
                check(item, item_schema, "%s[%d]" % (path, i), errors, defs)

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append("%s: missing required %r" % (path or "$", key))
        props = schema.get("properties", {})
        for key, sub in props.items():
            if key in value:
                check(value[key], sub, "%s.%s" % (path, key) if path else key, errors, defs)
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(props))
            if extra:
                errors.append("%s: unexpected keys %s" % (path or "$", extra))


def load(name):
    with open(os.path.join(SCHEMAS, name), encoding="utf-8") as fh:
        return json.load(fh)


def main():
    results = {}
    errors = []

    manifest_schema = load("arm-manifest-v1.json")
    with open(os.path.join(ROOT, "arm_manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    e = []
    check(manifest, manifest_schema, "arm_manifest", e, manifest_schema.get("$defs"))
    results["arm_manifest.json"] = {"errors": e, "ok": not e}
    errors += e

    char_schema = load("characterization-v1.json")
    with open(os.path.join(ROOT, "characterization.json"), encoding="utf-8") as fh:
        char = json.load(fh)
    e = []
    check(char, char_schema, "characterization", e, char_schema.get("$defs"))
    results["characterization.json"] = {"errors": e, "ok": not e}
    errors += e

    step_schema = load("trace-step-v1.json")
    trace_errors = []
    rows = 0
    call_ids = {}
    result_ids = set()
    with open(os.path.join(ROOT, "trace", "trace.jsonl"), encoding="utf-8") as fh:
        for no, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            rows += 1
            try:
                row = json.loads(line)
            except Exception as exc:
                trace_errors.append("line %d: invalid JSON (%s)" % (no, exc))
                continue
            e = []
            check(row, step_schema, "trace[%d]" % no, e, step_schema.get("$defs"))
            trace_errors += e
            if row.get("step_type") == "tool_call":
                if not row.get("tool_call_id") or not row.get("tool_name"):
                    trace_errors.append("line %d: tool_call needs tool_call_id and tool_name" % no)
                call_ids[row.get("tool_call_id")] = no
            elif row.get("step_type") == "tool_result":
                cid = row.get("tool_call_id")
                if not cid:
                    trace_errors.append("line %d: tool_result needs tool_call_id" % no)
                elif cid not in call_ids:
                    trace_errors.append("line %d: tool_result %r has no matching tool_call" % (no, cid))
                result_ids.add(cid)
    for cid, no in call_ids.items():
        if cid not in result_ids:
            trace_errors.append("line %d: tool_call %r has no tool_result" % (no, cid))
    results["trace/trace.jsonl"] = {"rows": rows, "errors": trace_errors, "ok": not trace_errors}
    errors += trace_errors

    report = {"result": "PASS" if not errors else "FAIL", "files": results, "error_count": len(errors)}
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    for name, r in results.items():
        print("%-28s %s" % (name, "ok" if r["ok"] else "FAIL"))
        for msg in r["errors"][:10]:
            print("    -", msg)
    print("ARM SCHEMA RESULT:", report["result"])
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
