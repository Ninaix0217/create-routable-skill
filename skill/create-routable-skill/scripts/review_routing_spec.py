#!/usr/bin/env python3
"""Review routing-spec structure and declared boundary coverage deterministically.

This reviewer does not judge semantic quality or observe runtime routing. It emits
stable findings for facts that can be established from the specification and an
optional explicitly supplied catalog.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from analyze_skill_catalog import discover
from validate_routing_spec import load_json, validate

REPORT_SCHEMA = "skill-routing-review/v1"
FINDING_SOURCES = {"deterministic", "heuristic", "semantic"}
SEVERITIES = {"error", "warning", "info"}
CONFIDENCE_LEVELS = {"low", "medium", "high"}
PATH_RE = re.compile(r"^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*|\[\d+\])*$")


def normalize_exact(value: str) -> str:
    """Normalize representation without claiming semantic equivalence."""
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    return " ".join(value.split())


def finding(
    *,
    code: str,
    category: str,
    severity: str,
    message: str,
    evidence: list[dict[str, Any]],
    location: str,
    related_skill: str | None,
    source: str,
    remediation: str,
    confidence: dict[str, str] | None = None,
    reasoning_summary: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "code": code,
        "category": category,
        "severity": severity,
        "message": message,
        "evidence": evidence,
        "location": location,
        "related_skill": related_skill,
        "source": source,
        "remediation": remediation,
    }
    if confidence is not None:
        result["confidence"] = confidence
    if reasoning_summary is not None:
        result["reasoning_summary"] = reasoning_summary
    validate_finding(result)
    return result


def validate_finding(value: dict[str, Any]) -> None:
    required = {
        "code",
        "category",
        "severity",
        "message",
        "evidence",
        "location",
        "related_skill",
        "source",
        "remediation",
    }
    missing = required - set(value)
    if missing:
        raise ValueError(f"finding is missing fields: {', '.join(sorted(missing))}")
    for key in ("code", "category", "message", "location", "remediation"):
        if not isinstance(value[key], str) or not value[key].strip():
            raise ValueError(f"finding.{key} must be a non-empty string")
    if value["severity"] not in SEVERITIES:
        raise ValueError("finding.severity is invalid")
    if value["source"] not in FINDING_SOURCES:
        raise ValueError("finding.source is invalid")
    if value["related_skill"] is not None and not isinstance(
        value["related_skill"], str
    ):
        raise ValueError("finding.related_skill must be null or a string")
    if not isinstance(value["evidence"], list) or not value["evidence"]:
        raise ValueError("finding.evidence must be a non-empty array")
    for item in value["evidence"]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("location"), str)
            or not item["location"].strip()
            or "value" not in item
        ):
            raise ValueError("each finding evidence item needs location and value")

    confidence = value.get("confidence")
    if value["source"] == "deterministic":
        if confidence is not None:
            raise ValueError("deterministic findings must not contain confidence")
    else:
        if not isinstance(confidence, dict):
            raise ValueError("heuristic and semantic findings require confidence")
        if confidence.get("level") not in CONFIDENCE_LEVELS:
            raise ValueError("finding confidence.level is invalid")
        if not isinstance(confidence.get("boundary"), str) or not confidence[
            "boundary"
        ].strip():
            raise ValueError("finding confidence.boundary must be non-empty")
    if value["source"] == "semantic" and (
        not isinstance(value.get("reasoning_summary"), str)
        or not value["reasoning_summary"].strip()
    ):
        raise ValueError("semantic findings require reasoning_summary")


def inferred_location(message: str) -> str:
    prefix = message.split(" must", 1)[0].split(" contains", 1)[0]
    return prefix if PATH_RE.fullmatch(prefix) else "$"


def declared_neighbors(
    spec: dict[str, Any], findings: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    raw_neighbors = spec.get("confusable_skills")
    if not isinstance(raw_neighbors, list):
        return result
    for index, item in enumerate(raw_neighbors):
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        key = normalize_exact(name)
        location = f"confusable_skills[{index}]"
        if key not in result:
            result[key] = {
                "neighbor": name.strip(),
                "declarations": [location],
            }
        else:
            result[key]["declarations"].append(location)

    for item in result.values():
        if len(item["declarations"]) > 1:
            findings.append(
                finding(
                    code="BOUNDARY_DECLARATION_DUPLICATE",
                    category="boundary_coverage",
                    severity="warning",
                    message=(
                        f"Neighbor '{item['neighbor']}' is declared more than once."
                    ),
                    evidence=[
                        {"location": location, "value": item["neighbor"]}
                        for location in item["declarations"]
                    ],
                    location=item["declarations"][0],
                    related_skill=item["neighbor"],
                    source="deterministic",
                    remediation="Keep one declaration for the neighbor and one two-sided boundary.",
                )
            )
    return result


def coverage_report(
    spec: dict[str, Any], findings: list[dict[str, Any]]
) -> dict[str, Any]:
    neighbors = declared_neighbors(spec, findings)
    sides: dict[str, dict[str, list[str]]] = {
        key: {"target": [], "neighbor": []} for key in neighbors
    }
    tests = spec.get("routing_tests")
    cases = tests.get("confusable") if isinstance(tests, dict) else None
    if isinstance(cases, list):
        for index, case in enumerate(cases):
            if not isinstance(case, dict):
                continue
            name = case.get("neighbor")
            expected = case.get("expected")
            if not isinstance(name, str) or not name.strip():
                continue
            key = normalize_exact(name)
            location = f"routing_tests.confusable[{index}]"
            if key not in neighbors:
                findings.append(
                    finding(
                        code="BOUNDARY_CASE_UNDECLARED_NEIGHBOR",
                        category="boundary_coverage",
                        severity="warning",
                        message=(
                            f"Confusable case references undeclared neighbor '{name.strip()}'."
                        ),
                        evidence=[{"location": f"{location}.neighbor", "value": name}],
                        location=location,
                        related_skill=name.strip(),
                        source="deterministic",
                        remediation=(
                            "Declare the neighbor with observable distinctions or remove the "
                            "misclassified case."
                        ),
                    )
                )
                continue
            if expected == "select":
                sides[key]["target"].append(location)
            elif expected == "reject":
                sides[key]["neighbor"].append(location)

    boundaries: list[dict[str, Any]] = []
    for key in sorted(neighbors):
        item = neighbors[key]
        target_cases = sorted(sides[key]["target"])
        neighbor_cases = sorted(sides[key]["neighbor"])
        covered_sides = int(bool(target_cases)) + int(bool(neighbor_cases))
        status = "covered" if covered_sides == 2 else "partial" if covered_sides else "uncovered"
        boundary = {
            "neighbor": item["neighbor"],
            "declarations": item["declarations"],
            "target_side": {"covered": bool(target_cases), "cases": target_cases},
            "neighbor_side": {
                "covered": bool(neighbor_cases),
                "cases": neighbor_cases,
            },
            "status": status,
        }
        boundaries.append(boundary)
        if status == "uncovered":
            findings.append(
                finding(
                    code="BOUNDARY_UNCOVERED",
                    category="boundary_coverage",
                    severity="error",
                    message=(
                        f"Declared neighbor '{item['neighbor']}' has no pairwise boundary cases."
                    ),
                    evidence=[
                        {"location": location, "value": item["neighbor"]}
                        for location in item["declarations"]
                    ],
                    location=item["declarations"][0],
                    related_skill=item["neighbor"],
                    source="deterministic",
                    remediation=(
                        "Add one confusable case selecting the target and one rejecting it "
                        "for this neighbor."
                    ),
                )
            )
        elif status == "partial":
            missing_side = "neighbor" if target_cases else "target"
            findings.append(
                finding(
                    code="BOUNDARY_ONE_SIDED",
                    category="boundary_coverage",
                    severity="warning",
                    message=(
                        f"Boundary with '{item['neighbor']}' covers only one side; "
                        f"the {missing_side} side is missing."
                    ),
                    evidence=[
                        {
                            "location": "routing_tests.confusable",
                            "value": {
                                "target_side_cases": target_cases,
                                "neighbor_side_cases": neighbor_cases,
                            },
                        }
                    ],
                    location="routing_tests.confusable",
                    related_skill=item["neighbor"],
                    source="deterministic",
                    remediation=(
                        f"Add a confusable case covering the missing {missing_side} side."
                    ),
                )
            )

    return {
        "model": "declared-neighbor-two-sided/v1",
        "status": (
            "not_applicable"
            if not boundaries
            else "complete"
            if all(item["status"] == "covered" for item in boundaries)
            else "incomplete"
        ),
        "declared_boundaries": len(boundaries),
        "covered_boundaries": sum(item["status"] == "covered" for item in boundaries),
        "partially_covered_boundaries": sum(
            item["status"] == "partial" for item in boundaries
        ),
        "uncovered_boundaries": sum(
            item["status"] == "uncovered" for item in boundaries
        ),
        "boundaries": boundaries,
        "composition_policy": (
            "Composition cases are reported separately and do not satisfy pairwise "
            "target-neighbor boundary coverage."
        ),
    }


def explicit_contradictions(
    spec: dict[str, Any], findings: list[dict[str, Any]]
) -> None:
    trigger_locations: dict[str, list[tuple[str, str]]] = defaultdict(list)
    exclusion_locations: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for field, destination in (
        ("triggers", trigger_locations),
        ("exclusions", exclusion_locations),
    ):
        values = spec.get(field)
        if not isinstance(values, list):
            continue
        for index, value in enumerate(values):
            if isinstance(value, str) and value.strip():
                destination[normalize_exact(value)].append((f"{field}[{index}]", value))

    for key in sorted(set(trigger_locations) & set(exclusion_locations)):
        evidence = [
            {"location": location, "value": value}
            for location, value in trigger_locations[key] + exclusion_locations[key]
        ]
        findings.append(
            finding(
                code="TRIGGER_EXCLUSION_EXACT_CONTRADICTION",
                category="contract_consistency",
                severity="error",
                message="The same normalized request is declared as both trigger and exclusion.",
                evidence=evidence,
                location=evidence[0]["location"],
                related_skill=None,
                source="deterministic",
                remediation="Keep the request on one side and rewrite the actual boundary explicitly.",
            )
        )


def routing_cases(spec: dict[str, Any]) -> Iterable[dict[str, str]]:
    tests = spec.get("routing_tests")
    if not isinstance(tests, dict):
        return
    for category in ("positive", "negative", "confusable", "composition"):
        cases = tests.get(category)
        if not isinstance(cases, list):
            continue
        for index, case in enumerate(cases):
            if not isinstance(case, dict):
                continue
            prompt = case.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                continue
            if category == "positive":
                decision = "select"
            elif category == "negative":
                decision = "reject"
            elif category == "composition":
                decision = "compose"
            else:
                decision = case.get("expected")
                if decision not in {"select", "reject"}:
                    continue
            yield {
                "location": f"routing_tests.{category}[{index}]",
                "prompt": prompt,
                "decision": decision,
            }


def exact_case_findings(
    spec: dict[str, Any], findings: list[dict[str, Any]]
) -> None:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for case in routing_cases(spec):
        grouped[normalize_exact(case["prompt"])].append(case)
    for key in sorted(grouped):
        cases = grouped[key]
        if len(cases) < 2:
            continue
        decisions = {case["decision"] for case in cases}
        code = (
            "CASE_EXPECTATION_CONTRADICTION"
            if len(decisions) > 1
            else "CASE_DUPLICATE_EXACT"
        )
        findings.append(
            finding(
                code=code,
                category="case_consistency",
                severity="error" if len(decisions) > 1 else "warning",
                message=(
                    "The same normalized prompt has contradictory expected decisions."
                    if len(decisions) > 1
                    else "The same normalized prompt is repeated without adding coverage."
                ),
                evidence=[
                    {
                        "location": case["location"],
                        "value": {
                            "prompt": case["prompt"],
                            "decision": case["decision"],
                        },
                    }
                    for case in cases
                ],
                location=cases[0]["location"],
                related_skill=None,
                source="deterministic",
                remediation=(
                    "Keep one case if the expected route is the same; otherwise clarify "
                    "the prompt so each decision is unambiguous."
                ),
            )
        )


def catalog_findings(
    coverage: dict[str, Any],
    roots: list[Path],
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    records, warnings = discover(roots, set())
    catalog_names = {normalize_exact(record["name"]) for record in records}
    for boundary in coverage["boundaries"]:
        if normalize_exact(boundary["neighbor"]) not in catalog_names:
            findings.append(
                finding(
                    code="CATALOG_DECLARED_NEIGHBOR_NOT_FOUND",
                    category="catalog_boundary",
                    severity="warning",
                    message=(
                        f"Declared neighbor '{boundary['neighbor']}' was not found in "
                        "the supplied catalog roots."
                    ),
                    evidence=[
                        {
                            "location": boundary["declarations"][0],
                            "value": {
                                "neighbor": boundary["neighbor"],
                                "catalog_roots": [str(root) for root in roots],
                            },
                        }
                    ],
                    location=boundary["declarations"][0],
                    related_skill=boundary["neighbor"],
                    source="deterministic",
                    remediation=(
                        "Correct the neighbor name, include the authoritative catalog root, "
                        "or record that the neighbor is intentionally external."
                    ),
                )
            )
    return {
        "provided": True,
        "roots": [str(root) for root in roots],
        "skills_scanned": len(records),
        "warnings": warnings,
        "claim_boundary": (
            "Catalog presence is factual for the supplied roots only; absence does not "
            "prove semantic isolation."
        ),
    }


def finding_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    severity_order = {"error": 0, "warning": 1, "info": 2}
    return (
        severity_order[item["severity"]],
        item["category"],
        item["code"],
        item["location"],
        item["related_skill"] or "",
    )


def review_spec(
    spec: dict[str, Any], catalog_roots: list[Path] | None = None
) -> dict[str, Any]:
    errors, warnings = validate(spec)
    findings: list[dict[str, Any]] = []
    for message in errors:
        location = inferred_location(message)
        findings.append(
            finding(
                code="SPEC_INVALID",
                category="structure",
                severity="error",
                message=message,
                evidence=[{"location": location, "value": message}],
                location=location,
                related_skill=None,
                source="deterministic",
                remediation="Correct the structural routing-spec error before semantic review.",
            )
        )

    explicit_contradictions(spec, findings)
    exact_case_findings(spec, findings)
    coverage = coverage_report(spec, findings)
    catalog = {
        "provided": False,
        "claim_boundary": (
            "No catalog was supplied; no finding about neighbor presence or absence was made."
        ),
    }
    if catalog_roots:
        catalog = catalog_findings(coverage, catalog_roots, findings)

    findings.sort(key=finding_sort_key)
    return {
        "schema": REPORT_SCHEMA,
        "spec_name": spec.get("name") if isinstance(spec.get("name"), str) else None,
        "structurally_valid": not errors,
        "validation_warnings": warnings,
        "coverage": coverage,
        "catalog": catalog,
        "summary": {
            "findings": len(findings),
            "errors": sum(item["severity"] == "error" for item in findings),
            "warnings": sum(item["severity"] == "warning" for item in findings),
            "info": sum(item["severity"] == "info" for item in findings),
        },
        "findings": findings,
        "claim_boundary": (
            "This report reviews specification structure and declared boundary coverage. "
            "It does not measure runtime routing probability, accuracy, or success."
        ),
    }


def malformed_report(message: str) -> dict[str, Any]:
    item = finding(
        code="SPEC_MALFORMED",
        category="structure",
        severity="error",
        message=message,
        evidence=[{"location": "$", "value": message}],
        location="$",
        related_skill=None,
        source="deterministic",
        remediation="Provide a readable JSON object before routing review.",
    )
    return {
        "schema": REPORT_SCHEMA,
        "spec_name": None,
        "structurally_valid": False,
        "validation_warnings": [],
        "coverage": {
            "model": "declared-neighbor-two-sided/v1",
            "status": "unavailable",
            "declared_boundaries": 0,
            "covered_boundaries": 0,
            "partially_covered_boundaries": 0,
            "uncovered_boundaries": 0,
            "boundaries": [],
            "composition_policy": (
                "Composition coverage cannot be evaluated from malformed input."
            ),
        },
        "catalog": {"provided": False},
        "summary": {"findings": 1, "errors": 1, "warnings": 0, "info": 0},
        "findings": [item],
        "claim_boundary": "Malformed input prevented routing-spec review.",
    }


def text_report(report: dict[str, Any]) -> str:
    coverage = report["coverage"]
    lines = [
        f"Structure: {'valid' if report['structurally_valid'] else 'invalid'}.",
        (
            "Boundaries: "
            f"{coverage['covered_boundaries']} covered, "
            f"{coverage['partially_covered_boundaries']} partial, "
            f"{coverage['uncovered_boundaries']} uncovered "
            f"of {coverage['declared_boundaries']} declared."
        ),
    ]
    for item in report["findings"]:
        related = f" related={item['related_skill']}" if item["related_skill"] else ""
        lines.append(
            f"{item['severity'].upper()} {item['code']} {item['location']}{related}: "
            f"{item['message']}"
        )
    lines.append(report["claim_boundary"])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--catalog-root", action="append", type=Path)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    parser.add_argument(
        "--fail-on", choices=("never", "error", "warning"), default="never"
    )
    args = parser.parse_args()

    malformed = False
    try:
        spec = load_json(args.spec)
        report = review_spec(spec, args.catalog_root)
    except ValueError as exc:
        malformed = True
        report = malformed_report(str(exc))

    rendered = (
        json.dumps(report, ensure_ascii=False, indent=2)
        if args.format == "json"
        else text_report(report)
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"WROTE routing review to {args.output}", file=sys.stderr)
    print(rendered)

    if malformed:
        return 2
    if args.fail_on == "error" and report["summary"]["errors"]:
        return 3
    if args.fail_on == "warning" and (
        report["summary"]["errors"] or report["summary"]["warnings"]
    ):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
