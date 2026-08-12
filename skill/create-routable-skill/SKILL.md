---
name: create-routable-skill
description: Design, audit, or repair routing contracts for Codex skills using concrete trigger scenarios, explicit exclusions, distinctions from similar skills, progressive-disclosure resources, and routing evaluation cases. Use when a user explicitly wants reliable Skill selection, reports missed or false triggers, needs catalog conflict analysis, or asks for routing regression tests. Do not use for ordinary Skill creation without routing requirements, executing or installing an existing Skill, creating a plugin, or implementing a runtime embedding-based router.
---

# Create Routable Skill

Create the smallest skill that reliably separates its intended requests from neighboring capabilities. Treat routing as a classification contract: metadata selects the skill; the body controls behavior only after selection. Use the system `skill-creator` for general construction mechanics and this skill for explicit routing design and evaluation.

## Workflow

1. Establish concrete usage before creating files.
   - Collect or propose at least three requests that must select the skill.
   - Collect or propose at least three related requests that must reject it.
   - Identify the closest existing skills and state the decisive distinction for each.
   - Ask only for information that materially changes the design. Mark generated examples as assumptions.
2. Read [references/routing-contract.md](references/routing-contract.md) and draft a routing specification using [references/spec-template.json](references/spec-template.json).
   - Set `mode` to `create` or `update`.
   - For updates, read the existing frontmatter, record `existing_skill_path`, and preserve its canonical `name` unless the user explicitly authorizes a rename.
3. Validate the specification:

   ```powershell
   python scripts/validate_routing_spec.py path/to/spec.json
   ```

4. Read [references/review.md](references/review.md) and review structural consistency plus declared boundary coverage:

   ```powershell
   python scripts/review_routing_spec.py path/to/spec.json --format text
   ```

   Treat deterministic findings as specification facts, heuristic findings as inspection signals, and semantic findings as optional review judgments. Do not treat any review finding as runtime routing evidence.
5. Analyze installed skills before deciding to add a new one:

   ```powershell
   python scripts/analyze_skill_catalog.py --candidate path/to/spec.json --format text
   ```

   Treat lexical scores as candidate-generation evidence, not semantic proof. Inspect every high-scoring skill. In update mode the analyzer excludes only `existing_skill_path`; same-name skills elsewhere remain visible as collisions. Prefer updating an existing skill when the proposed capability has no independent workflow, resources, or routing boundary.
   - When testing a human or LLM semantic reviewer, read [references/semantic-benchmark.md](references/semantic-benchmark.md). Require `skill-routing-semantic-review/v1` JSONL and score it with `scripts/benchmark_semantic_review.py`; do not compare prose by exact match.
   - Use [references/semantic-review-fixtures.json](references/semantic-review-fixtures.json) as the curated suite. Treat [references/semantic-review-reference-output.jsonl](references/semantic-review-reference-output.jsonl) as one valid scorer fixture, not a uniquely correct semantic answer.
   - For an independent semantic-review pilot, use `scripts/run_blind_semantic_benchmark.py` to prepare a reviewer-visible payload, capture external JSONL, verify artifact identity, and delegate scoring. Give the reviewer only the prepared payload and public output contract. Call this protocol-level expectation isolation, not guaranteed blindness.
6. Plan only reusable resources:
   - Put deterministic or repeatedly rewritten operations in `scripts/`.
   - Put detailed, conditionally needed knowledge in `references/`.
   - Put output templates or reusable binary material in `assets/`.
   - Keep essential execution instructions in `SKILL.md`; do not create auxiliary documentation.
7. Initialize a new skill with the official `skill-creator/scripts/init_skill.py`. Use the user-selected location; otherwise use `$CODEX_HOME/skills`, falling back to `~/.codex/skills`. Skip initialization only when updating an existing skill.
8. Write the skill.
   - Use lowercase hyphen-case for the folder and `name`.
   - Put every pre-trigger signal in the frontmatter `description`: capability, concrete triggers, and decisive exclusions.
   - Do not rely on a body section named “When to use”; the body is unavailable before routing.
   - Keep the body procedural, concise, imperative, and below 500 lines.
   - Link every optional reference directly from `SKILL.md` and say when to read it.
