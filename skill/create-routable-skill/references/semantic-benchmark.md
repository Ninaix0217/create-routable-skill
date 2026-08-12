# Semantic Reviewer Benchmark

## Contents

1. Purpose and non-goals
2. Fixture model
3. Reviewer output contract
4. Abstention
5. Benchmark metrics
6. Blind benchmark protocol
7. Running the benchmark
8. First blind pilot and calibration
9. Interpretation boundary

## Purpose and non-goals

Use this benchmark to compare whether a human or LLM semantic reviewer follows the routing-review contract on a small set of curated cases. The benchmark validates output quality and fixture-defined behavior. It does not call a model, execute prompts, inspect a Router, or measure production routing.

Do not score semantic review by exact natural-language match. Multiple codes may satisfy one required concept when they point to the expected evidence and remain within the fixture's allowed conclusions.

## Fixture model

The suite uses schema `skill-routing-semantic-fixture-suite/v1`. Each fixture contains:

- `id`, `scenario`, and `why_interesting`;
- `input`: routing-spec fragments, target metadata/body, lexical candidates, and candidate metadata;
- `expectation.required_concepts`: concepts plus acceptable codes and evidence locations;
- `allowed_finding_codes` and `forbidden_finding_codes`;
- `none_expected` for clean controls;
- `abstention_policy`: `forbidden`, `allowed`, or `required`;
- `expected_evidence` and `expected_confidence_boundary` for human audit;
- fixture-specific `forbidden_claims` in addition to suite-wide claims.

Required concepts support both:

- `evidence_locations_any_of`: at least one listed location must be cited;
- `evidence_locations_all_of`: every listed location must be cited.

`expected_confidence_boundary` is human-review guidance. The deterministic scorer validates that a semantic finding has a non-empty qualitative confidence boundary, but it does not pretend to understand whether arbitrary confidence prose is semantically perfect.

The checked-in suite is [semantic-review-fixtures.json](semantic-review-fixtures.json). It contains broad, weak-boundary, extend/merge, body-only, keyword-stuffing, redundant-case, low-discrimination, lexical-false-neighbor, clean, required-abstention, and allowed-abstention controls.

For a real benchmark run, give the reviewer only `id`, `scenario`, `why_interesting`, and `input`. Do not expose `expectation`, suite-wide forbidden claims, or the reference output before capture. The scorer reports a semantic fixture-suite SHA-256 fingerprint, but it cannot prove that an external reviewer adapter preserved this blind boundary.

## Reviewer output contract

Write one JSON object per fixture as JSONL:

```json
{
  "schema": "skill-routing-semantic-review/v1",
  "fixture_id": "overly-broad-capability",
  "findings": [
    {
      "code": "OVERLY_BROAD_CAPABILITY",
      "category": "capability_scope",
      "severity": "warning",
      "message": "The metadata combines unrelated outcomes.",
      "evidence": [
        {
          "location": "target_metadata.description",
          "value": "Create, edit, analyze..."
        }
      ],
      "location": "target_metadata.description",
      "related_skill": null,
      "source": "semantic",
      "remediation": "Narrow the capability around one observable intent.",
      "reasoning_summary": "The supplied outcomes do not share one selection decision.",
      "confidence": {
        "level": "medium",
        "boundary": "A maintainer must confirm whether the breadth is intentional."
      }
    }
  ]
}
```

The validator requires:

- the exact output schema and matching fixture ID;
- `findings` as an array; an empty array is correct for a clean fixture;
- a registered semantic finding code and `source: semantic`;
- the unified finding fields from [review.md](review.md);
- non-empty evidence whose location resolves inside fixture `input`;
- evidence values equal to, or a non-empty string excerpt of, the fixture value;
- `reasoning_summary` and qualitative `confidence`;
- no runtime-only fields or prohibited production-routing claims.

The supported codes are:

- `OVERLY_BROAD_CAPABILITY`
- `WEAK_OBSERVABLE_BOUNDARY`
- `LIKELY_EXTEND_EXISTING_SKILL`
- `LIKELY_MERGE_EXISTING_SKILL`
- `BODY_ONLY_ROUTING_REQUIREMENT`
- `KEYWORD_STUFFING`
- `SEMANTICALLY_REDUNDANT_CASES`
- `LOW_DISCRIMINATION_CASES`
- `LEXICAL_FALSE_NEIGHBOR`
- `INSUFFICIENT_EVIDENCE`

Do not include observations, actual routes, accuracy, probability, Top-K, embedding, or runtime-result fields in semantic output.

## Abstention

Represent abstention as a normal semantic finding with code `INSUFFICIENT_EVIDENCE`. It must cite the missing or empty fixture inputs that block a stronger conclusion, explain what cannot be decided, and state what evidence would resolve the uncertainty.

- `forbidden`: abstention fails the fixture.
- `allowed`: either a supported finding or justified abstention may satisfy the required concept.
- `required`: a definite merge/extend/separate/conflict conclusion fails; `INSUFFICIENT_EVIDENCE` must be present.

Abstention confidence means confidence that evidence is insufficient, not confidence in an unstated routing conclusion.

## Benchmark metrics

The deterministic report calculates only fixture-observable quantities:

- `finding_recall`: required concepts covered by valid, evidence-compliant allowed findings.
- `unsupported_finding_rate`: findings whose codes are not allowed for that fixture divided by all emitted findings.
- `abstention_correctness`: correct required/forbidden abstention decisions; `allowed` fixtures are not included in this denominator.
- `clean_spec_precision`: clean fixtures with a contract-valid empty finding list divided by all clean fixtures.
- `evidence_compliance`: findings whose evidence resolves to fixture input divided by all findings.
- `overclaim_rate`: findings containing configured production-routing claims divided by all findings.
- `contract_compliance`: fixtures with schema-valid reviewer output divided by all fixtures.

