# Semantic Routability Review

## Contents

1. Review boundary
2. Finding taxonomy
3. Unified finding contract
4. Boundary coverage model
5. Optional semantic review contract
6. Pipeline separation

## Review boundary

Review asks whether a routing specification expresses a coherent, observable decision boundary. It does not execute prompts or measure runtime selection. Classify a suspected defect before implementing a rule:

- `deterministic`: explicit structure or exact declarations prove the finding.
- `heuristic`: a repeatable signal justifies inspection but not a semantic conclusion.
- `semantic`: language understanding is required to decide whether the defect is real.
- `out_of_scope`: belongs to a runtime router, registry, agent framework, or production telemetry system.

## Finding taxonomy

| Candidate defect | Classification | Reason |
| --- | --- | --- |
| Description is syntactically valid but too broad | `semantic` | Breadth depends on intent and neighboring capability meaning. Length and generic-word counts are weak proxies. |
| Trigger and exclusion contain the same normalized request | `deterministic` | The explicit declarations contradict each other. |
| Trigger and exclusion conflict through paraphrase | `semantic` | Reliable equivalence requires language understanding. |
| A boundary exists only in the `SKILL.md` body | `semantic` | Detecting which body statement is routing-critical and absent from metadata requires meaning comparison. |
| A declared confusable neighbor has only a target-side or neighbor-side case | `deterministic` | The specification labels neighbor and expected decision explicitly. |
| Many cases do not cover declared neighbors | `deterministic` for declared coverage; `semantic` for real-world sufficiency | Pairwise labels prove structural coverage, not whether the prompts are discriminative. |
| Cases are exact normalized duplicates | `deterministic` | Case/whitespace/Unicode representation changes add no new input. |
| Cases are paraphrases with little additional coverage | `semantic` | Similar vocabulary does not reliably imply equivalent intent. |
| Target and neighbor have no user-observable boundary | `semantic` | Observability depends on the meaning of requests, artifacts, outcomes, and workflows. |
| A new Skill should extend or merge with an existing Skill | `semantic` | This requires judging coherent intent, workflow ownership, and maintenance cost. |
| Metadata uses keyword stuffing | `semantic` | Token counts can signal risk but cannot distinguish necessary domain vocabulary from stuffing. |
| Positive or negative cases are too easy | `semantic` | Discrimination value depends on the actual neighboring decision surface. |
| A lexical catalog candidate is not declared | `heuristic` | Retrieval relevance justifies inspection but does not prove a boundary or conflict. |
| A declared neighbor is absent from explicitly supplied catalog roots | `deterministic` fact | Absence is factual only for those roots; it does not prove global absence or semantic isolation. |
| Production routing probability, Top-K rank, embedding score, or accuracy | `out_of_scope` | Only a runtime-owned observation or telemetry surface can provide these values. |

Do not convert semantic rows into keyword-based deterministic errors merely to increase rule count.

## Unified finding contract

Every review layer emits the same finding shape:

```json
{
  "code": "BOUNDARY_ONE_SIDED",
  "category": "boundary_coverage",
  "severity": "warning",
  "message": "Boundary with 'documents' covers only one side.",
  "evidence": [
    {
      "location": "routing_tests.confusable",
      "value": {
        "target_side_cases": ["routing_tests.confusable[0]"],
        "neighbor_side_cases": []
      }
    }
  ],
  "location": "routing_tests.confusable",
  "related_skill": "documents",
  "source": "deterministic",
  "remediation": "Add a case that rejects the target in favor of documents."
}
```

Required fields are `code`, `category`, `severity`, `message`, non-empty `evidence`, `location`, nullable `related_skill`, `source`, and `remediation`.

- `severity` is review priority (`error`, `warning`, or `info`), never routing probability or production impact.
- `source` is `deterministic`, `heuristic`, or `semantic`.
- Deterministic findings must omit `confidence`.
- Heuristic and semantic findings require `confidence.level` (`low`, `medium`, or `high`) plus `confidence.boundary`, which states what remains uncertain. Confidence is qualitative, not an accuracy percentage.
- Semantic findings also require a concise `reasoning_summary` and evidence tied to spec fields, metadata, Skill text, or catalog candidates.