9. Generate the machine-readable routing fixture:

   ```powershell
   python scripts/generate_routing_tests.py path/to/spec.json --output path/to/routing-tests.jsonl
   ```

10. Read [references/evaluation.md](references/evaluation.md), then forward-test realistic prompts in fresh contexts without revealing expected routes. Record each outcome as `direct`, `inferred`, or `unobservable`; never promote behavioral inference to router telemetry.
11. Evaluate captured observations:

    ```powershell
    python scripts/evaluate_routing.py path/to/routing-tests.jsonl --observations path/to/observations.jsonl --output path/to/report.json
    ```

    Use `--require-complete`, `--min-direct-coverage`, or `--fail-on regression` only when the evidence source can satisfy those gates. The evaluator scores evidence supplied by the runtime or an external adapter; it does not invoke Codex routing itself.
12. Run the official `quick_validate.py` on the created skill and run every bundled script on representative inputs.
13. Iterate on the smallest boundary that explains observed failures. Do not inflate the description with unrelated synonyms to chase individual tests.

## Decision Rules

- Create a distinct skill only when it has a coherent user intent, a repeatable workflow, and a defensible boundary.
- Extend an existing skill when the new behavior shares the same intent and differs only by a minor option or example.
- Defer ordinary Skill creation to `skill-creator`; own the request when routing reliability, trigger repair, catalog collisions, or routing evaluation is an explicit requirement.
- In update mode, preserve the exact existing lowercase canonical name and folder unless an authorized rename is part of the task.
- Create a plugin instead when the request is primarily packaging multiple skills, MCP servers, apps, or marketplace metadata.
- Treat multi-skill requests as composition: identify the primary skill, supporting skills, and handoff order.
- Separate routing quality from task quality. A successful final artifact does not prove that the correct skill was selected.
- Keep catalog analysis multi-stage: lexical retrieval produces candidates; semantic boundary inspection is an explicit agent/human review step. Optional LLM review may explain boundaries but cannot manufacture routing telemetry.
- Keep review and evaluation separate: review assesses specification design; evaluation scores externally observed routes against that specification.
- Keep semantic benchmark and Router evaluation separate: the former tests reviewer contract behavior on curated fixtures; the latter tests surfaced runtime routes.
- Keep reviewer execution outside the toolkit. The blind runner binds artifacts and delegates scoring; it does not authenticate reviewer identity or prove what external context a reviewer saw.
- Never claim embedding recall, Top-K ranking, or production router accuracy from the lexical analyzer or observation evaluator.

## Evaluation

Read [references/evaluation.md](references/evaluation.md) when designing, capturing, or interpreting routing tests. Require positive, negative, confusable, and composition coverage. Keep directly observed routes separate from behavioral inference and unobservable cases. Record candidate ranks only when the runtime actually exposes a candidate list.

## Completion Gate

Deliver a skill only when all of these are true:

- The routing specification validates without errors.
- Every declared confusable boundary has target-side and neighbor-side coverage, or an explicit accepted gap.
- Existing-skill conflicts were inspected and resolved or explicitly accepted.
- `name` and `description` alone express the routing contract.
- The official skill validator passes.
- Bundled scripts run successfully on representative inputs.
- Routing fixtures exist and fresh-context tests cover both selection and rejection.
- An evaluation report records evidence coverage, incorrect routes, and known unobservable cases without overstating runtime visibility.
- Any semantic-review output used as evidence passes the output contract and benchmark without production-routing claims.
- Any claimed blind semantic-review run has matching suite, payload, manifest, and capture fingerprints with complete, unique fixture outputs.
- UI metadata still matches the final skill.
