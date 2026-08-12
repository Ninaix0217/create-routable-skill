from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "create-routable-skill"
SCRIPTS = SKILL / "scripts"
FIXTURES = SKILL / "references" / "semantic-review-fixtures.json"
REFERENCE_OUTPUT = SKILL / "references" / "semantic-review-reference-output.jsonl"

sys.path.insert(0, str(SCRIPTS))
try:
    import benchmark_semantic_review as semantic_benchmark
    import run_blind_semantic_benchmark as blind_runner
finally:
    sys.path.pop(0)


class BlindSemanticRunnerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = semantic_benchmark.load_suite(FIXTURES)
        cls.outputs = semantic_benchmark.load_outputs(REFERENCE_OUTPUT)

    def artifacts(self):
        suite = copy.deepcopy(self.suite)
        outputs = copy.deepcopy(self.outputs)
        payload, manifest = blind_runner.prepare(suite)
        capture = blind_runner.build_capture(
            manifest,
            outputs,
            "independent-reviewer-a",
            {"adapter": "manual-transfer"},
        )
        return suite, payload, manifest, capture

    def test_prepare_exports_only_reviewer_visible_fixture_fields(self):
        _, payload, _, _ = self.artifacts()

        self.assertEqual(blind_runner.PAYLOAD_SCHEMA, payload["schema"])
        self.assertEqual(len(self.suite["fixtures"]), len(payload["fixtures"]))
        for fixture in payload["fixtures"]:
            self.assertEqual(
                {"id", "scenario", "why_interesting", "input"}, set(fixture)
            )

    def test_prepare_never_exports_expectation_fields(self):
        _, payload, manifest, _ = self.artifacts()
        serialized = json.dumps(
            {"payload": payload, "manifest": manifest},
            ensure_ascii=False,
            sort_keys=True,
        )

        for forbidden in (
            '"expectation"',
            '"required_concepts"',
            '"allowed_finding_codes"',
            '"forbidden_finding_codes"',
            '"expected_evidence"',
            '"abstention_policy"',
            '"global_forbidden_claims"',
        ):
            self.assertNotIn(forbidden, serialized)

    def test_payload_and_manifest_fingerprints_are_deterministic(self):
        first_payload, first_manifest = blind_runner.prepare(copy.deepcopy(self.suite))
        second_payload, second_manifest = blind_runner.prepare(copy.deepcopy(self.suite))

        self.assertEqual(
            blind_runner.canonical_fingerprint(first_payload),
            blind_runner.canonical_fingerprint(second_payload),
        )
        self.assertEqual(first_manifest, second_manifest)

    def test_manifest_suite_mismatch_is_rejected(self):
        suite, payload, manifest, capture = self.artifacts()
        suite["fixtures"][0]["scenario"] += " changed"

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertIn(
            "manifest suite fingerprint is stale or mismatched", report["errors"]
        )

    def test_rebound_modified_payload_is_rejected(self):
        suite, payload, manifest, _ = self.artifacts()
        payload["fixtures"][0]["scenario"] += " changed"
        manifest["reviewer_payload"]["fingerprint"] = (
            blind_runner.canonical_fingerprint(payload)
        )
        capture = blind_runner.build_capture(manifest, copy.deepcopy(self.outputs), "r")

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertIn(
            "reviewer payload content does not match current suite projection",
            report["errors"],
        )

    def test_missing_fixture_output_is_rejected(self):
        suite, payload, manifest, capture = self.artifacts()
        missing_id = capture["outputs"].pop()["fixture_id"]

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertTrue(
            any(missing_id in error for error in report["errors"]), report["errors"]
        )

    def test_duplicate_fixture_output_is_rejected(self):
        suite, payload, manifest, capture = self.artifacts()
        capture["outputs"].append(copy.deepcopy(capture["outputs"][0]))

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertTrue(
            any("duplicate fixture outputs" in error for error in report["errors"])
        )

    def test_unexpected_fixture_id_is_rejected(self):
        suite, payload, manifest, capture = self.artifacts()
        capture["outputs"][0]["fixture_id"] = "not-in-suite"

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertTrue(
            any("unexpected fixture IDs" in error for error in report["errors"])
        )

    def test_stale_suite_fingerprint_is_rejected_even_with_fresh_capture(self):
        suite, payload, manifest, _ = self.artifacts()
        manifest["suite"]["fingerprint"] = "0" * 64
        capture = blind_runner.build_capture(manifest, copy.deepcopy(self.outputs), "r")

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertIn(
            "manifest suite fingerprint is stale or mismatched", report["errors"]
        )

    def test_valid_capture_verifies(self):
        suite, payload, manifest, capture = self.artifacts()

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(
            blind_runner.canonical_fingerprint(manifest),
            capture["manifest_fingerprint"],
        )
        self.assertEqual("independent-reviewer-a", capture["reviewer_identifier"])

    def test_malformed_capture_is_rejected(self):
        suite, payload, manifest, capture = self.artifacts()
        capture["outputs"][0]["findings"] = "not-an-array"
        capture["external_metadata"] = []

        report = blind_runner.verify(suite, payload, manifest, capture)

        self.assertFalse(report["valid"])
        self.assertTrue(any("findings must be an array" in e for e in report["errors"]))
        self.assertIn("capture external_metadata must be an object", report["errors"])

    def test_score_delegates_to_existing_semantic_benchmark(self):
        suite, payload, manifest, capture = self.artifacts()
        original = blind_runner.semantic_benchmark.benchmark

        with mock.patch.object(
            blind_runner.semantic_benchmark, "benchmark", wraps=original
        ) as delegated:
            report = blind_runner.score(suite, payload, manifest, capture)

        delegated.assert_called_once_with(suite, capture["outputs"])
        self.assertIsNotNone(report["benchmark"])

    def test_run_report_is_deterministic(self):
        suite, payload, manifest, capture = self.artifacts()

        first = blind_runner.score(suite, payload, manifest, capture)
        second = blind_runner.score(suite, payload, manifest, capture)

        self.assertEqual(
            json.dumps(first, ensure_ascii=False, sort_keys=True),
            json.dumps(second, ensure_ascii=False, sort_keys=True),
        )

    def test_reference_output_keeps_existing_scorer_result(self):
        suite, payload, manifest, capture = self.artifacts()
        direct = semantic_benchmark.benchmark(suite, copy.deepcopy(self.outputs))

        through_runner = blind_runner.score(suite, payload, manifest, capture)

        self.assertTrue(through_runner["verification"]["valid"])
        self.assertEqual(direct, through_runner["benchmark"])


if __name__ == "__main__":
    unittest.main()
