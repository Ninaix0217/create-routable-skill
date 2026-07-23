# Create Routable Skill

[简体中文](README.zh-CN.md)

[![Tests](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml/badge.svg)](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Design Codex skills that agents can select reliably—not just skills that work after they are selected.

`create-routable-skill` turns skill creation into a routing-contract workflow. It defines positive triggers, explicit exclusions, neighboring-skill boundaries, and executable regression cases before a skill is shipped.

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
    D --> E["Positive / negative / confusable / composition tests"]
    E --> F["Validated Skill"]
```

## What it does

- Collects realistic requests that must select and reject the target skill.
- Distinguishes the target from its nearest neighboring skills.
- Scans installed skill metadata for likely lexical collisions.
- Generates a structured routing specification.
- Validates creation and update contracts deterministically.
- Compiles routing cases into JSONL fixtures.
- Enforces progressive disclosure between metadata, `SKILL.md`, references, scripts, and assets.
- Keeps routing quality separate from task-execution quality.

## What it does not do

- It does not replace the system `skill-creator` for ordinary skill scaffolding.
- It does not install or execute existing skills.
- It does not create plugins.
- It does not provide a production embedding index, Top-K retriever, or learned runtime router.
- Its catalog analyzer generates inspection candidates; lexical scores are not proof of semantic conflict.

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
│   ├── routing-contract.md
│   └── spec-template.json
└── scripts/
    ├── analyze_skill_catalog.py
    ├── generate_routing_tests.py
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

### Generate the routing fixture

```bash
python skill/create-routable-skill/scripts/generate_routing_tests.py \
  examples/terraform-review.spec.json \
  --output examples/terraform-review.routing-tests.jsonl
```

## Evaluation model

| Category | Question |
| --- | --- |
| Positive | Does the target skill get selected when it should? |
| Negative | Does it reject topically related but out-of-scope requests? |
| Confusable | Can it separate both sides of each neighboring-skill boundary? |
| Composition | Can it identify the primary skill and supporting skills? |

Task completion and routing correctness are scored separately. Completing a task without selecting the intended skill is still a routing failure.

## Development

```bash
python -m unittest discover -s tests -v
```

The CI workflow runs the same tests on supported Python versions and verifies that the checked-in example fixture is reproducible.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution requirements and [SECURITY.md](SECURITY.md) for security reporting.

## License

MIT © 2026 Ninaix0217
