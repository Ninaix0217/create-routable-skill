# Create Routable Skill

[简体中文](README.zh-CN.md)

[![Tests](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml/badge.svg)](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Design Codex skills that agents can select reliably—not just skills that work after they are selected.

`create-routable-skill` turns skill creation into a routing-contract workflow. It defines positive triggers, explicit exclusions, neighboring-skill boundaries, and machine-readable regression cases before a skill is shipped.

## Why this exists

A skill can be perfectly implemented and still fail in production:

- the agent never selects it;
- a similarly named skill steals the request;
- one broad keyword causes false triggers;
- adding a new skill silently changes old routing behavior.

The root problem is that routing happens before the body of `SKILL.md` is loaded. At selection time, the agent mainly sees the skill's `name` and `description`. Routing signals therefore need to be designed and tested as a first-class contract.

```mermaid
flowchart LR
    A["Real user requests"] --> B["Positive and negative boundaries"]
    B --> C["Catalog collision scan"]
    C --> D["Routable name + description"]
    D --> E["Deterministic + optional semantic review"]
    E --> F["Positive / negative / confusable / composition tests"]
    F --> G["Observed-route evaluation"]
```

## What it does

- Collects realistic requests that must select and reject the target skill.
- Distinguishes the target from its nearest neighboring skills.
- Scans installed skill metadata for likely lexical collisions.
- Generates a structured routing specification.
- Validates creation and update contracts deterministically.
- Reports two-sided coverage for every declared confusable-skill boundary using a stable finding schema.
- Defines an optional semantic-review contract without requiring an LLM or treating review as runtime evidence.
- Benchmarks any contract-compatible human or LLM semantic reviewer against curated required, allowed, forbidden, clean, and abstention fixtures.
- Prepares expectation-isolated reviewer payloads, captures external JSONL, verifies suite/run identity, and delegates blind-run scoring without invoking a model.
- Compiles routing cases into JSONL fixtures.
- Scores externally captured fresh-context observations while separating direct, inferred, and unobservable evidence.
- Produces category metrics and case-level regression reports without claiming hidden router telemetry.
- Enforces progressive disclosure between metadata, `SKILL.md`, references, scripts, and assets.
- Keeps routing quality separate from task-execution quality.

## What it does not do

- It does not replace the system `skill-creator` for ordinary skill scaffolding.
- It does not install or execute existing skills.
- It does not create plugins.
- It does not provide a production embedding index, Top-K retriever, or learned runtime router.
- It does not invoke a private Codex Router API, launch generic prompt evaluations, or observe hidden candidate scores.
- Its catalog analyzer generates inspection candidates; lexical scores are not proof of semantic conflict.
- Specification review does not replace observed-route evaluation, and observed success does not prove a maintainable specification.
- Its semantic benchmark tests reviewer behavior on curated fixtures; it does not judge a runtime Router or require a model SDK.
- Its blind protocol prevents accidental expectation export and cross-suite mixing; it cannot prove that an external reviewer had no other access to the answers.

## Install

Ask Codex:

```text
Use $skill-installer to install the skill from:
https://github.com/Ninaix0217/create-routable-skill/tree/main/skill/create-routable-skill
```

Or run the bundled installer directly:

### macOS / Linux

```bash
python ~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py \
  --repo Ninaix0217/create-routable-skill \
  --path skill/create-routable-skill
```

### Windows PowerShell

```powershell
python "$env:USERPROFILE\.codex\skills\.system\skill-installer\scripts\install-skill-from-github.py" `
  --repo Ninaix0217/create-routable-skill `
  --path skill/create-routable-skill
```

The skill becomes discoverable on the next turn.

## Use

Explicit invocation:

```text
Use $create-routable-skill to design a Terraform module-review Skill.
It must not trigger for Terraform execution, general infrastructure coding,
or cloud architecture advice.
```

Routing repair:

```text
My spreadsheets Skill triggers whenever it sees the word "report",
including prose-only weekly reports. Diagnose the boundary and add regression tests.
```

Catalog governance:

```text
Audit this new Skill against my installed catalog before I publish it.
Identify likely collisions and produce positive, negative, confusable,
and multi-skill composition cases.
```

## Output contract

A routing specification records:

- `mode`: `create` or `update`;
- canonical skill name and existing path for updates;
- purpose and pre-trigger description;
- at least three positive triggers and three exclusions;
- explicit distinctions from confusable skills;
- inputs, outputs, and progressive-disclosure resources;
- positive, negative, confusable, and composition tests.

See [the Terraform review example](examples/terraform-review.spec.json) and its generated [JSONL fixture](examples/terraform-review.routing-tests.jsonl).

## Included tools

```text
skill/create-routable-skill/
├── SKILL.md
├── agents/openai.yaml
├── references/
│   ├── evaluation.md
│   ├── review.md
│   ├── semantic-benchmark.md
│   ├── semantic-review-fixtures.json
│   ├── semantic-review-reference-output.jsonl
│   ├── routing-contract.md
│   └── spec-template.json
└── scripts/
    ├── analyze_skill_catalog.py
    ├── benchmark_semantic_review.py
    ├── evaluate_routing.py
    ├── generate_routing_tests.py
    ├── run_blind_semantic_benchmark.py
    ├── review_routing_spec.py
    └── validate_routing_spec.py
```

The Python utilities use only the standard library.

### Validate a specification

```bash
python skill/create-routable-skill/scripts/validate_routing_spec.py \
  examples/terraform-review.spec.json
```

### Find likely catalog collisions

```bash
python skill/create-routable-skill/scripts/analyze_skill_catalog.py \
  --candidate examples/terraform-review.spec.json \
  --format text
```

Use one or more `--root` arguments to scan custom skill directories.
The JSON `level` field remains for backward compatibility and means only a lexical inspection band; text output labels it `LEX-*`, not conflict severity.

### Review specification boundaries

```bash
python skill/create-routable-skill/scripts/review_routing_spec.py \
  examples/terraform-review.spec.json \
  --format json \
  --fail-on error
```

The report contains structural findings and declared-neighbor coverage. Optional `--catalog-root` arguments add factual presence checks limited to those roots. See [`references/review.md`](skill/create-routable-skill/references/review.md) for the unified finding and optional semantic-review contracts.

### Benchmark a semantic reviewer

```bash
python skill/create-routable-skill/scripts/benchmark_semantic_review.py \
  skill/create-routable-skill/references/semantic-review-fixtures.json \
  --outputs skill/create-routable-skill/references/semantic-review-reference-output.jsonl \
  --format text \
  --fail-on benchmark
```

The reference output is one valid contract example, not an exact-match semantic answer key. The scorer measures fixture-defined reviewer behavior, evidence compliance, abstention, clean-control precision, and overclaims. It never executes or scores a runtime Router. See [`semantic-benchmark.md`](skill/create-routable-skill/references/semantic-benchmark.md).

### Run an expectation-isolated semantic-review pilot

```bash
python skill/create-routable-skill/scripts/run_blind_semantic_benchmark.py prepare \
  skill/create-routable-skill/references/semantic-review-fixtures.json \
  --payload run/reviewer-payload.json \
  --manifest run/manifest.json
```

Give only the generated payload and public reviewer-output contract to each external reviewer. Use the runner's `capture`, `verify`, and `score` subcommands after receiving JSONL. The protocol binds artifacts and delegates to the existing scorer; it does not call a model or guarantee that a reviewer lacked other context. See [`semantic-benchmark.md`](skill/create-routable-skill/references/semantic-benchmark.md#blind-benchmark-protocol).

### Generate the routing fixture

```bash
python skill/create-routable-skill/scripts/generate_routing_tests.py \
  examples/terraform-review.spec.json \
  --output examples/terraform-review.routing-tests.jsonl
```

### Evaluate observed routes

Capture fresh-context outcomes using the observation contract in
[`references/evaluation.md`](skill/create-routable-skill/references/evaluation.md),
then score them deterministically:

```bash
python skill/create-routable-skill/scripts/evaluate_routing.py \
  examples/terraform-review.routing-tests.jsonl \
  --observations path/to/observations.jsonl \
  --output path/to/routing-report.json
```

The evaluator does not submit prompts or inspect an internal router. An external runtime adapter owns prompt execution and must label evidence as direct, inferred, or unobservable.

## Evaluation model

| Category | Question |
| --- | --- |
| Positive | Does the target skill get selected when it should? |
| Negative | Does it reject topically related but out-of-scope requests? |
| Confusable | Can it separate both sides of each neighboring-skill boundary? |
| Composition | Can it identify the primary skill and supporting skills? |

Task completion and routing correctness are scored separately. Completing a task without selecting the intended skill is still a routing failure.

The strongest report is not the one with the highest unsupported number; it is the one that states direct-evidence coverage, preserves unobservable cases, and identifies case-level regressions.

## Development

```bash
python -m unittest discover -s tests -v
```

The CI workflow runs the same tests on supported Python versions and verifies that the checked-in example fixture is reproducible.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution requirements and [SECURITY.md](SECURITY.md) for security reporting.

## License

MIT © 2026 Ninaix0217