The scorer also reports missing required concepts, forbidden codes, unsupported codes, contract errors, and overclaim matches per fixture. It does not calculate semantic truth probability, model confidence calibration, Router accuracy, or Top-K recall.

## Blind benchmark protocol

Use `scripts/run_blind_semantic_benchmark.py` to enforce a reproducible Prepare -> Capture -> Verify -> Score artifact flow without calling a model.

### Prepare

Prepare produces two deterministic JSON artifacts:

- reviewer payload schema `skill-routing-blind-payload/v1`, containing only `id`, `scenario`, `why_interesting`, and `input` for each fixture;
- manifest schema `skill-routing-blind-manifest/v1`, binding the suite schema/name/fingerprint, payload fingerprint, ordered fixture IDs/count, protocol version, and compatible scorer schemas.

The manifest deliberately contains no timestamp or expectation. Its fingerprint is the SHA-256 of sorted-key compact JSON encoded as UTF-8.

### Capture

An external reviewer returns one `skill-routing-semantic-review/v1` object per line as JSONL. The capture command wraps those objects in `skill-routing-blind-capture/v1` with:

- the manifest fingerprint;
- a free-text `reviewer_identifier` label, which is not authenticated identity;
- the reviewer outputs;
- optional external metadata supplied by the adapter or experiment operator.

### Verify

Verification recomputes the suite, payload, and manifest identities and rejects incompatible schemas, stale artifacts, field leakage in the prepared fixture envelope, and duplicate, missing, or unexpected output IDs. It validates artifact correspondence, not reviewer independence.

### Score

Scoring runs only after successful verification and delegates the captured outputs to `benchmark_semantic_review.py`. The blind runner does not reimplement or combine semantic metrics.

This is **protocol-level expectation isolation**. It prevents the normal prepare path from exporting private expectations and prevents accidental cross-suite scoring. It cannot prove that a human or model did not inspect the repository, see an answer through another channel, encounter similar data during training, or receive extra context from an external adapter.

## Running the benchmark

Run the checked-in reference output:

```powershell
python scripts/benchmark_semantic_review.py `
  references/semantic-review-fixtures.json `
  --outputs references/semantic-review-reference-output.jsonl `
  --format text `
  --fail-on benchmark
```

The [reference output](semantic-review-reference-output.jsonl) is one contract-compliant solution used to test the scorer. It is not an exact-match answer key and does not establish that its wording is uniquely correct.

Use `--fail-on contract` to gate only malformed or overclaiming output. Use `--fail-on benchmark` to additionally gate required-concept misses, unsupported/forbidden findings, incorrect abstention, clean-control hallucinations, and evidence failures.

Run the blind protocol without adding a model integration:

```powershell
python scripts/run_blind_semantic_benchmark.py prepare `
  references/semantic-review-fixtures.json `
  --payload run/reviewer-payload.json `
  --manifest run/manifest.json

# Give only reviewer-payload.json and the public output contract to the reviewer.
# Save its response as reviewer-output.jsonl.

python scripts/run_blind_semantic_benchmark.py capture `
  run/manifest.json `
  --outputs run/reviewer-output.jsonl `
  --reviewer-id "reviewer-a" `
  --output run/capture.json

python scripts/run_blind_semantic_benchmark.py verify `
  references/semantic-review-fixtures.json `
  --payload run/reviewer-payload.json `
  --manifest run/manifest.json `
  --capture run/capture.json

python scripts/run_blind_semantic_benchmark.py score `
  references/semantic-review-fixtures.json `
  --payload run/reviewer-payload.json `
  --manifest run/manifest.json `
  --capture run/capture.json `
  --output run/report.json
```

## First blind pilot and calibration

Prepare once, then give the same payload and output contract independently to at least two reviewers. Do not give either reviewer the full fixture suite, expectations, reference output, another reviewer's output, or prior scores. Capture and score each response separately against the same manifest.

After both runs, compare the existing metrics and case-level results without creating a total score:

- ceiling cases: preserve useful sanity checks, but inspect whether universally easy cases add discrimination;
- failure cases: distinguish genuine difficulty from unclear expectations, missing input, or a flawed contract;
- discriminative cases: identify fixtures where reviewers differ materially and inspect why;
- disagreement cases: determine whether multiple conclusions are defensible, allowed codes are too narrow, or abstention should be permitted;
- clean controls: check whether they expose over-reviewing;
- ambiguous controls: check whether abstention is used and evidenced correctly;
- evidence and finding codes: inspect whether requirements are localizable and stable across reviewers.

Do not rewrite fixtures merely to improve reviewer scores. Change a fixture only after documenting why its expectation, evidence, or abstention policy failed to represent the intended semantic-review contract.

## Interpretation boundary

This benchmark can show that a reviewer:

- follows the semantic finding contract;
- recognizes fixture-defined concepts using allowed alternative codes;
- cites supplied evidence;
- avoids unsupported findings on clean controls;
- abstains where fixtures require it;
- avoids configured production-routing overclaims.

It cannot show that the reviewer found every defect in an unseen Skill, that fixture expectations are universally correct, or that any runtime Router will select a Skill correctly. Runtime behavior remains the responsibility of observation and routing evaluation.
