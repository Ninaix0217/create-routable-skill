# Routing Contract

## Contents

1. First principles
2. Description construction
3. Boundary design
4. Existing-skill decisions
5. Progressive disclosure

## First principles

A Codex skill has two different control surfaces:

1. `name` and `description` are visible before selection and therefore determine routing.
2. The `SKILL.md` body and bundled resources are loaded after selection and therefore determine execution.

Consequences:

- A body-only trigger rule cannot improve initial selection.
- A broad description cannot be repaired by precise body instructions.
- “When not to use” belongs in `description` when it distinguishes the skill from a plausible neighbor.
- Routing tests must include rejection; selection-only tests reward over-triggering.

## Description construction

Write one compact scalar that answers, in order:

1. What transformation or outcome does the skill provide?
2. Which concrete user intents, artifacts, or task contexts should select it?
3. Which adjacent intents should not select it, and what should handle them instead?

Prefer language resembling real requests. Include discriminative nouns and verbs, not an exhaustive keyword list.

Weak:

```yaml
description: Helps with data and reports.
```

Stronger:

```yaml
description: Clean, reshape, analyze, and verify standalone spreadsheet files such as XLSX and CSV, including formulas, pivots, and charts. Use for file-based spreadsheet work. Do not use to control an already-open Excel session or to write a prose-only business report.
```

## Boundary design

For each nearest neighbor, complete this sentence:

> Select this skill rather than `<neighbor>` when ______.

The blank must be observable from the user request, artifact, or required workflow. Internal implementation preferences are weak boundaries because the router cannot observe them.

Use these common discriminators:

- Artifact: `.docx` versus `.pptx`; standalone workbook versus live Excel session.
- Outcome: executable SQL versus database architecture advice.
- Operation: create/edit versus inspect/review.
- Environment: local file versus signed-in browser state.
- Ownership: frontend UI versus backend API.
- Scope: one specialized capability versus a bundle requiring a plugin.

If no observable discriminator exists, merge with or extend the existing skill.

## Existing-skill decisions

The catalog analyzer performs deterministic lexical candidate generation. It helps find likely collisions but cannot decide semantic equivalence. Skills explicitly listed in `confusable_skills` receive a visible ranking boost so declared boundaries are never hidden by weak lexical overlap.

For every candidate collision:

1. Read its full `SKILL.md`.
2. Compare concrete positive and negative examples.
3. Decide `create`, `extend`, `rename`, or `abandon`.
4. Record the distinction in `confusable_skills`.

For updates, read the existing file rather than inferring its name from conversational capitalization. Record its exact path and canonical frontmatter name. Exclude that one path from collision analysis, but continue reporting any same-name copies at other paths.

Do not create a new skill merely because a user supplied a new name.

## Progressive disclosure

Keep the routing metadata compact and the loaded body procedural. Move detail only when it is conditionally needed:

- Keep the main workflow and selection decisions in `SKILL.md`.
- Put schemas, long examples, and domain rules in one-level-deep `references/` files.
- Put deterministic operations in tested scripts.
- Put output material in `assets/` without loading it into context.
- Avoid duplicate guidance across files.
