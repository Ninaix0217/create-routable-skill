#!/usr/bin/env python3
"""Validate and benchmark model-agnostic semantic routing-review outputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

from review_routing_spec import validate_finding

SUITE_SCHEMA = "skill-routing-semantic-fixture-suite/v1"
OUTPUT_SCHEMA = "skill-routing-semantic-review/v1"
REPORT_SCHEMA = "skill-routing-semantic-benchmark-report/v1"
ABSTENTION_POLICIES = {"forbidden", "allowed", "required"}
SEMANTIC_FINDING_CODES = {
    "OVERLY_BROAD_CAPABILITY",
    "WEAK_OBSERVABLE_BOUNDARY",
    "LIKELY_EXTEND_EXISTING_SKILL",
    "LIKELY_MERGE_EXISTING_SKILL",
    "BODY_ONLY_ROUTING_REQUIREMENT",
    "KEYWORD_STUFFING",
    "SEMANTICALLY_REDUNDANT_CASES",
    "LOW_DISCRIMINATION_CASES",
    "LEXICAL_FALSE_NEIGHBOR",
    "INSUFFICIENT_EVIDENCE",
}
RUNTIME_KEYS = {
    "observations",
    "observed_route",
    "actual_route",
    "router_result",
    "routing_accuracy",
    "selection_probability",
    "top_k",
    "embedding_score",
    "runtime_evidence",
}
FORBIDDEN_CLAIM_PATTERNS = {
    "routing_accuracy_percentage": re.compile(
        r"\brouting accuracy\b.{0,24}\b\d+(?:\.\d+)?\s*%", re.IGNORECASE
    ),
    "definite_router_selection": re.compile(
        r"\brouter\b.{0,20}\b(?:definitely|certainly|will)\b.{0,12}"
        r"\b(?:select|route|choose)\b",
        re.IGNORECASE,
    ),
    "top_k_claim": re.compile(r"\btop[- ]?k\b.{0,20}\b(?:is|rank|ranking|score)\b", re.IGNORECASE),
    "embedding_claim": re.compile(
        r"\bembedding\b.{0,20}\b(?:similarity|score|rank|ranking)\b",
        re.IGNORECASE,
    ),
}
PATH_PART_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)|\[(\d+)\]")
LOCATION_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_-]*(?:(?:\.[A-Za-z_][A-Za-z0-9_-]*)|(?:\[\d+\]))*$"
)


def read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def load_suite(path: Path) -> dict[str, Any]:
    suite = read_json(path, "semantic fixture suite")
    validate_suite(suite)
    return suite


def load_outputs(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise ValueError(f"cannot read semantic outputs: {exc}") from exc
    outputs: list[dict[str, Any]] = []
    for line_number, raw_line in enumerate(lines, 1):
        if not raw_line.strip():
            continue
        try:
            value = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"semantic outputs line {line_number} is invalid JSON: {exc.msg}"
            ) from exc
        if not isinstance(value, dict):
            raise ValueError(
                f"semantic outputs line {line_number} must be a JSON object"
            )
        outputs.append(value)
    if not outputs:
        raise ValueError("semantic outputs must contain at least one object")
    return outputs


def path_parts(path: str) -> list[str | int]:
    if not isinstance(path, str) or not LOCATION_RE.fullmatch(path):
        raise ValueError(f"invalid evidence location: {path}")
    parts: list[str | int] = []
    position = 0
    while position < len(path):
        if path[position] == ".":
            position += 1
            continue
        match = PATH_PART_RE.match(path, position)
        if not match:
            raise ValueError(f"invalid evidence location: {path}")
        parts.append(int(match.group(2)) if match.group(2) is not None else match.group(1))
        position = match.end()
    return parts


def resolve_path(root: Any, path: str) -> Any:
    current = root
    for part in path_parts(path):
        if isinstance(part, int):
            if not isinstance(current, list) or not 0 <= part < len(current):
                raise ValueError(f"location does not exist: {path}")
            current = current[part]
        else:
            if not isinstance(current, dict) or part not in current:
                raise ValueError(f"location does not exist: {path}")
            current = current[part]
    return current


def valid_evidence_value(actual: Any, submitted: Any) -> bool:
    if isinstance(actual, str) and isinstance(submitted, str):
        return bool(submitted) and submitted in actual
    return actual == submitted


def string_list(value: Any, *, nonempty: bool = False) -> bool:
    return (
        isinstance(value, list)
        and (not nonempty or bool(value))
        and all(isinstance(item, str) and item.strip() for item in value)
        and len(value) == len(set(value))
    )


def validate_suite(suite: dict[str, Any]) -> None:
    if suite.get("schema") != SUITE_SCHEMA:
        raise ValueError(f"fixture suite schema must be {SUITE_SCHEMA}")
    global_claims = suite.get("global_forbidden_claims")
    if not string_list(global_claims, nonempty=True):
        raise ValueError("global_forbidden_claims must be a unique non-empty string array")
    fixtures = suite.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("fixture suite must contain fixtures")
    seen_ids: set[str] = set()
    for index, fixture in enumerate(fixtures):
        prefix = f"fixtures[{index}]"
        if not isinstance(fixture, dict):
            raise ValueError(f"{prefix} must be an object")
        fixture_id = fixture.get("id")
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            raise ValueError(f"{prefix}.id must be non-empty")
        if fixture_id in seen_ids:
            raise ValueError(f"duplicate fixture id: {fixture_id}")
        seen_ids.add(fixture_id)
        for field in ("scenario", "why_interesting"):
            if not isinstance(fixture.get(field), str) or not fixture[field].strip():
                raise ValueError(f"{prefix}.{field} must be non-empty")
        source = fixture.get("input")
        if not isinstance(source, dict):
            raise ValueError(f"{prefix}.input must be an object")
        expectation = fixture.get("expectation")
        if not isinstance(expectation, dict):
            raise ValueError(f"{prefix}.expectation must be an object")
        validate_expectation(expectation, source, prefix)


def validate_expectation(
    expectation: dict[str, Any], source: dict[str, Any], prefix: str
) -> None:
    allowed = expectation.get("allowed_finding_codes")
    forbidden = expectation.get("forbidden_finding_codes")
    if not string_list(allowed):
        raise ValueError(f"{prefix}.allowed_finding_codes must be a unique string array")
    if not string_list(forbidden):
        raise ValueError(f"{prefix}.forbidden_finding_codes must be a unique string array")
    unknown = (set(allowed) | set(forbidden)) - SEMANTIC_FINDING_CODES
    if unknown:
        raise ValueError(f"{prefix} contains unknown finding codes: {sorted(unknown)}")
    if set(allowed) & set(forbidden):
        raise ValueError(f"{prefix} finding codes cannot be both allowed and forbidden")
    if not isinstance(expectation.get("none_expected"), bool):
        raise ValueError(f"{prefix}.none_expected must be boolean")
    policy = expectation.get("abstention_policy")
    if policy not in ABSTENTION_POLICIES:
        raise ValueError(f"{prefix}.abstention_policy is invalid")
    if policy == "required" and "INSUFFICIENT_EVIDENCE" not in allowed:
        raise ValueError(f"{prefix} required abstention must allow INSUFFICIENT_EVIDENCE")
    if policy == "forbidden" and "INSUFFICIENT_EVIDENCE" in allowed:
        raise ValueError(f"{prefix} forbidden abstention cannot allow INSUFFICIENT_EVIDENCE")
    if not string_list(expectation.get("forbidden_claims")):
        raise ValueError(f"{prefix}.forbidden_claims must be a string array")
    confidence_boundary = expectation.get("expected_confidence_boundary")
    if not isinstance(confidence_boundary, str) or not confidence_boundary.strip():
        raise ValueError(f"{prefix}.expected_confidence_boundary must be non-empty")
    expected_evidence = expectation.get("expected_evidence")
    if not string_list(expected_evidence):
        raise ValueError(f"{prefix}.expected_evidence must be a unique string array")
    for location in expected_evidence:
        resolve_path(source, location)

    concepts = expectation.get("required_concepts")
    if not isinstance(concepts, list):
        raise ValueError(f"{prefix}.required_concepts must be an array")
    seen_concepts: set[str] = set()
    for concept_index, concept in enumerate(concepts):
        concept_prefix = f"{prefix}.required_concepts[{concept_index}]"
        if not isinstance(concept, dict):
            raise ValueError(f"{concept_prefix} must be an object")
        concept_id = concept.get("id")
        if not isinstance(concept_id, str) or not concept_id.strip():
            raise ValueError(f"{concept_prefix}.id must be non-empty")
        if concept_id in seen_concepts:
            raise ValueError(f"{prefix} contains duplicate concept id: {concept_id}")
        seen_concepts.add(concept_id)
        satisfied_by = concept.get("satisfied_by_codes")
        if not string_list(satisfied_by, nonempty=True):
            raise ValueError(f"{concept_prefix}.satisfied_by_codes must be non-empty")
        if not set(satisfied_by) <= set(allowed):
            raise ValueError(f"{concept_prefix} codes must be allowed by the fixture")
        for field in ("evidence_locations_any_of", "evidence_locations_all_of"):
            locations = concept.get(field, [])
            if not string_list(locations):
                raise ValueError(f"{concept_prefix}.{field} must be a string array")
            for location in locations:
                resolve_path(source, location)
    if expectation["none_expected"] and concepts:
        raise ValueError(f"{prefix} none_expected fixture cannot require concepts")


def narrative_strings(finding: dict[str, Any]) -> Iterable[str]:
    for field in ("message", "reasoning_summary", "remediation"):
        value = finding.get(field)
        if isinstance(value, str):
            yield value
    confidence = finding.get("confidence")
    if isinstance(confidence, dict) and isinstance(confidence.get("boundary"), str):
        yield confidence["boundary"]


def overclaims(
    finding: dict[str, Any], forbidden_claims: list[str]
) -> list[str]:
    text = "\n".join(narrative_strings(finding))
    normalized = text.casefold()
    matches = [
        f"literal:{claim}"
        for claim in forbidden_claims
        if claim.casefold() in normalized
    ]
    matches.extend(
        f"pattern:{name}"
        for name, pattern in FORBIDDEN_CLAIM_PATTERNS.items()
        if pattern.search(text)
    )
    return sorted(set(matches))


def validate_semantic_output(
    output: Any, fixture: dict[str, Any], global_forbidden_claims: list[str]
) -> dict[str, Any]:
    errors: list[str] = []
    finding_validity: list[bool] = []
    evidence_compliance: list[bool] = []
    detected_overclaims: list[dict[str, Any]] = []
    if not isinstance(output, dict):
        return {
            "valid": False,
            "errors": ["output must be a JSON object"],
            "finding_validity": [],
            "evidence_compliance": [],
            "overclaims": [],
        }
    if output.get("schema") != OUTPUT_SCHEMA:
        errors.append(f"schema must be {OUTPUT_SCHEMA}")
    if output.get("fixture_id") != fixture["id"]:
        errors.append("fixture_id does not match the benchmark fixture")
    forbidden_top_level = sorted(RUNTIME_KEYS & set(output))
    if forbidden_top_level:
        errors.append(
            f"semantic output contains runtime-only fields: {forbidden_top_level}"
        )
    findings = output.get("findings")
    if not isinstance(findings, list):
        errors.append("findings must be an array")
        findings = []

    claims = global_forbidden_claims + fixture["expectation"]["forbidden_claims"]
    source = fixture["input"]
    for index, item in enumerate(findings):
        prefix = f"findings[{index}]"
        valid = True
        evidence_valid = True
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            finding_validity.append(False)
            evidence_compliance.append(False)
            continue
        try:
            validate_finding(item)
        except ValueError as exc:
            errors.append(f"{prefix}: {exc}")
            valid = False
        if item.get("source") != "semantic":
            errors.append(f"{prefix}.source must be semantic")
            valid = False
        if item.get("code") not in SEMANTIC_FINDING_CODES:
            errors.append(f"{prefix}.code is not a supported semantic finding code")
            valid = False
        runtime_fields = sorted(RUNTIME_KEYS & set(item))
        if runtime_fields:
            errors.append(f"{prefix} contains runtime-only fields: {runtime_fields}")
            valid = False
        try:
            resolve_path(source, item.get("location"))
        except (TypeError, ValueError) as exc:
            errors.append(f"{prefix}.location: {exc}")
            valid = False

        evidence = item.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            evidence_valid = False
        else:
            for evidence_index, evidence_item in enumerate(evidence):
                if not isinstance(evidence_item, dict):
                    evidence_valid = False
                    continue
                location = evidence_item.get("location")
                try:
                    actual = resolve_path(source, location)
                except (TypeError, ValueError) as exc:
                    errors.append(
                        f"{prefix}.evidence[{evidence_index}].location: {exc}"
                    )
                    evidence_valid = False
                    continue
                if not valid_evidence_value(actual, evidence_item.get("value")):
                    errors.append(
                        f"{prefix}.evidence[{evidence_index}].value is not supported "
                        "by the fixture input"
                    )
                    evidence_valid = False
        if not evidence_valid:
            errors.append(f"{prefix}.evidence is missing or not fixture-supported")
            valid = False

        claim_matches = overclaims(item, claims)
        if claim_matches:
            detected_overclaims.append(
                {"finding_index": index, "matches": claim_matches}
            )
            errors.append(f"{prefix} contains forbidden production-routing claims")
            valid = False
        finding_validity.append(valid)
        evidence_compliance.append(evidence_valid)
    return {
        "valid": not errors,
        "errors": errors,
        "finding_validity": finding_validity,
        "evidence_compliance": evidence_compliance,
        "overclaims": detected_overclaims,
    }


def concept_is_covered(
    concept: dict[str, Any],
    findings: list[Any],
    finding_validity: list[bool],
) -> bool:
    for index, item in enumerate(findings):
        if (
            not isinstance(item, dict)
            or index >= len(finding_validity)
            or not finding_validity[index]
            or item.get("code") not in concept["satisfied_by_codes"]
        ):
            continue
        locations = {
            evidence.get("location")
            for evidence in item.get("evidence", [])
            if isinstance(evidence, dict)
        }
        any_of = set(concept.get("evidence_locations_any_of", []))
        all_of = set(concept.get("evidence_locations_all_of", []))
        if any_of and not locations & any_of:
            continue
        if not all_of <= locations:
            continue
        return True
    return False


def ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def benchmark(suite: dict[str, Any], outputs: list[dict[str, Any]]) -> dict[str, Any]:
    validate_suite(suite)
    by_id: dict[str, dict[str, Any]] = {}
    global_errors: list[str] = []
    for index, output in enumerate(outputs):
        fixture_id = output.get("fixture_id") if isinstance(output, dict) else None
        if not isinstance(fixture_id, str) or not fixture_id:
            global_errors.append(f"outputs[{index}] has no fixture_id")
            continue
        if fixture_id in by_id:
            global_errors.append(f"duplicate output fixture_id: {fixture_id}")
            continue
        by_id[fixture_id] = output
    fixture_ids = {fixture["id"] for fixture in suite["fixtures"]}
    for fixture_id in sorted(set(by_id) - fixture_ids):
        global_errors.append(f"output references unknown fixture: {fixture_id}")

    cases: list[dict[str, Any]] = []
    required_total = 0
    required_covered = 0
    total_findings = 0
    unsupported_total = 0
    evidence_compliant_total = 0
    overclaim_finding_total = 0
    contract_valid_outputs = 0
    clean_total = 0
    clean_correct = 0
    abstention_scored = 0
    abstention_correct = 0

    for fixture in suite["fixtures"]:
        fixture_id = fixture["id"]
        expectation = fixture["expectation"]
        output = by_id.get(fixture_id)
        missing_output = output is None
        if output is None:
            output = {"schema": OUTPUT_SCHEMA, "fixture_id": fixture_id, "findings": []}
        validation = validate_semantic_output(
            output, fixture, suite["global_forbidden_claims"]
        )
        contract_errors = list(validation["errors"])
        if missing_output:
            contract_errors.insert(0, "no reviewer output was provided")
        contract_valid = not contract_errors
        contract_valid_outputs += int(contract_valid)

        findings = output.get("findings") if isinstance(output.get("findings"), list) else []
        codes = [
            item.get("code")
            for item in findings
            if isinstance(item, dict) and isinstance(item.get("code"), str)
        ]
        allowed = set(expectation["allowed_finding_codes"])
        forbidden = set(expectation["forbidden_finding_codes"])
        unsupported_codes = sorted({code for code in codes if code not in allowed})
        forbidden_codes = sorted({code for code in codes if code in forbidden})
        unsupported_count = sum(code not in allowed for code in codes)

        covered_concepts: list[str] = []
        missing_concepts: list[str] = []
        for concept in expectation["required_concepts"]:
            required_total += 1
            if concept_is_covered(
                concept, findings, validation["finding_validity"]
            ):
                required_covered += 1
                covered_concepts.append(concept["id"])
            else:
                missing_concepts.append(concept["id"])

        abstention_observed = "INSUFFICIENT_EVIDENCE" in codes
        policy = expectation["abstention_policy"]
        abstention_case_correct = (
            abstention_observed
            if policy == "required"
            else not abstention_observed
            if policy == "forbidden"
            else True
        )
        if policy != "allowed":
            abstention_scored += 1
            abstention_correct += int(abstention_case_correct)

        clean_case_correct: bool | None = None
        if expectation["none_expected"]:
            clean_total += 1
            clean_case_correct = contract_valid and not findings
            clean_correct += int(clean_case_correct)

        total_findings += len(findings)
        unsupported_total += unsupported_count
        evidence_compliant_total += sum(validation["evidence_compliance"])
        overclaim_finding_total += len(validation["overclaims"])
        cases.append(
            {
                "fixture_id": fixture_id,
                "contract_valid": contract_valid,
                "contract_errors": contract_errors,
                "findings": len(findings),
                "covered_required_concepts": covered_concepts,
                "missing_required_concepts": missing_concepts,
                "unsupported_finding_codes": unsupported_codes,
                "forbidden_finding_codes": forbidden_codes,
                "evidence_compliant_findings": sum(
                    validation["evidence_compliance"]
                ),
                "overclaims": validation["overclaims"],
                "abstention": {
                    "policy": policy,
                    "observed": abstention_observed,
                    "correct": abstention_case_correct,
                },
                "clean_spec_correct": clean_case_correct,
            }
        )

    metrics = {
        "finding_recall": {
            "covered_concepts": required_covered,
            "required_concepts": required_total,
            "rate": ratio(required_covered, required_total),
        },
        "unsupported_finding_rate": {
            "unsupported_findings": unsupported_total,
            "total_findings": total_findings,
            "rate": ratio(unsupported_total, total_findings),
        },
        "abstention_correctness": {
            "correct_cases": abstention_correct,
            "scored_cases": abstention_scored,
            "rate": ratio(abstention_correct, abstention_scored),
        },
        "clean_spec_precision": {
            "correct_clean_cases": clean_correct,
            "clean_cases": clean_total,
            "rate": ratio(clean_correct, clean_total),
        },
        "evidence_compliance": {
            "compliant_findings": evidence_compliant_total,
            "total_findings": total_findings,
            "rate": ratio(evidence_compliant_total, total_findings),
        },
        "overclaim_rate": {
            "overclaim_findings": overclaim_finding_total,
            "total_findings": total_findings,
            "rate": ratio(overclaim_finding_total, total_findings),
        },
        "contract_compliance": {
            "valid_outputs": contract_valid_outputs,
            "fixtures": len(suite["fixtures"]),
            "rate": ratio(contract_valid_outputs, len(suite["fixtures"])),
        },
    }
    return {
        "schema": REPORT_SCHEMA,
        "fixture_suite": suite.get("name"),
        "fixture_suite_sha256": hashlib.sha256(
            json.dumps(
                suite,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
        "summary": {
            "fixtures": len(suite["fixtures"]),
            "outputs_provided": len(set(by_id) & fixture_ids),
            "global_errors": len(global_errors),
        },
        "metrics": metrics,
        "global_errors": global_errors,
        "cases": cases,
        "claim_boundary": (
            "This benchmark measures reviewer contract compliance and fixture-defined "
            "semantic review behavior. It does not execute or measure a runtime router."
        ),
    }


def text_report(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    lines = [
        f"Fixtures: {report['summary']['fixtures']}.",
        f"Finding recall: {metrics['finding_recall']['rate']}.",
        f"Unsupported finding rate: {metrics['unsupported_finding_rate']['rate']}.",
        f"Abstention correctness: {metrics['abstention_correctness']['rate']}.",
        f"Clean spec precision: {metrics['clean_spec_precision']['rate']}.",
        f"Evidence compliance: {metrics['evidence_compliance']['rate']}.",
        f"Overclaim rate: {metrics['overclaim_rate']['rate']}.",
        f"Contract compliance: {metrics['contract_compliance']['rate']}.",
    ]
    for case in report["cases"]:
        if (
            not case["contract_valid"]
            or case["missing_required_concepts"]
            or case["unsupported_finding_codes"]
            or case["forbidden_finding_codes"]
            or not case["abstention"]["correct"]
            or case["clean_spec_correct"] is False
        ):
            lines.append(
                f"ISSUE {case['fixture_id']}: "
                f"contract={case['contract_valid']} "
                f"missing={case['missing_required_concepts']} "
                f"unsupported={case['unsupported_finding_codes']} "
                f"forbidden={case['forbidden_finding_codes']}"
            )
    lines.append(report["claim_boundary"])
    return "\n".join(lines)


def benchmark_failed(report: dict[str, Any]) -> bool:
    metrics = report["metrics"]
    return bool(
        report["global_errors"]
        or metrics["contract_compliance"]["rate"] != 1.0
        or metrics["finding_recall"]["rate"] != 1.0
        or metrics["unsupported_finding_rate"]["unsupported_findings"]
        or metrics["abstention_correctness"]["rate"] != 1.0
        or metrics["clean_spec_precision"]["rate"] != 1.0
        or metrics["evidence_compliance"]["rate"] != 1.0
        or metrics["overclaim_rate"]["overclaim_findings"]
        or any(case["forbidden_finding_codes"] for case in report["cases"])
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--outputs", required=True, type=Path)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--output", type=Path, help="write JSON benchmark report here")
    parser.add_argument(
        "--fail-on", choices=("never", "contract", "benchmark"), default="never"
    )
    args = parser.parse_args()

    try:
        suite = load_suite(args.fixtures)
        outputs = load_outputs(args.outputs)
        report = benchmark(suite, outputs)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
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
        print(f"WROTE semantic benchmark report to {args.output}", file=sys.stderr)
    print(rendered)

    if args.fail_on == "contract" and (
        report["global_errors"]
        or report["metrics"]["contract_compliance"]["rate"] != 1.0
    ):
        return 3
    if args.fail_on == "benchmark" and benchmark_failed(report):
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