Implemented deterministic codes:

| Code | Meaning |
| --- | --- |
| `SPEC_MALFORMED` | Input is not a readable routing-spec JSON object. |
| `SPEC_INVALID` | Existing structural validation failed. |
| `TRIGGER_EXCLUSION_EXACT_CONTRADICTION` | One normalized request appears in both explicit lists. |
| `CASE_EXPECTATION_CONTRADICTION` | One normalized prompt has multiple expected decisions. |
| `CASE_DUPLICATE_EXACT` | One normalized prompt is repeated with the same decision. |
| `BOUNDARY_DECLARATION_DUPLICATE` | One neighbor is declared more than once. |
| `BOUNDARY_CASE_UNDECLARED_NEIGHBOR` | A pairwise case names a neighbor absent from `confusable_skills`. |
| `BOUNDARY_UNCOVERED` | A declared neighbor has neither side covered. |
| `BOUNDARY_ONE_SIDED` | A declared neighbor has exactly one side covered. |
| `CATALOG_DECLARED_NEIGHBOR_NOT_FOUND` | A declared name is absent from explicitly supplied roots. |

## Boundary coverage model

For every unique `confusable_skills[].name`, inspect only explicitly labeled `routing_tests.confusable` cases:

- target side: at least one case has the same neighbor and `expected: select`;
- neighbor side: at least one case has the same neighbor and `expected: reject`.

Classify each declared boundary as:

- `covered`: both sides exist;
- `partial`: exactly one side exists;
- `uncovered`: neither side exists.

The report counts declared, covered, partially covered, and uncovered boundaries. Positive and negative case quotas remain backward-compatible structural checks, but they do not replace pairwise boundary coverage. Composition cases test orchestration and ownership across multiple Skills; they do not satisfy either side of a pairwise boundary.

## Optional semantic review contract

Semantic review is an optional consumer of deterministic output, not a model call built into this toolkit.

Input:

```json
{
  "schema": "skill-routing-semantic-review-input/v1",
  "routing_spec": {},
  "deterministic_report": {},
  "target_metadata": {"name": "...", "description": "..."},
  "target_body": "optional SKILL.md body",
  "catalog_candidates": [],
  "candidate_metadata": []
}
```

Output:

```json
{
  "schema": "skill-routing-semantic-review/v1",
  "findings": [
    {
      "code": "CAPABILITY_TOO_BROAD",
      "category": "capability_scope",
      "severity": "warning",
      "message": "The capability spans unrelated user outcomes.",
      "evidence": [{"location": "description", "value": "..."}],
      "location": "description",
      "related_skill": null,
      "source": "semantic",
      "remediation": "Narrow the capability to one observable intent.",
      "reasoning_summary": "The stated outcomes do not share one routing decision.",
      "confidence": {
        "level": "medium",
        "boundary": "A maintainer must confirm whether the combined ownership is intentional."
      }
    }
  ]
}
```

The semantic reviewer may assess capability breadth, observable boundaries, keyword stuffing, discrimination value, merge/extend suitability, and neighbor distinctions. It must not claim production routing passed, guaranteed selection, routing probability, or accuracy.

Read [semantic-benchmark.md](semantic-benchmark.md) when producing or scoring reviewer output. The benchmark adds curated required/allowed/forbidden expectations, clean controls, abstention controls, evidence validation, and deterministic metrics without selecting a model implementation.

## Pipeline separation

```text
Routing specification
  -> deterministic review report
  -> optional semantic findings
  -> routing fixture
  -> externally captured observations
  -> evaluation report
```

Review findings describe specification quality. Observation records describe surfaced runtime behavior. Evaluation compares those observations with the specification. A good specification does not prove runtime success, and observed success does not prove that the specification has maintainable boundaries.
