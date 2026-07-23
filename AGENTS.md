# Project Instructions

## Purpose

This repository publishes `create-routable-skill`, a Codex Skill for designing,
auditing, and regression-testing Skill routing contracts.

## Source of truth

- Edit the publishable Skill only under `skill/create-routable-skill/`.
- Treat any copy installed under a user's Codex home as a deployment mirror,
  not as the repository source.
- Keep routing signals needed before selection in the frontmatter `name` and
  `description`; body-only guidance cannot repair discovery.

## Validation

Run these commands from the repository root:

```powershell
python -m unittest discover -s tests -v
python skill/create-routable-skill/scripts/validate_routing_spec.py examples/terraform-review.spec.json
python skill/create-routable-skill/scripts/generate_routing_tests.py examples/terraform-review.spec.json
```

When the system `skill-creator` is available, also run its `quick_validate.py`
against `skill/create-routable-skill`.

## Change rules

- Preserve Python 3.10+ compatibility and the standard-library-only runtime.
- Do not describe the lexical catalog analyzer as an embedding retriever,
  semantic reranker, or production router.
- Keep ordinary Skill scaffolding assigned to the system `skill-creator`;
  this Skill owns explicit routing reliability and evaluation work.
- When the example specification changes, regenerate the checked-in JSONL
  fixture and run the full test suite.
- Keep reusable detail in `references/`, deterministic operations in
  `scripts/`, and the execution path concise in `SKILL.md`.

## Workspace hygiene

- Put disposable local artifacts under ignored `tmp/`.
- Never commit credentials, authentication output, local catalog dumps, or
  absolute user paths.
- Treat deletion as a reviewed cleanup step; list candidates before removing
  them.

## Current state

Version 1.0.0 is the latest documented release. CI is defined in
`.github/workflows/test.yml`; release and deployment state must be verified
from GitHub before making current-status claims.
