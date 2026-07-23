#!/usr/bin/env python3
"""Compile a routing specification into a line-oriented evaluation fixture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from validate_routing_spec import load_json, validate


def compile_cases(spec: dict[str, Any]) -> list[dict[str, Any]]:
    target = spec["name"]
    tests = spec["routing_tests"]
    records: list[dict[str, Any]] = []
    counters: dict[str, int] = {}

    for category in ("positive", "negative", "confusable", "composition"):
        for case in tests[category]:
            counters[category] = counters.get(category, 0) + 1
            record: dict[str, Any] = {
                "id": f"{target}-{category}-{counters[category]:03d}",
                "category": category,
                "prompt": case["prompt"],
                "target_skill": target,
            }
            if category == "positive":
                record["expected"] = {"decision": "select", "skills": [target]}
            elif category == "negative":
                alternative = case["alternative"]
                skills = [] if alternative in ("no-skill", "none", "other-skill-or-no-skill") else [alternative]
                record["expected"] = {"decision": "reject", "skills": skills}
            elif category == "confusable":
                decision = case["expected"]
                record["neighbor"] = case["neighbor"]
                record["expected"] = {
                    "decision": decision,
                    "skills": [target] if decision == "select" else [case["neighbor"]],
                }
            else:
                record["expected"] = {
                    "decision": "compose",
                    "primary": case["primary"],
                    "supporting": case["supporting"],
                }
            records.append(record)
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--output", type=Path, help="write JSONL here; stdout when omitted")
    args = parser.parse_args()

    try:
        spec = load_json(args.spec)
        errors, warnings = validate(spec)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    records = compile_cases(spec)
    content = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
        print(f"WROTE {len(records)} cases to {args.output}")
    else:
        sys.stdout.write(content)
    return 0


if __name__ == "__main__":
    sys.exit(main())
