#!/usr/bin/env python3
"""Find lexical routing collisions between a candidate and installed Codex skills."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

from validate_routing_spec import load_json, validate

FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)
FIELD_RE = re.compile(r"^(name|description):\s*(.*)$")
LATIN_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+_.-]*")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
STOPWORDS = {
    "a", "an", "and", "any", "are", "as", "at", "be", "by", "do", "does",
    "for", "from", "in", "into", "is", "it", "its", "of", "on", "or", "the",
    "this", "to", "use", "user", "users", "when", "with", "without",
}


def default_roots() -> list[Path]:
    home = Path.home()
    codex_home = Path(os.environ.get("CODEX_HOME", home / ".codex"))
    return [codex_home / "skills", codex_home / "plugins" / "cache"]


def scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_metadata(path: Path) -> dict[str, str] | None:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    match = FRONTMATTER_RE.search(text)
    if not match:
        return None
    data: dict[str, str] = {}
    current: str | None = None
    for raw_line in match.group(1).splitlines():
        field = FIELD_RE.match(raw_line)
        if field:
            current = field.group(1)
            data[current] = scalar(field.group(2))
        elif current and raw_line.startswith((" ", "\t")):
            data[current] += " " + raw_line.strip().lstrip(">|- ")
        else:
            current = None
    if data.get("name") and data.get("description"):
        data["path"] = str(path.resolve())
        return data
    return None


def discover(roots: Iterable[Path], excluded: set[Path]) -> tuple[list[dict[str, str]], list[str]]:
    records: list[dict[str, str]] = []
    warnings: list[str] = []
    seen_paths: set[Path] = set()
    for root in roots:
        root = root.expanduser()
        if not root.exists():
            warnings.append(f"root not found: {root}")
            continue
        try:
            candidates = root.rglob("SKILL.md")
            for path in candidates:
                resolved = path.resolve()
                if resolved in excluded or resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                metadata = parse_metadata(path)
                if metadata:
                    records.append(metadata)
        except OSError as exc:
            warnings.append(f"cannot scan {root}: {exc}")
    return records, warnings


def normalized_text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def features(value: str) -> set[str]:
    value = normalized_text(value)
    result = {f"w:{token}" for token in LATIN_TOKEN_RE.findall(value) if token not in STOPWORDS}
    cjk = "".join(CJK_RE.findall(value))
    result.update(f"c:{char}" for char in cjk)
    result.update(f"b:{cjk[index:index + 2]}" for index in range(max(0, len(cjk) - 1)))
    return result


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def score(candidate: dict[str, Any], existing: dict[str, str]) -> dict[str, Any]:
    candidate_text = " ".join([
        candidate["description"],
        *candidate.get("triggers", []),
        *candidate.get("exclusions", []),
    ])
    candidate_features = features(candidate_text)
    existing_features = features(existing["description"])
    description_score = jaccard(candidate_features, existing_features)
    name_score = SequenceMatcher(None, normalized_text(candidate["name"]), normalized_text(existing["name"])).ratio()
    declared_names = {
        item.get("name", "").casefold()
        for item in candidate.get("confusable_skills", [])
        if isinstance(item, dict)
    }
    declared_neighbor = existing["name"].casefold() in declared_names
    combined = min(1.0, 0.8 * description_score + 0.2 * name_score + (0.18 if declared_neighbor else 0.0))
    shared = sorted(
        (item[2:] for item in candidate_features & existing_features),
        key=lambda item: (-len(item), item),
    )[:12]
    level = "high" if combined >= 0.34 else "medium" if combined >= 0.20 else "low"
    return {
        "name": existing["name"],
        "description": existing["description"],
        "path": existing["path"],
        "score": round(combined, 4),
        "description_overlap": round(description_score, 4),
        "name_similarity": round(name_score, 4),
        "level": level,
        "declared_neighbor": declared_neighbor,
        "shared_features": shared,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path, help="routing specification JSON")
    parser.add_argument("--root", action="append", type=Path, help="repeat to override default catalog roots")
    parser.add_argument("--exclude-path", action="append", type=Path, default=[])
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--min-score", type=float, default=0.08)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--fail-on", choices=("never", "medium", "high"), default="never")
    args = parser.parse_args()

    try:
        candidate = load_json(args.candidate)
        errors, spec_warnings = validate(candidate)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 2

    roots = args.root or default_roots()
    excluded = {path.resolve() for path in args.exclude_path}
    if candidate.get("mode") == "update" and candidate.get("existing_skill_path"):
        excluded.add(Path(candidate["existing_skill_path"]).expanduser().resolve())
    records, scan_warnings = discover(roots, excluded)
    results = [score(candidate, record) for record in records]
    results = [result for result in results if result["score"] >= args.min_score]
    results.sort(key=lambda item: (-item["score"], item["name"], item["path"]))
    results = results[: max(0, args.top)]
    report = {
        "candidate": candidate["name"],
        "roots": [str(root) for root in roots],
        "skills_scanned": len(records),
        "method": "lexical candidate generation: 80% token/CJK n-gram Jaccard + 20% name similarity",
        "level_semantics": (
            "low/medium/high are backward-compatible lexical inspection bands, not "
            "conflict severity, routing probability, or production accuracy"
        ),
        "limitations": "Scores identify candidates for human/agent inspection; they do not prove semantic conflict or production router behavior.",
        "warnings": spec_warnings + scan_warnings,
        "matches": results,
    }

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Scanned {len(records)} skills for candidate '{candidate['name']}'.")
        print(report["limitations"])
        for warning in report["warnings"]:
            print(f"WARNING: {warning}")
        for item in results:
            shared = ", ".join(item["shared_features"]) or "none"
            declared = " declared-neighbor" if item["declared_neighbor"] else ""
            band = f"LEX-{item['level'].upper()}"
            print(f"{band:10} {item['score']:.4f} {item['name']}{declared}  shared={shared}")
            print(f"       {item['path']}")

    thresholds = {"medium": {"medium", "high"}, "high": {"high"}}
    if args.fail_on != "never":
        print(
            "WARNING: --fail-on gates lexical inspection bands only; it does not "
            "establish semantic conflict.",
            file=sys.stderr,
        )
    if args.fail_on != "never" and any(item["level"] in thresholds[args.fail_on] for item in results):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
