# Contributing

Contributions are welcome when they improve routing reliability without making metadata broader or noisier.

## Before opening a pull request

1. Describe the routing failure as a concrete false positive, false negative, neighboring-skill confusion, or composition failure.
2. Add or update a natural-language regression case.
3. When claiming a routing result, label its evidence as direct, inferred, or unobservable; do not invent runtime telemetry.
4. Keep pre-trigger signals in `name` and `description`; do not rely on body-only routing rules.
5. Preserve progressive disclosure and avoid duplicating instructions across files.
6. Run the deterministic review and inspect every finding:

   ```bash
   python skill/create-routable-skill/scripts/review_routing_spec.py \
     examples/terraform-review.spec.json --format text
   ```

7. Run:

   ```bash
   python -m unittest discover -s tests -v
   ```

8. If semantic fixtures or output rules change, run the reference benchmark:

   ```bash
   python skill/create-routable-skill/scripts/benchmark_semantic_review.py \
     skill/create-routable-skill/references/semantic-review-fixtures.json \
     --outputs skill/create-routable-skill/references/semantic-review-reference-output.jsonl \
     --fail-on benchmark
   ```

9. If the example specification changes, regenerate its fixture:

   ```bash
   python skill/create-routable-skill/scripts/generate_routing_tests.py \
     examples/terraform-review.spec.json \
     --output examples/terraform-review.routing-tests.jsonl
   ```

## Pull request expectations

Explain:

- the observed routing problem;
- the smallest general boundary that fixes it;
- the new or changed tests;
- whether the change affects existing skill selection.

Do not add keywords solely to pass one example. Prefer observable user intent, artifact, operation, environment, and output boundaries.
