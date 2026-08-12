# Changelog

All notable changes to this project are documented here.

## Unreleased

- Added a model-agnostic blind benchmark protocol with deterministic reviewer payloads and manifests.
- Added capture and verification contracts for suite identity, artifact fingerprints, and complete unique fixture outputs.
- Delegated verified blind-run scoring to the existing semantic benchmark without model execution or new aggregate metrics.
- Added a model-agnostic semantic reviewer fixture suite, output validator, and deterministic benchmark scorer.
- Added clean and ambiguous controls, formal abstention, evidence association, overclaim detection, and reviewer-quality metrics.
- Added a unified routing finding contract and deterministic specification reviewer.
- Added two-sided coverage reporting for every declared confusable-skill boundary.
- Added optional catalog-presence checks and an explicit semantic-review integration contract.
- Added an observation-based routing evaluator with direct, inferred, and unobservable evidence levels.
- Added category metrics, coverage gates, baseline comparison, and case-level regression detection.
- Clarified that prompt execution and runtime telemetry belong to external adapters, not this toolkit.

## 1.0.0 - 2026-07-23

- Introduced the `create-routable-skill` Codex Skill.
- Added create and update routing-contract modes.
- Added positive, negative, confusable, and composition evaluation cases.
- Added deterministic specification validation and JSONL fixture generation.
- Added installed-skill catalog collision analysis with explicit limitations.
- Added bilingual documentation, examples, tests, CI, and public contribution guidance.
