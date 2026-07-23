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
        cls.example = json.loads(EXAMPLE.read_text(encoding="utf-8"))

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


if __name__ == "__main__":
    unittest.main()
