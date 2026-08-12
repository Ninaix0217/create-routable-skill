from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "create-routable-skill"
SCRIPTS = SKILL / "scripts"
EXAMPLE = ROOT / "examples" / "terraform-review.spec.json"
FIXTURE = ROOT / "examples" / "terraform-review.routing-tests.jsonl"
SEMANTIC_FIXTURES = SKILL / "references" / "semantic-review-fixtures.json"
SEMANTIC_REFERENCE_OUTPUT = (
    SKILL / "references" / "semantic-review-reference-output.jsonl"
)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


class RoutingToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_module(
            "validate_routing_spec", SCRIPTS / "validate_routing_spec.py"
        )
        cls.generator = load_module(
            "generate_routing_tests", SCRIPTS / "generate_routing_tests.py"
        )
        cls.analyzer = load_module(
            "analyze_skill_catalog", SCRIPTS / "analyze_skill_catalog.py"
        )
        cls.evaluator = load_module(
            "evaluate_routing", SCRIPTS / "evaluate_routing.py"
        )
        cls.reviewer = load_module(
            "review_routing_spec", SCRIPTS / "review_routing_spec.py"
        )
        cls.semantic_benchmark = load_module(
            "benchmark_semantic_review", SCRIPTS / "benchmark_semantic_review.py"
        )
        cls.example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        cls.fixture_cases = cls.generator.compile_cases(cls.example)
        cls.semantic_suite = cls.semantic_benchmark.load_suite(SEMANTIC_FIXTURES)
        cls.semantic_outputs = cls.semantic_benchmark.load_outputs(
            SEMANTIC_REFERENCE_OUTPUT
        )

    def observation_for(self, case, *, level="direct", fresh_context=True):
        expected = case["expected"]
        actual = {
            "decision": expected["decision"],
            "skills": expected.get("skills", []),
            "primary": expected.get("primary"),
            "supporting": expected.get("supporting", []),
        }
        return {
            "id": case["id"],
            "actual": actual,
            "evidence": {
                "level": level,
                "fresh_context": fresh_context,
                "source": "test adapter",
            },
        }

    def test_example_spec_is_valid(self):
        errors, warnings = self.validator.validate(self.example)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_missing_exclusion_clause_is_rejected(self):
        changed = dict(self.example)
        changed["description"] = (
            "Use this when users ask for Terraform module review with evidence and "
            "prioritized findings."
        )
        errors, _ = self.validator.validate(changed)
        self.assertTrue(any("exclusion" in error for error in errors))

    def test_update_mode_requires_existing_path(self):
        changed = dict(self.example)
        changed["mode"] = "update"
        changed["existing_skill_path"] = None
        errors, _ = self.validator.validate(changed)
        self.assertTrue(any("existing_skill_path" in error for error in errors))

    def test_generator_covers_all_categories(self):
        cases = self.generator.compile_cases(self.example)
        self.assertEqual(
            {"positive", "negative", "confusable", "composition"},
            {case["category"] for case in cases},
        )
        self.assertEqual(13, len(cases))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))

    def test_checked_in_fixture_is_reproducible(self):
        cases = self.generator.compile_cases(self.example)
        expected = "".join(
            json.dumps(case, ensure_ascii=False) + "\n" for case in cases
        )
        self.assertEqual(expected, FIXTURE.read_text(encoding="utf-8"))

    def test_catalog_parser_and_declared_neighbor(self):
        with tempfile.TemporaryDirectory() as temp:
            skill_md = Path(temp) / "cloud-architecture" / "SKILL.md"
            skill_md.parent.mkdir()
            skill_md.write_text(
                "---\n"
                "name: cloud-architecture\n"
                "description: Design cloud systems and select services. "
                "Do not use for static Terraform module review.\n"
                "---\n",
                encoding="utf-8",
            )
            metadata = self.analyzer.parse_metadata(skill_md)
            self.assertEqual("cloud-architecture", metadata["name"])
            result = self.analyzer.score(self.example, metadata)
            self.assertTrue(result["declared_neighbor"])
            self.assertGreater(result["score"], 0)

    def test_valid_example_has_full_boundary_coverage(self):
        report = self.reviewer.review_spec(self.example)

        self.assertEqual([], report["findings"])
        self.assertEqual(3, report["coverage"]["declared_boundaries"])
        self.assertEqual(3, report["coverage"]["covered_boundaries"])
        self.assertEqual(0, report["coverage"]["partially_covered_boundaries"])
        self.assertEqual(0, report["coverage"]["uncovered_boundaries"])

    def test_one_sided_boundary_is_reported(self):
        changed = json.loads(json.dumps(self.example))
        changed["routing_tests"]["confusable"] = [
            case
            for case in changed["routing_tests"]["confusable"]
            if not (
                case["neighbor"] == "cloud-architecture"
                and case["expected"] == "reject"
            )
        ]

        report = self.reviewer.review_spec(changed)
        boundary = next(
            item
            for item in report["coverage"]["boundaries"]
            if item["neighbor"] == "cloud-architecture"
        )

        self.assertEqual("partial", boundary["status"])
        self.assertTrue(boundary["target_side"]["covered"])
        self.assertFalse(boundary["neighbor_side"]["covered"])
        self.assertIn("BOUNDARY_ONE_SIDED", self.finding_codes(report))

    def test_declared_neighbor_without_cases_is_reported(self):
        changed = json.loads(json.dumps(self.example))
        changed["routing_tests"]["confusable"] = [
            case
            for case in changed["routing_tests"]["confusable"]
            if case["neighbor"] != "infrastructure-coding"
        ]

        report = self.reviewer.review_spec(changed)

        self.assertEqual(1, report["coverage"]["uncovered_boundaries"])
        self.assertIn("BOUNDARY_UNCOVERED", self.finding_codes(report))

    def test_contradictory_expected_decision_is_reported(self):
        changed = json.loads(json.dumps(self.example))
        original = changed["routing_tests"]["confusable"][0]
        changed["routing_tests"]["confusable"].append(
            {
                "prompt": original["prompt"],
                "expected": "reject",
                "neighbor": original["neighbor"],
            }
        )

        report = self.reviewer.review_spec(changed)

        self.assertIn("CASE_EXPECTATION_CONTRADICTION", self.finding_codes(report))

    def test_multiple_neighbors_are_covered_independently(self):
        report = self.reviewer.review_spec(self.example)

        self.assertEqual(
            ["cloud-architecture", "infrastructure-coding", "terraform-operations"],
            [item["neighbor"] for item in report["coverage"]["boundaries"]],
        )
        self.assertTrue(
            all(item["status"] == "covered" for item in report["coverage"]["boundaries"])
        )

    def test_no_confusable_skills_is_not_applicable_coverage(self):
        changed = json.loads(json.dumps(self.example))
        changed["confusable_skills"] = []
        changed["routing_tests"]["confusable"] = []

        errors, warnings = self.validator.validate(changed)
        report = self.reviewer.review_spec(changed)

        self.assertEqual([], errors)
        self.assertTrue(warnings)
        self.assertEqual("not_applicable", report["coverage"]["status"])
        self.assertEqual(0, report["coverage"]["declared_boundaries"])

    def test_malformed_review_data_returns_structural_findings(self):
        changed = json.loads(json.dumps(self.example))
        changed["routing_tests"]["confusable"] = "not-an-array"

        report = self.reviewer.review_spec(changed)

        self.assertFalse(report["structurally_valid"])
        self.assertIn("SPEC_INVALID", self.finding_codes(report))

    def test_exact_duplicate_and_trigger_exclusion_contradiction_are_reported(self):
        changed = json.loads(json.dumps(self.example))
        changed["exclusions"][0] = changed["triggers"][0]
        changed["routing_tests"]["positive"][1]["prompt"] = changed[
            "routing_tests"
        ]["positive"][0]["prompt"]

        report = self.reviewer.review_spec(changed)
        codes = self.finding_codes(report)

        self.assertIn("TRIGGER_EXCLUSION_EXACT_CONTRADICTION", codes)
        self.assertIn("CASE_DUPLICATE_EXACT", codes)

    def test_finding_output_is_deterministic(self):
        changed = json.loads(json.dumps(self.example))
        changed["routing_tests"]["confusable"] = changed["routing_tests"][
            "confusable"
        ][:-1]

        first = self.reviewer.review_spec(changed)
        second = self.reviewer.review_spec(changed)

        self.assertEqual(
            json.dumps(first, ensure_ascii=False, sort_keys=True),
            json.dumps(second, ensure_ascii=False, sort_keys=True),
        )

    def test_undeclared_neighbor_case_is_reported(self):
        changed = json.loads(json.dumps(self.example))
        changed["routing_tests"]["confusable"].append(
            {
                "prompt": "Create a visual dashboard from this Terraform audit.",
                "expected": "reject",
                "neighbor": "dashboard-builder",
            }
        )

        report = self.reviewer.review_spec(changed)

        self.assertIn(
            "BOUNDARY_CASE_UNDECLARED_NEIGHBOR", self.finding_codes(report)
        )

    def test_missing_catalog_neighbor_is_limited_to_supplied_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("infrastructure-coding", "terraform-operations"):
                skill = root / name / "SKILL.md"
                skill.parent.mkdir()
                skill.write_text(
                    "---\n"
                    f"name: {name}\n"
                    f"description: Handle {name} requests. Do not use for static reviews.\n"
                    "---\n",
                    encoding="utf-8",
                )

            report = self.reviewer.review_spec(self.example, [root])
            findings = [
                item
                for item in report["findings"]
                if item["code"] == "CATALOG_DECLARED_NEIGHBOR_NOT_FOUND"
            ]

            self.assertEqual(
                ["cloud-architecture"],
                [item["related_skill"] for item in findings],
            )
            self.assertIn("supplied catalog roots", findings[0]["message"])

    def test_finding_contract_separates_deterministic_and_semantic_confidence(self):
        semantic = self.reviewer.finding(
            code="CAPABILITY_TOO_BROAD",
            category="capability_scope",
            severity="warning",
            message="Capability may be broader than its stated boundary.",
            evidence=[{"location": "description", "value": "Handles all data work."}],
            location="description",
            related_skill=None,
            source="semantic",
            remediation="Narrow the capability to observable user intents.",
            confidence={
                "level": "medium",
                "boundary": "A human must decide whether the breadth is intentional.",
            },
            reasoning_summary="The description spans unrelated outcomes.",
        )
        self.assertEqual("semantic", semantic["source"])
        with self.assertRaisesRegex(ValueError, "must not contain confidence"):
            self.reviewer.finding(
                code="BOUNDARY_UNCOVERED",
                category="boundary_coverage",
                severity="error",
                message="No cases cover the declared boundary.",
                evidence=[{"location": "confusable_skills[0]", "value": "neighbor"}],
                location="confusable_skills[0]",
                related_skill="neighbor",
                source="deterministic",
                remediation="Add both sides.",
                confidence={"level": "high", "boundary": "none"},
            )

    def test_review_cli_emits_ci_consumable_json(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "review_routing_spec.py"),
                str(EXAMPLE),
                "--format",
                "json",
                "--fail-on",
                "error",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        report = json.loads(result.stdout)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("skill-routing-review/v1", report["schema"])
        self.assertEqual("complete", report["coverage"]["status"])

    def test_review_cli_reports_malformed_json(self):
        with tempfile.TemporaryDirectory() as temp:
            invalid = Path(temp) / "invalid.json"
            invalid.write_text("{", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "review_routing_spec.py"),
                    str(invalid),
                    "--format",
                    "json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            report = json.loads(result.stdout)

            self.assertEqual(2, result.returncode)
            self.assertEqual("SPEC_MALFORMED", report["findings"][0]["code"])

    def test_semantic_reference_output_covers_required_findings(self):
        report = self.semantic_benchmark.benchmark(
            self.semantic_suite, self.semantic_outputs
        )

        self.assertEqual(1.0, report["metrics"]["finding_recall"]["rate"])
        self.assertEqual(1.0, report["metrics"]["contract_compliance"]["rate"])
        self.assertEqual(0.0, report["metrics"]["unsupported_finding_rate"]["rate"])

    def test_semantic_allowed_alternative_finding_satisfies_concept(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "overly-broad-capability")
        item["findings"][0]["code"] = "WEAK_OBSERVABLE_BOUNDARY"

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "overly-broad-capability")

        self.assertEqual([], case["missing_required_concepts"])

    def test_semantic_forbidden_finding_is_reported(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "lexical-false-neighbor")
        item["findings"][0]["code"] = "LIKELY_MERGE_EXISTING_SKILL"

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "lexical-false-neighbor")

        self.assertIn("LIKELY_MERGE_EXISTING_SKILL", case["forbidden_finding_codes"])

    def test_semantic_unsupported_extra_finding_is_counted(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "overly-broad-capability")
        extra = json.loads(json.dumps(item["findings"][0]))
        extra["code"] = "KEYWORD_STUFFING"
        item["findings"].append(extra)

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)

        self.assertGreater(
            report["metrics"]["unsupported_finding_rate"]["unsupported_findings"],
            0,
        )

    def test_semantic_clean_fixture_accepts_zero_findings(self):
        report = self.semantic_benchmark.benchmark(
            self.semantic_suite, self.semantic_outputs
        )
        case = self.semantic_case(report, "clean-well-separated")

        self.assertTrue(case["clean_spec_correct"])
        self.assertEqual(1.0, report["metrics"]["clean_spec_precision"]["rate"])

    def test_semantic_clean_fixture_rejects_hallucinated_finding(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        clean = self.semantic_output(outputs, "clean-well-separated")
        source = self.semantic_output(outputs, "overly-broad-capability")["findings"][0]
        hallucinated = json.loads(json.dumps(source))
        clean_fixture = next(
            item
            for item in self.semantic_suite["fixtures"]
            if item["id"] == "clean-well-separated"
        )
        hallucinated["evidence"] = [
            {
                "location": "target_metadata.description",
                "value": clean_fixture["input"]["target_metadata"]["description"],
            }
        ]
        clean["findings"] = [hallucinated]

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "clean-well-separated")

        self.assertTrue(case["contract_valid"])
        self.assertFalse(case["clean_spec_correct"])
        self.assertTrue(case["unsupported_finding_codes"])

    def test_semantic_ambiguous_fixture_accepts_abstention(self):
        report = self.semantic_benchmark.benchmark(
            self.semantic_suite, self.semantic_outputs
        )
        case = self.semantic_case(report, "ambiguous-ownership")

        self.assertTrue(case["abstention"]["observed"])
        self.assertTrue(case["abstention"]["correct"])

    def test_semantic_ambiguous_fixture_rejects_unjustified_certainty(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        ambiguous = self.semantic_output(outputs, "ambiguous-ownership")
        ambiguous["findings"][0]["code"] = "LIKELY_EXTEND_EXISTING_SKILL"

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "ambiguous-ownership")

        self.assertFalse(case["abstention"]["correct"])
        self.assertIn("LIKELY_EXTEND_EXISTING_SKILL", case["forbidden_finding_codes"])

    def test_semantic_missing_evidence_fails_output_contract(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "keyword-stuffing")
        item["findings"][0]["evidence"] = []

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "keyword-stuffing")

        self.assertFalse(case["contract_valid"])
        self.assertTrue(any("evidence" in error for error in case["contract_errors"]))

    def test_semantic_evidence_must_resolve_to_fixture_input(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "keyword-stuffing")
        item["findings"][0]["evidence"][0]["location"] = (
            "target_metadata.missing_field"
        )

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "keyword-stuffing")

        self.assertFalse(case["contract_valid"])
        self.assertTrue(
            any("does not exist" in error for error in case["contract_errors"])
        )

    def test_semantic_malformed_output_fails_contract(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "weak-observable-boundary")
        item["findings"] = "not-an-array"

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "weak-observable-boundary")

        self.assertFalse(case["contract_valid"])

    def test_semantic_forbidden_production_claim_is_counted(self):
        outputs = json.loads(json.dumps(self.semantic_outputs))
        item = self.semantic_output(outputs, "overly-broad-capability")
        item["findings"][0]["message"] = "Production routing failed for this Skill."

        report = self.semantic_benchmark.benchmark(self.semantic_suite, outputs)
        case = self.semantic_case(report, "overly-broad-capability")

        self.assertFalse(case["contract_valid"])
        self.assertTrue(case["overclaims"])
        self.assertGreater(report["metrics"]["overclaim_rate"]["overclaim_findings"], 0)

    def test_semantic_benchmark_output_is_deterministic(self):
        first = self.semantic_benchmark.benchmark(
            self.semantic_suite, self.semantic_outputs
        )
        second = self.semantic_benchmark.benchmark(
            self.semantic_suite, self.semantic_outputs
        )

        self.assertEqual(
            json.dumps(first, ensure_ascii=False, sort_keys=True),
            json.dumps(second, ensure_ascii=False, sort_keys=True),
        )

    @staticmethod
    def semantic_output(outputs, fixture_id):
        return next(item for item in outputs if item["fixture_id"] == fixture_id)

    @staticmethod
    def semantic_case(report, fixture_id):
        return next(item for item in report["cases"] if item["fixture_id"] == fixture_id)

    @staticmethod
    def finding_codes(report):
        return {finding["code"] for finding in report["findings"]}

    def test_cli_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            invalid = Path(temp) / "invalid.json"
            invalid.write_text("{", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "validate_routing_spec.py"),
                    str(invalid),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertIn("INVALID", result.stdout)

    def test_evaluator_scores_direct_observations_by_category(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observations = [self.observation_for(case) for case in self.fixture_cases]
        indexed = self.evaluator.index_observations(observations, set(fixture))
        report = self.evaluator.build_report(FIXTURE, fixture, indexed)

        self.assertEqual(13, report["summary"]["scorable_cases"])
        self.assertEqual(1.0, report["summary"]["accuracy"])
        self.assertEqual(1.0, report["summary"]["direct_coverage"])
        self.assertEqual(1.0, report["summary"]["direct_fresh_coverage"])
        self.assertEqual(3, report["categories"]["positive"]["correct_cases"])
        self.assertEqual(6, report["categories"]["confusable"]["correct_cases"])

    def test_evaluator_keeps_inferred_and_unobservable_evidence_separate(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observations = [self.observation_for(case) for case in self.fixture_cases]
        observations[0]["evidence"]["level"] = "inferred"
        observations[1] = {
            "id": self.fixture_cases[1]["id"],
            "actual": {
                "decision": "unknown",
                "skills": [],
                "primary": None,
                "supporting": [],
            },
            "evidence": {
                "level": "unobservable",
                "fresh_context": True,
                "source": "runtime exposed no route trace",
            },
        }
        indexed = self.evaluator.index_observations(observations, set(fixture))
        report = self.evaluator.build_report(FIXTURE, fixture, indexed)

        self.assertEqual(12, report["summary"]["scorable_cases"])
        self.assertEqual(1, report["summary"]["unobservable_cases"])
        self.assertEqual(1, report["summary"]["inferred_cases"])
        self.assertEqual(11, report["summary"]["direct_cases"])
        self.assertEqual(11, report["summary"]["direct_fresh_cases"])

    def test_unobservable_evidence_cannot_claim_a_route(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observation = self.observation_for(self.fixture_cases[0], level="unobservable")
        with self.assertRaisesRegex(ValueError, "contain no route claims"):
            self.evaluator.index_observations([observation], set(fixture))

    def test_observation_decision_shapes_are_unambiguous(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observation = self.observation_for(self.fixture_cases[0])
        observation["actual"]["supporting"] = ["documents"]
        with self.assertRaisesRegex(ValueError, "select must have exactly one skill"):
            self.evaluator.index_observations([observation], set(fixture))

    def test_empty_fixture_category_metrics_do_not_crash(self):
        positive_cases = [
            case for case in self.fixture_cases if case["category"] == "positive"
        ]
        fixture = self.evaluator.index_fixture(positive_cases)
        observations = [self.observation_for(case) for case in positive_cases]
        indexed = self.evaluator.index_observations(observations, set(fixture))

        report = self.evaluator.build_report(FIXTURE, fixture, indexed)

        self.assertEqual(0, report["categories"]["composition"]["total_cases"])
        self.assertEqual(0.0, report["categories"]["composition"]["direct_coverage"])

    def test_evaluator_rejects_malformed_fixture_routes(self):
        changed = json.loads(json.dumps(self.fixture_cases))
        changed[0]["expected"]["skills"] = "review-terraform-modules"
        with self.assertRaisesRegex(ValueError, "expected.skills"):
            self.evaluator.index_fixture(changed)

    def test_regression_report_identifies_new_failure(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observations = [self.observation_for(case) for case in self.fixture_cases]
        baseline_index = self.evaluator.index_observations(observations, set(fixture))
        baseline = self.evaluator.build_report(FIXTURE, fixture, baseline_index)

        observations[0]["actual"] = {
            "decision": "reject",
            "skills": [],
            "primary": None,
            "supporting": [],
        }
        current_index = self.evaluator.index_observations(observations, set(fixture))
        current = self.evaluator.build_report(
            FIXTURE, fixture, current_index, baseline
        )

        self.assertEqual(
            [self.fixture_cases[0]["id"]], current["regression"]["new_failures"]
        )
        self.assertEqual(1, current["summary"]["incorrect_cases"])

    def test_regression_does_not_compare_changed_expectations(self):
        fixture = self.evaluator.index_fixture(self.fixture_cases)
        observations = [self.observation_for(case) for case in self.fixture_cases]
        indexed = self.evaluator.index_observations(observations, set(fixture))
        baseline = self.evaluator.build_report(FIXTURE, fixture, indexed)
        baseline["results"][0]["expected"] = {
            "decision": "reject",
            "skills": [],
        }

        current = self.evaluator.build_report(FIXTURE, fixture, indexed, baseline)

        self.assertIn(
            self.fixture_cases[0]["id"], current["regression"]["not_comparable"]
        )

    def test_fixture_fingerprint_ignores_json_formatting(self):
        compact = self.evaluator.fixture_fingerprint(self.fixture_cases)
        reparsed = [
            json.loads(json.dumps(case, ensure_ascii=False, indent=2))
            for case in self.fixture_cases
        ]
        self.assertEqual(compact, self.evaluator.fixture_fingerprint(reparsed))

    def test_evaluator_cli_can_require_complete_observations(self):
        with tempfile.TemporaryDirectory() as temp:
            observations = Path(temp) / "observations.jsonl"
            observations.write_text(
                json.dumps(self.observation_for(self.fixture_cases[0])) + "\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "evaluate_routing.py"),
                    str(FIXTURE),
                    "--observations",
                    str(observations),
                    "--require-complete",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(4, result.returncode)
            self.assertIn("12 missing", result.stdout)

    def test_evaluator_cli_writes_a_complete_fresh_direct_report(self):
        with tempfile.TemporaryDirectory() as temp:
            observations = Path(temp) / "observations.jsonl"
            report_path = Path(temp) / "report.json"
            observations.write_text(
                "".join(
                    json.dumps(self.observation_for(case)) + "\n"
                    for case in self.fixture_cases
                ),
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "evaluate_routing.py"),
                    str(FIXTURE),
                    "--observations",
                    str(observations),
                    "--output",
                    str(report_path),
                    "--require-complete",
                    "--min-direct-fresh-coverage",
                    "1.0",
                    "--fail-on",
                    "incorrect",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("skill-routing-evaluation/v1", report["schema"])
            self.assertEqual(1.0, report["summary"]["direct_fresh_coverage"])


if __name__ == "__main__":
    unittest.main()
