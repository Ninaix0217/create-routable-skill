#!/usr/bin/env python3
"""Score observed skill-routing outcomes against a generated JSONL fixture.

This evaluator does not invoke a runtime router. It consumes observations
captured by a human or an external fresh-context adapter and keeps direct,
inferred, and unobservable evidence separate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable

CATEGORIES = ("positive", "negative", "confusable", "composition")
DECISIONS = {"select", "reject", "compose", "unknown"}
EVIDENCE_LEVELS = {"direct", "inferred", "unobservable"}


def load_jsonl(path: Path, label: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc
    for line_number, raw_line in enumerate(lines, 1):
        if not raw_line.strip():
            continue
        try:
            value = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{label} line {line_number} is not valid JSON: {exc.msg}"
            ) from exc
        if not isinstance(value, dict):
            raise ValueError(f"{label} line {line_number} must be a JSON object")
        records.append(value)
    if not records:
        raise ValueError(f"{label} must contain at least one JSON object")
    return records


def string_list(value: Any) -> bool:
    return (
        isinstance(value, list)
        and all(isinstance(item, str) and item.strip() for item in value)
        and len(value) == len(set(value))
    )


def fixture_fingerprint(records: Iterable[dict[str, Any]]) -> str:
    """Hash fixture meaning rather than platform-specific JSONL bytes."""
    canonical = json.dumps(
        list(records),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def index_fixture(records: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for position, record in enumerate(records, 1):
        case_id = record.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"fixture record {position} has no non-empty id")
        if case_id in indexed:
            raise ValueError(f"fixture contains duplicate id: {case_id}")
        if record.get("category") not in CATEGORIES:
            raise ValueError(f"fixture {case_id} has an unsupported category")
        if (
            not isinstance(record.get("target_skill"), str)
            or not record["target_skill"].strip()
        ):
            raise ValueError(f"fixture {case_id} has no target_skill")
        target = record["target_skill"]
        expected = record.get("expected")
        if (
            not isinstance(expected, dict)
            or expected.get("decision") not in DECISIONS - {"unknown"}
        ):
            raise ValueError(f"fixture {case_id} has an invalid expected route")
        if expected["decision"] in {"select", "reject"} and not string_list(
            expected.get("skills")
        ):
            raise ValueError(f"fixture {case_id} expected.skills must be a unique string array")
        if expected["decision"] == "select" and expected["skills"] != [target]:
            raise ValueError(
                f"fixture {case_id} select must contain only the target skill"
            )
        if expected["decision"] == "reject" and target in expected["skills"]:
            raise ValueError(f"fixture {case_id} reject cannot contain the target skill")
        if expected["decision"] == "compose":
            if not isinstance(expected.get("primary"), str) or not expected["primary"].strip():
                raise ValueError(f"fixture {case_id} composition has no primary skill")
            if not string_list(expected.get("supporting")) or not expected["supporting"]:
                raise ValueError(
                    f"fixture {case_id} composition needs at least one supporting skill"
                )
            if expected["primary"] in expected["supporting"]:
                raise ValueError(
                    f"fixture {case_id} composition repeats the primary skill"
                )
            if target not in {expected["primary"], *expected["supporting"]}:
                raise ValueError(
                    f"fixture {case_id} composition must include the target skill"
                )
        indexed[case_id] = record
    return indexed


def index_observations(
    records: Iterable[dict[str, Any]], fixture_ids: set[str]
) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for position, record in enumerate(records, 1):
        case_id = record.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"observation record {position} has no non-empty id")
        if case_id in indexed:
            raise ValueError(f"observations contain duplicate id: {case_id}")
        if case_id not in fixture_ids:
            raise ValueError(f"observation references unknown fixture id: {case_id}")

        actual = record.get("actual")
        evidence = record.get("evidence")
        if not isinstance(actual, dict):
            raise ValueError(f"observation {case_id} has no actual object")
        if not isinstance(evidence, dict):
            raise ValueError(f"observation {case_id} has no evidence object")

        decision = actual.get("decision")
        level = evidence.get("level")
        if decision not in DECISIONS:
            raise ValueError(f"observation {case_id} has an invalid actual decision")
        if level not in EVIDENCE_LEVELS:
            raise ValueError(f"observation {case_id} has an invalid evidence level")
        if not isinstance(evidence.get("fresh_context"), bool):
            raise ValueError(f"observation {case_id} must record fresh_context as boolean")
        if not isinstance(evidence.get("source"), str) or not evidence["source"].strip():
            raise ValueError(f"observation {case_id} must record a non-empty evidence source")

        skills = actual.get("skills", [])
        supporting = actual.get("supporting", [])
        primary = actual.get("primary")
        if not string_list(skills):
            raise ValueError(f"observation {case_id} actual.skills must be a unique string array")
        if not string_list(supporting):
            raise ValueError(
                f"observation {case_id} actual.supporting must be a unique string array"
            )
        if primary is not None and (not isinstance(primary, str) or not primary.strip()):
            raise ValueError(f"observation {case_id} actual.primary must be null or non-empty")

        if level == "unobservable":
            if decision != "unknown" or skills or supporting or primary is not None:
                raise ValueError(
                    f"observation {case_id} unobservable evidence must use decision=unknown "
                    "and contain no route claims"
                )
        elif decision == "unknown":
            raise ValueError(
                f"observation {case_id} direct/inferred evidence cannot use decision=unknown"
            )
        elif decision == "select":
            if len(skills) != 1 or primary is not None or supporting:
                raise ValueError(
                    f"observation {case_id} select must have exactly one skill and no "
                    "composition fields"
                )
        elif decision == "reject":
            if primary is not None or supporting:
                raise ValueError(
                    f"observation {case_id} reject cannot contain composition fields"
                )
        elif decision == "compose":
            if skills or primary is None or not supporting:
                raise ValueError(
                    f"observation {case_id} compose needs primary/supporting and no skills"
                )
        indexed[case_id] = record
    return indexed


def score_case(
    case: dict[str, Any], observation: dict[str, Any] | None
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": case["id"],
        "category": case["category"],
        "expected": case["expected"],
        "observed": observation is not None,
        "scorable": False,
        "correct": None,
    }
    if observation is None:
        result["status"] = "missing"
        return result

    actual = observation["actual"]
    evidence = observation["evidence"]
    result["actual"] = actual
    result["evidence"] = evidence
    if evidence["level"] == "unobservable":
        result["status"] = "unobservable"
        return result

    expected = case["expected"]
    expected_decision = expected["decision"]
    actual_decision = actual["decision"]
    target = case["target_skill"]
    actual_skills = set(actual.get("skills", []))
    expected_skills = set(expected.get("skills", []))
    correct = False
    reason = "route does not match the expected decision"

    if expected_decision == "select":
        correct = actual_decision == "select" and actual_skills == expected_skills
        reason = "target skill was not the exact selected route"
    elif expected_decision == "reject":
        target_rejected = actual_decision == "reject" and target not in actual_skills
        alternative_matches = not expected_skills or actual_skills == expected_skills
        correct = target_rejected and alternative_matches
        reason = "target was selected or the expected alternative route did not match"
    elif expected_decision == "compose":
        correct = (
            actual_decision == "compose"
            and actual.get("primary") == expected.get("primary")
            and set(actual.get("supporting", [])) == set(expected.get("supporting", []))
        )
        reason = "primary or supporting skill composition did not match"

    result["scorable"] = True
    result["correct"] = correct
    result["status"] = "pass" if correct else "fail"
    if not correct:
        result["failure_reason"] = reason
    return result


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    observed = sum(bool(item["observed"]) for item in results)
    scorable = [item for item in results if item["scorable"]]
    direct = [
        item
        for item in scorable
        if item.get("evidence", {}).get("level") == "direct"
    ]
    inferred = [
        item
        for item in scorable
        if item.get("evidence", {}).get("level") == "inferred"
    ]
    direct_fresh = [
        item
        for item in direct
        if item.get("evidence", {}).get("fresh_context") is True
    ]

    def accuracy(items: list[dict[str, Any]]) -> float | None:
        if not items:
            return None
        return round(sum(bool(item["correct"]) for item in items) / len(items), 4)

    return {
        "total_cases": total,
        "observations_provided": observed,
        "missing_cases": total - observed,
        "unobservable_cases": sum(item["status"] == "unobservable" for item in results),
        "scorable_cases": len(scorable),
        "correct_cases": sum(bool(item["correct"]) for item in scorable),
        "incorrect_cases": sum(item["correct"] is False for item in scorable),
        "accuracy": accuracy(scorable),
        "direct_cases": len(direct),
        "direct_accuracy": accuracy(direct),
        "direct_fresh_cases": len(direct_fresh),
        "direct_fresh_accuracy": accuracy(direct_fresh),
        "inferred_cases": len(inferred),
        "inferred_accuracy": accuracy(inferred),
        "fresh_context_observations": sum(
            item.get("evidence", {}).get("fresh_context") is True for item in results
        ),
        "direct_coverage": round(len(direct) / total, 4) if total else 0.0,
        "direct_fresh_coverage": (
            round(len(direct_fresh) / total, 4) if total else 0.0
        ),
    }


def regression(
    current_results: list[dict[str, Any]], baseline: dict[str, Any] | None
) -> dict[str, Any] | None:
    if baseline is None:
        return None
    baseline_results = baseline.get("results")
    if not isinstance(baseline_results, list):
        raise ValueError("baseline report has no results array")
    previous = {
        item.get("id"): item
        for item in baseline_results
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    new_failures: list[str] = []
    resolved_failures: list[str] = []
    unchanged_failures: list[str] = []
    not_comparable: list[str] = []
    for item in current_results:
        old = previous.get(item["id"])
        if (
            old is None
            or not old.get("scorable")
            or not item.get("scorable")
            or old.get("expected") != item.get("expected")
        ):
            not_comparable.append(item["id"])
        elif old.get("correct") is True and item.get("correct") is False:
            new_failures.append(item["id"])
        elif old.get("correct") is False and item.get("correct") is True:
            resolved_failures.append(item["id"])
        elif item.get("correct") is False:
            unchanged_failures.append(item["id"])
    return {
        "new_failures": new_failures,
        "resolved_failures": resolved_failures,
        "unchanged_failures": unchanged_failures,
        "not_comparable": not_comparable,
    }


def build_report(
    fixture_path: Path,
    fixture: dict[str, dict[str, Any]],
    observations: dict[str, dict[str, Any]],
    baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    results = [score_case(case, observations.get(case_id)) for case_id, case in fixture.items()]
    category_metrics = {
        category: summarize([item for item in results if item["category"] == category])
        for category in CATEGORIES
    }
    report: dict[str, Any] = {
        "schema": "skill-routing-evaluation/v1",
        "fixture": str(fixture_path),
        "fixture_sha256": fixture_fingerprint(fixture.values()),
        "evidence_policy": {
            "direct": "Runtime or trace explicitly surfaced the selected skill route.",
            "inferred": "Route was inferred from external behavior or output and is not router telemetry.",
            "unobservable": "The environment did not expose enough evidence to claim a route.",
        },
        "summary": summarize(results),
        "categories": category_metrics,
        "results": results,
    }
    comparison = regression(results, baseline)
    if comparison is not None:
        report["regression"] = comparison
        baseline_hash = baseline.get("fixture_sha256")
        report["baseline_fixture_matches"] = baseline_hash == report["fixture_sha256"]
    return report


def load_baseline(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid baseline report: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("baseline report must be a JSON object")
    return value


def text_report(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        f"Cases: {summary['total_cases']} total, {summary['scorable_cases']} scorable, "
        f"{summary['missing_cases']} missing, {summary['unobservable_cases']} unobservable.",
        f"Accuracy: {summary['accuracy']} overall; {summary['direct_accuracy']} direct "
        f"({summary['direct_coverage']:.1%} coverage); {summary['inferred_accuracy']} inferred.",
        f"Fresh direct: {summary['direct_fresh_accuracy']} accuracy "
        f"({summary['direct_fresh_coverage']:.1%} coverage).",
    ]
    for category in CATEGORIES:
        metric = report["categories"][category]
        lines.append(
            f"{category:11} {metric['correct_cases']}/{metric['scorable_cases']} correct "
            f"(accuracy={metric['accuracy']})"
        )
    if "regression" in report:
        comparison = report["regression"]
        lines.append(
            "Regression: "
            f"{len(comparison['new_failures'])} new failures, "
            f"{len(comparison['resolved_failures'])} resolved."
        )
        if not report.get("baseline_fixture_matches"):
            lines.append("WARNING: baseline fixture fingerprint differs from the current fixture.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="generated routing-tests.jsonl")
    parser.add_argument("--observations", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, help="previous JSON evaluation report")
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument(
        "--fail-on", choices=("never", "incorrect", "regression"), default="never"
    )
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--min-direct-coverage", type=float, default=0.0)
    parser.add_argument("--min-direct-fresh-coverage", type=float, default=0.0)
    args = parser.parse_args()

    if not 0.0 <= args.min_direct_coverage <= 1.0:
        print("ERROR: --min-direct-coverage must be between 0 and 1", file=sys.stderr)
        return 2
    if not 0.0 <= args.min_direct_fresh_coverage <= 1.0:
        print(
            "ERROR: --min-direct-fresh-coverage must be between 0 and 1",
            file=sys.stderr,
        )
        return 2
    try:
        fixture_records = load_jsonl(args.fixture, "fixture")
        fixture = index_fixture(fixture_records)
        observation_records = load_jsonl(args.observations, "observations")
        observations = index_observations(observation_records, set(fixture))
        baseline = load_baseline(args.baseline)
        report = build_report(args.fixture, fixture, observations, baseline)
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
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"WROTE evaluation report to {args.output}", file=sys.stderr)
    print(rendered)

    summary = report["summary"]
    if args.require_complete and summary["scorable_cases"] != summary["total_cases"]:
        return 4
    if summary["direct_coverage"] < args.min_direct_coverage:
        return 4
    if summary["direct_fresh_coverage"] < args.min_direct_fresh_coverage:
        return 4
    if args.fail_on == "incorrect" and summary["incorrect_cases"]:
        return 3
    if (
        args.fail_on == "regression"
        and report.get("regression", {}).get("new_failures")
    ):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
