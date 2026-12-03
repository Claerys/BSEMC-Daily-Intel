# ADR-0009 Scoring weights change only through evaluated profile versions
Status: Proposed (2026-11-29)

## Context
Feedback labels are biased (only shown items get labelled) and sparse. Automatic weight updates can silently degrade recall.

## Decision
Weights, gates and thresholds live in versioned `scoring_profile` rows. A new profile must run an offline evaluation (gold and feedback sets) and at least one week in shadow mode, and must not regress recall or Precision@5 beyond tolerance. Only then can an admin activate it. Every digest records the profile it used.

## Consequences
- Slower tuning, but every ranking change is attributable and reversible.
