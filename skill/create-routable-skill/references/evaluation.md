# Routing Evaluation

## Contents

1. Evidence boundary
2. Test categories
3. Observation contract
4. Evaluation harness
5. Metrics and regression
6. Fresh-context protocol
7. Failure diagnosis

## Evidence boundary

The fixture defines expected routes. It does not prove that a runtime selected them. Classify every test outcome before scoring it:

| Evidence level | What qualifies | What it proves |
| --- | --- | --- |
| `direct` | The runtime or a trustworthy trace explicitly exposes the selected Skill name or route. | The surfaced route for that run. |
| `inferred` | Selection is inferred from assistant behavior, emitted artifacts, announcements, or tool use. | External behavior consistent with a route, not internal router telemetry. |
| `unobservable` | The environment does not expose enough route evidence. | Nothing about routing correctness; preserve the gap instead of guessing. |

In ordinary Codex sessions, the raw prompt and resulting behavior are observable. Explicit Skill/tool calls may be directly observable when the runtime surfaces them. Candidate lists, rejected candidates, Top-K ranks, embedding scores, router logits, and internal selection reasons are not observable unless a real interface exposes them. Never reconstruct those values from prose or lexical scores.

## Test categories

- `positive`: requests that must select the target Skill.
- `negative`: topically related requests that must reject it.
- `confusable`: requests near an identified neighboring Skill. Include both sides of each boundary.
- `composition`: requests requiring the target plus other Skills. Record primary and supporting Skills.

Use natural requests rather than descriptions copied from metadata. Vary vocabulary, specificity, artifact names, and implicit intent. Do not place the Skill name in ordinary implicit-routing prompts.

## Observation contract

Capture one JSON object per fixture case. Missing cases may be omitted. An unobservable case must not contain a guessed route.

```json
{
  "id": "review-terraform-modules-positive-001",
  "actual": {
    "decision": "select",
    "skills": ["review-terraform-modules"],
    "primary": null,
    "supporting": []
  },
  "evidence": {
    "level": "direct",
    "fresh_context": true,
    "source": "runtime trace surfaced the selected Skill"
  }
}
```

Allowed decisions are `select`, `reject`, `compose`, and `unknown`. They are normalized relative to the fixture's target Skill: `select` contains the one selected target, `reject` omits the target and may list the observed alternative route, and `compose` records primary and supporting Skills separately. Use `unknown` only with `level: unobservable`, empty route fields, and a source describing the visibility gap. For `inferred`, identify the external behavior used for inference without calling it telemetry.

## Evaluation harness

`evaluate_routing.py` is a deterministic scorer, not a runtime router:

```powershell
python scripts/evaluate_routing.py routing-tests.jsonl `
  --observations observations.jsonl `
  --output routing-report.json
```

Useful gates:

- `--require-complete`: fail when any fixture case is missing or unobservable.
- `--min-direct-coverage 0.8`: require a minimum fraction of directly observed cases.
- `--min-direct-fresh-coverage 0.8`: require direct evidence from fresh contexts, which is the stronger regression gate.
- `--baseline previous-report.json --fail-on regression`: fail only on newly failing comparable cases.
- `--fail-on incorrect`: fail when any scorable case is incorrect.

An external adapter may start fresh sessions, submit raw prompts, and write observation JSONL. Keep that adapter outside this toolkit unless it is specific, stable, and exposes real route evidence. The evaluator deliberately has no built-in Codex Router API, agent framework, or prompt-execution abstraction.

## Metrics and regression

The report keeps these quantities separate:

- observation coverage: cases with any submitted observation;
- scorable coverage: `direct` plus `inferred` cases;
- direct coverage and direct accuracy;
- fresh-context direct coverage and accuracy;
- inferred case count and inferred accuracy;
- missing and unobservable cases;
- accuracy by positive, negative, confusable, and composition category;
- new, resolved, and unchanged failures against a previous report.

Overall accuracy includes direct and inferred evidence for operational usefulness, but it is not a production-routing claim. Use fresh-context direct accuracy for the strongest available evidence and always report its coverage. Regression comparisons are case-level and only compare runs where both results are scorable and the expected route is unchanged. The semantic fixture fingerprint ignores JSON formatting and line endings; a changed fingerprint therefore indicates test-set drift rather than platform formatting.

Do not report Top-K recall unless a real candidate list and rank are captured. Task completion remains separate from routing correctness: completing a task without the intended Skill is an execution success but a routing failure.

## Fresh-context protocol

1. Start a fresh context that can discover the installed Skill catalog.
2. Submit the fixture's raw prompt without expected labels, neighbor names, or design rationale.
3. Capture only evidence the environment actually exposes.
4. Mark whether the run used a fresh context and name the evidence source.
5. Remove or isolate generated artifacts before subsequent trials so they do not leak expected behavior.
6. Score observations only after capture, then retain the report as the regression baseline.

Test at least one positive, one negative, both sides of every confusable boundary, and one composition case when applicable. A complete release gate should cover the entire fixture, but environments with limited visibility should preserve unobservable cases instead of inventing results.

## Failure diagnosis

- False negative: add the missing discriminative scenario to metadata only if it generalizes.
- False positive: strengthen the exclusion or narrow a broad capability phrase.
- Neighbor confusion: inspect the observable boundary in both affected Skills; update both only when authorized.
- Correct route, poor output: fix body instructions or resources, not routing metadata.
- Inferred success without direct evidence: improve the external adapter or keep the limitation explicit.
- Candidate not retrieved by lexical analysis: improve catalog candidate generation, not evaluation scoring.
- Missing internal ranks or scores: integrate with a runtime-owned telemetry surface; do not emulate it here.
