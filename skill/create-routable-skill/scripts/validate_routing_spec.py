#!/usr/bin/env python3
"""Validate the routing contract used to create a Codex skill."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TRIGGER_MARKERS = ("use", "when", "for ", "适用", "用于", "当用户", "需要")
EXCLUSION_MARKERS = ("do not", "don't", "not use", "不用于", "不要用于", "不适用", "不负责", "除外")


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("top-level JSON value must be an object")
    return value


def nonempty_strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)


def validate(spec: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    mode = spec.get("mode")
    if mode not in ("create", "update"):
        errors.append("mode must be create or update")
    existing_path = spec.get("existing_skill_path")
    if mode == "update" and (not isinstance(existing_path, str) or not existing_path.strip()):
        errors.append("existing_skill_path must be a non-empty string in update mode")
    if mode == "create" and existing_path not in (None, ""):
        errors.append("existing_skill_path must be null or empty in create mode")

    name = spec.get("name")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name) or len(name) > 64:
        errors.append("name must be <=64 characters of lowercase letters, digits, and single hyphens")

    purpose = spec.get("purpose")
    if not isinstance(purpose, str) or not purpose.strip():
        errors.append("purpose must be a non-empty string")

    description = spec.get("description")
    if not isinstance(description, str) or not (40 <= len(description.strip()) <= 1200):
        errors.append("description must be a single string between 40 and 1200 characters")
    elif "\n" in description:
        errors.append("description must be a single-line YAML-compatible scalar")
    else:
        lowered = description.casefold()
        if not any(marker in lowered for marker in TRIGGER_MARKERS):
            errors.append("description must contain an explicit use/trigger clause")
        if not any(marker in lowered for marker in EXCLUSION_MARKERS):
            errors.append("description must contain an explicit exclusion clause")

    for field, minimum in (("triggers", 3), ("exclusions", 3)):
        value = spec.get(field)
        if not nonempty_strings(value) or len(value) < minimum:
            errors.append(f"{field} must contain at least {minimum} non-empty strings")
        elif len({item.strip().casefold() for item in value}) != len(value):
            errors.append(f"{field} contains duplicate cases")

    neighbors = spec.get("confusable_skills")
    if not isinstance(neighbors, list):
        errors.append("confusable_skills must be an array")
    else:
        for index, neighbor in enumerate(neighbors):
            if not isinstance(neighbor, dict):
                errors.append(f"confusable_skills[{index}] must be an object")
                continue
            for field in ("name", "select_target_when", "select_neighbor_when"):
                if not isinstance(neighbor.get(field), str) or not neighbor[field].strip():
                    errors.append(f"confusable_skills[{index}].{field} must be non-empty")
        if not neighbors:
            warnings.append("no confusable skills recorded; confirm the catalog was inspected")

    for field in ("inputs", "outputs"):
        if not nonempty_strings(spec.get(field)) or not spec[field]:
            errors.append(f"{field} must contain at least one non-empty string")

    resources = spec.get("resources")
    if not isinstance(resources, dict):
        errors.append("resources must be an object")
    else:
        for field in ("scripts", "references", "assets"):
            if not nonempty_strings(resources.get(field)):
                errors.append(f"resources.{field} must be an array of non-empty strings (or an empty array)")

    tests = spec.get("routing_tests")
    if not isinstance(tests, dict):
        errors.append("routing_tests must be an object")
        return errors, warnings

    requirements = {
        "positive": 3,
        "negative": 3,
        "confusable": 2 if isinstance(neighbors, list) and neighbors else 0,
    }
    all_prompts: list[str] = []
    for category, minimum in requirements.items():
        cases = tests.get(category)
        if not isinstance(cases, list):
            errors.append(f"routing_tests.{category} must be an array")
            continue
        if len(cases) < minimum:
            errors.append(f"routing_tests.{category} must contain at least {minimum} cases")
            continue
        for index, case in enumerate(cases):
            if not isinstance(case, dict) or not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
                errors.append(f"routing_tests.{category}[{index}].prompt must be non-empty")
                continue
            all_prompts.append(case["prompt"].strip().casefold())
            if category == "negative" and not isinstance(case.get("alternative"), str):
                errors.append(f"routing_tests.negative[{index}].alternative must be a string")
            if category == "confusable":
                if case.get("expected") not in ("select", "reject"):
                    errors.append(f"routing_tests.confusable[{index}].expected must be select or reject")
                if not isinstance(case.get("neighbor"), str) or not case["neighbor"].strip():
                    errors.append(f"routing_tests.confusable[{index}].neighbor must be non-empty")

    composition = tests.get("composition")
    if not isinstance(composition, list):
        errors.append("routing_tests.composition must be an array")
    else:
        for index, case in enumerate(composition):
            if not isinstance(case, dict) or not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
                errors.append(f"routing_tests.composition[{index}].prompt must be non-empty")
            if not isinstance(case, dict) or not isinstance(case.get("primary"), str) or not case["primary"].strip():
                errors.append(f"routing_tests.composition[{index}].primary must be non-empty")
            if not isinstance(case, dict) or not nonempty_strings(case.get("supporting")) or not case["supporting"]:
                errors.append(f"routing_tests.composition[{index}].supporting must contain at least one skill")
    if not isinstance(tests.get("composition_rationale"), str) or not tests["composition_rationale"].strip():
        errors.append("routing_tests.composition_rationale must explain composition or why it is absent")

    if len(all_prompts) != len(set(all_prompts)):
        errors.append("routing test prompts must be unique across positive, negative, and confusable categories")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--json", action="store_true", help="emit machine-readable results")
    args = parser.parse_args()
    try:
        spec = load_json(args.spec)
        errors, warnings = validate(spec)
    except ValueError as exc:
        errors, warnings = [str(exc)], []

    if args.json:
        print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        for warning in warnings:
            print(f"WARNING: {warning}")
        for error in errors:
            print(f"ERROR: {error}")
        print("VALID" if not errors else "INVALID")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
