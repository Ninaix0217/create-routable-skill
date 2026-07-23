# Routing Evaluation

## Contents

1. Test categories
2. Metrics
3. Forward-testing protocol
4. Failure diagnosis

## Test categories

- `positive`: requests that must select the target skill.
- `negative`: topically related requests that must reject it.
- `confusable`: requests near an identified neighboring skill. Include both sides of each boundary.
- `composition`: requests requiring the target plus other skills. Record primary and supporting skills.

Use natural requests rather than descriptions copied from the metadata. Vary vocabulary, specificity, artifact names, and implicit intent. Do not place the skill name in ordinary implicit-routing prompts.

## Metrics

Track routing separately from execution:

- Selection recall: selected positives / all positives.
- Rejection precision proxy: rejected negatives / all negatives.
- Confusion rate: requests routed to the named nearest neighbor incorrectly / confusable requests.
- Top-K recall: cases where the correct skill appears in the candidate list / all cases, when candidate ranks are available.
- Execution success: correctly routed cases whose task completes.

A task completed without the intended skill is an execution success but a routing failure.

## Forward-testing protocol

1. Start with a fresh context that can discover the installed skill.
2. Submit the raw request without expected labels or design rationale.
3. Capture selected skills, rejected skills if observable, output, and errors.
4. Score against the JSONL fixture after the run.
5. Test at least one positive, one negative, both sides of a confusable boundary, and one composition case when applicable.
6. Remove or isolate generated artifacts before subsequent trials so they do not leak expected behavior.

## Failure diagnosis

- False negative: add the missing discriminative scenario to metadata only if it generalizes.
- False positive: strengthen the exclusion or narrow a broad capability phrase.
- Neighbor confusion: write a sharper observable distinction in both affected skills when authorized.
- Correct route, poor output: fix body instructions or resources, not routing metadata.
- Correct Top-K recall, bad final selection: improve reranking or boundary evidence.
- Missing Top-K recall: improve indexing, embeddings, keywords, or taxonomy outside this skill.
