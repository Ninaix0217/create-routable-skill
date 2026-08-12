#!/usr/bin/env python3
"""Prepare, capture, verify, and score blind semantic-review benchmark runs."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import benchmark_semantic_review as semantic_benchmark

PROTOCOL_VERSION = "1"
PAYLOAD_SCHEMA = "skill-routing-blind-payload/v1"
MANIFEST_SCHEMA = "skill-routing-blind-manifest/v1"
CAPTURE_SCHEMA = "skill-routing-blind-capture/v1"
VERIFICATION_SCHEMA = "skill-routing-blind-verification/v1"
RUN_REPORT_SCHEMA = "skill-routing-blind-run-report/v1"
VISIBLE_FIXTURE_FIELDS = ("id", "scenario", "why_interesting", "input")


def canonical_fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def suite_fingerprint(suite: dict[str, Any]) -> str:
    return canonical_fingerprint(suite)


def prepare(suite: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    semantic_benchmark.validate_suite(suite)
    fixtures = [
        {field: fixture[field] for field in VISIBLE_FIXTURE_FIELDS}
        for fixture in suite["fixtures"]
    ]
    payload = {
        "schema": PAYLOAD_SCHEMA,
        "fixtures": fixtures,
    }
    fixture_ids = [fixture["id"] for fixture in fixtures]
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "protocol_version": PROTOCOL_VERSION,
        "suite": {
            "schema": suite["schema"],
            "name": suite.get("name"),
            "fingerprint": suite_fingerprint(suite),
        },
        "reviewer_payload": {
            "schema": PAYLOAD_SCHEMA,
            "fingerprint": canonical_fingerprint(payload),
        },
        "fixture_count": len(fixtures),
        "fixture_ids": fixture_ids,
        "scorer_compatibility": {
            "reviewer_output_schema": semantic_benchmark.OUTPUT_SCHEMA,
            "benchmark_report_schema": semantic_benchmark.REPORT_SCHEMA,
        },
        "creation_metadata": {
            "generator": "run_blind_semantic_benchmark.py",
            "canonicalization": "sorted-key compact JSON encoded as UTF-8",
            "reproducible": True,
        },
    }
    return payload, manifest


def build_capture(
    manifest: dict[str, Any],
    outputs: list[dict[str, Any]],
    reviewer_identifier: str,
    external_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(reviewer_identifier, str) or not reviewer_identifier.strip():
        raise ValueError("reviewer_identifier must be a non-empty free-text label")
    if not isinstance(outputs, list):
        raise ValueError("outputs must be an array")
    if external_metadata is not None and not isinstance(external_metadata, dict):
        raise ValueError("external_metadata must be an object when provided")
    capture: dict[str, Any] = {
        "schema": CAPTURE_SCHEMA,
        "manifest_fingerprint": canonical_fingerprint(manifest),
        "reviewer_identifier": reviewer_identifier,
        "outputs": outputs,
    }
    if external_metadata is not None:
        capture["external_metadata"] = external_metadata
    return capture


def _check_payload(payload: Any, errors: list[str]) -> list[str]:
    if not isinstance(payload, dict):
        errors.append("reviewer payload must be a JSON object")
        return []
    if payload.get("schema") != PAYLOAD_SCHEMA:
        errors.append(f"reviewer payload schema must be {PAYLOAD_SCHEMA}")
    extra_top_level = sorted(set(payload) - {"schema", "fixtures"})
    if extra_top_level:
        errors.append(f"reviewer payload contains unexpected fields: {extra_top_level}")
    fixtures = payload.get("fixtures")
    if not isinstance(fixtures, list):
        errors.append("reviewer payload fixtures must be an array")
        return []
    ids: list[str] = []
    allowed = set(VISIBLE_FIXTURE_FIELDS)
    for index, fixture in enumerate(fixtures):
        if not isinstance(fixture, dict):
            errors.append(f"reviewer payload fixtures[{index}] must be an object")
            continue
        fields = set(fixture)
        if fields != allowed:
            missing = sorted(allowed - fields)
            unexpected = sorted(fields - allowed)
            errors.append(
                f"reviewer payload fixtures[{index}] fields mismatch: "
                f"missing={missing} unexpected={unexpected}"
            )
        fixture_id = fixture.get("id")
        if isinstance(fixture_id, str) and fixture_id:
            ids.append(fixture_id)
        else:
            errors.append(f"reviewer payload fixtures[{index}].id must be non-empty")
    return ids


def _check_manifest(manifest: Any, errors: list[str]) -> None:
    if not isinstance(manifest, dict):
        errors.append("manifest must be a JSON object")
        return
    if manifest.get("schema") != MANIFEST_SCHEMA:
        errors.append(f"manifest schema must be {MANIFEST_SCHEMA}")
    if manifest.get("protocol_version") != PROTOCOL_VERSION:
        errors.append(f"manifest protocol_version must be {PROTOCOL_VERSION}")
    suite_identity = manifest.get("suite")
    if not isinstance(suite_identity, dict):
        errors.append("manifest suite identity must be an object")
    payload_identity = manifest.get("reviewer_payload")
    if not isinstance(payload_identity, dict):
        errors.append("manifest reviewer_payload identity must be an object")
    fixture_ids = manifest.get("fixture_ids")
    if not isinstance(fixture_ids, list) or not all(
        isinstance(item, str) and item for item in fixture_ids
    ):
        errors.append("manifest fixture_ids must be a non-empty string array")
    elif len(fixture_ids) != len(set(fixture_ids)):
        errors.append("manifest fixture_ids contains duplicates")
    if not isinstance(manifest.get("fixture_count"), int):
        errors.append("manifest fixture_count must be an integer")
    compatibility = manifest.get("scorer_compatibility")
    if not isinstance(compatibility, dict):
        errors.append("manifest scorer_compatibility must be an object")
    else:
        if compatibility.get("reviewer_output_schema") != semantic_benchmark.OUTPUT_SCHEMA:
            errors.append("manifest reviewer output schema is incompatible with scorer")
        if compatibility.get("benchmark_report_schema") != semantic_benchmark.REPORT_SCHEMA:
            errors.append("manifest benchmark report schema is incompatible with scorer")


def _check_capture(capture: Any, errors: list[str]) -> list[str]:
    if not isinstance(capture, dict):
        errors.append("capture must be a JSON object")
        return []
    if capture.get("schema") != CAPTURE_SCHEMA:
        errors.append(f"capture schema must be {CAPTURE_SCHEMA}")
    if not isinstance(capture.get("manifest_fingerprint"), str):
        errors.append("capture manifest_fingerprint must be a string")
    reviewer = capture.get("reviewer_identifier")
    if not isinstance(reviewer, str) or not reviewer.strip():
        errors.append("capture reviewer_identifier must be a non-empty free-text label")
    if "external_metadata" in capture and not isinstance(
        capture["external_metadata"], dict
    ):
        errors.append("capture external_metadata must be an object")
    outputs = capture.get("outputs")
    if not isinstance(outputs, list):
        errors.append("capture outputs must be an array")
        return []
    ids: list[str] = []
    for index, output in enumerate(outputs):
        if not isinstance(output, dict):
            errors.append(f"capture outputs[{index}] must be an object")
            continue
        if output.get("schema") != semantic_benchmark.OUTPUT_SCHEMA:
            errors.append(
                f"capture outputs[{index}].schema must be "
                f"{semantic_benchmark.OUTPUT_SCHEMA}"
            )
        fixture_id = output.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id:
            errors.append(f"capture outputs[{index}].fixture_id must be non-empty")
        else:
            ids.append(fixture_id)
        if not isinstance(output.get("findings"), list):
            errors.append(f"capture outputs[{index}].findings must be an array")
    return ids


def verify(
    suite: dict[str, Any],
    payload: dict[str, Any],
    manifest: dict[str, Any],
    capture: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []
    expected_payload: dict[str, Any] | None = None
    expected_manifest: dict[str, Any] | None = None
    try:
        semantic_benchmark.validate_suite(suite)
        expected_payload, expected_manifest = prepare(suite)
    except ValueError as exc:
        errors.append(f"fixture suite is invalid: {exc}")

    payload_ids = _check_payload(payload, errors)
    _check_manifest(manifest, errors)
    output_ids = _check_capture(capture, errors)

    expected_suite_fingerprint = suite_fingerprint(suite)
    expected_payload_fingerprint = canonical_fingerprint(payload)
    expected_manifest_fingerprint = canonical_fingerprint(manifest)
    if (
        expected_payload is not None
        and expected_payload_fingerprint != canonical_fingerprint(expected_payload)
    ):
        errors.append("reviewer payload content does not match current suite projection")
    if (
        expected_manifest is not None
        and expected_manifest_fingerprint != canonical_fingerprint(expected_manifest)
    ):
        errors.append("manifest content does not match current suite and protocol")
    suite_identity = manifest.get("suite") if isinstance(manifest, dict) else None
    payload_identity = (
        manifest.get("reviewer_payload") if isinstance(manifest, dict) else None
    )
    if isinstance(suite_identity, dict):
        if suite_identity.get("schema") != suite.get("schema"):
            errors.append("manifest suite schema does not match current suite")
        if suite_identity.get("name") != suite.get("name"):
            errors.append("manifest suite name does not match current suite")
        if suite_identity.get("fingerprint") != expected_suite_fingerprint:
            errors.append("manifest suite fingerprint is stale or mismatched")
    if isinstance(payload_identity, dict):
        if payload_identity.get("schema") != PAYLOAD_SCHEMA:
            errors.append("manifest payload schema does not match protocol")
        if payload_identity.get("fingerprint") != expected_payload_fingerprint:
            errors.append("manifest payload fingerprint does not match reviewer payload")
    if isinstance(capture, dict) and (
        capture.get("manifest_fingerprint") != expected_manifest_fingerprint
    ):
        errors.append("capture manifest fingerprint does not match manifest")

    suite_ids = [
        fixture.get("id")
        for fixture in suite.get("fixtures", [])
        if isinstance(fixture, dict) and isinstance(fixture.get("id"), str)
    ]
    manifest_ids = manifest.get("fixture_ids") if isinstance(manifest, dict) else None
    if manifest_ids != suite_ids:
        errors.append("manifest fixture IDs do not match current suite order")
    if isinstance(manifest, dict) and manifest.get("fixture_count") != len(suite_ids):
        errors.append("manifest fixture count does not match current suite")
    if payload_ids != suite_ids:
        errors.append("reviewer payload fixture IDs do not match current suite order")

    duplicate_ids = sorted({item for item in output_ids if output_ids.count(item) > 1})
    if duplicate_ids:
        errors.append(f"capture contains duplicate fixture outputs: {duplicate_ids}")
    missing_ids = [item for item in suite_ids if item not in set(output_ids)]
    if missing_ids:
        errors.append(f"capture is missing fixture outputs: {missing_ids}")
    unexpected_ids = sorted(set(output_ids) - set(suite_ids))
    if unexpected_ids:
        errors.append(f"capture contains unexpected fixture IDs: {unexpected_ids}")

    return {
        "schema": VERIFICATION_SCHEMA,
        "valid": not errors,
        "errors": errors,
        "identity": {
            "suite_fingerprint": expected_suite_fingerprint,
            "reviewer_payload_fingerprint": expected_payload_fingerprint,
            "manifest_fingerprint": expected_manifest_fingerprint,
            "fixture_count": len(suite_ids),
            "fixture_ids": suite_ids,
        },
        "claim_boundary": (
            "Verification establishes protocol-level expectation isolation and "
            "artifact identity only. It cannot establish what an external reviewer saw."
        ),
    }


def score(
    suite: dict[str, Any],
    payload: dict[str, Any],
    manifest: dict[str, Any],
    capture: dict[str, Any],
) -> dict[str, Any]:
    verification = verify(suite, payload, manifest, capture)
    benchmark_report = None
    if verification["valid"]:
        benchmark_report = semantic_benchmark.benchmark(suite, capture["outputs"])
    return {
        "schema": RUN_REPORT_SCHEMA,
        "verification": verification,
        "benchmark": benchmark_report,
        "claim_boundary": (
            "This run report binds reviewer output to a prepared fixture payload and "
            "delegates fixture-defined scoring. It does not execute or measure a Router."
        ),
    }


def _load_protocol_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], ...]:
    suite = semantic_benchmark.load_suite(args.fixtures)
    payload = read_json(args.payload, "reviewer payload")
    manifest = read_json(args.manifest, "blind benchmark manifest")
    capture = read_json(args.capture, "blind benchmark capture")
    return suite, payload, manifest, capture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare_parser = subparsers.add_parser("prepare")
    prepare_parser.add_argument("fixtures", type=Path)
    prepare_parser.add_argument("--payload", required=True, type=Path)
    prepare_parser.add_argument("--manifest", required=True, type=Path)

    capture_parser = subparsers.add_parser("capture")
    capture_parser.add_argument("manifest", type=Path)
    capture_parser.add_argument("--outputs", required=True, type=Path)
    capture_parser.add_argument("--reviewer-id", required=True)
    capture_parser.add_argument("--external-metadata", type=Path)
    capture_parser.add_argument("--output", required=True, type=Path)

    for command in ("verify", "score"):
        command_parser = subparsers.add_parser(command)
        command_parser.add_argument("fixtures", type=Path)
        command_parser.add_argument("--payload", required=True, type=Path)
        command_parser.add_argument("--manifest", required=True, type=Path)
        command_parser.add_argument("--capture", required=True, type=Path)
        command_parser.add_argument("--output", type=Path)

    args = parser.parse_args()
    try:
        if args.command == "prepare":
            suite = semantic_benchmark.load_suite(args.fixtures)
            payload, manifest = prepare(suite)
            write_json(args.payload, payload)
            write_json(args.manifest, manifest)
            print(
                json.dumps(
                    {
                        "payload": str(args.payload),
                        "manifest": str(args.manifest),
                        "manifest_fingerprint": canonical_fingerprint(manifest),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        if args.command == "capture":
            manifest = read_json(args.manifest, "blind benchmark manifest")
            outputs = semantic_benchmark.load_outputs(args.outputs)
            external_metadata = (
                read_json(args.external_metadata, "external metadata")
                if args.external_metadata
                else None
            )
            capture = build_capture(
                manifest, outputs, args.reviewer_id, external_metadata
            )
            write_json(args.output, capture)
            print(
                json.dumps(
                    {
                        "capture": str(args.output),
                        "manifest_fingerprint": capture["manifest_fingerprint"],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        suite, payload, manifest, capture = _load_protocol_inputs(args)
        report = (
            verify(suite, payload, manifest, capture)
            if args.command == "verify"
            else score(suite, payload, manifest, capture)
        )
        if args.output:
            write_json(args.output, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        valid = (
            report["valid"]
            if args.command == "verify"
            else report["verification"]["valid"]
        )
        return 0 if valid else 3
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
