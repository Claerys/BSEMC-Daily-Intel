# ADR-0005 Deterministic first; LLM output quote-anchored and ID-cited; no agents
Status: Proposed (2026-11-29)

## Context
The brief forbids fabricated links, dates, figures and events, and asks that deterministic methods be used where possible.

## Decision
1. Deterministic code for fetch, parse, dedup, matching, statistics, propagation and scoring.
2. LLM-extracted claims must include a verbatim quote that code locates in the stored document. Any value must appear in that quote.
3. LLM analysis cites fact IDs. The renderer substitutes figures and links from the database. Free-standing numbers or URLs in model prose fail validation.
4. Each LLM task is a single structured call. No agent loops or multi-agent orchestration unless an evaluation on the gold set shows a measured gain.

## Consequences
- Fabrication is structurally blocked for links, dates and figures. Interpretation can still be wrong, which is why it is labelled as interpretation and evaluated.
- Some valid claims are lost when quotes do not match exactly (OCR, reformatting). Fuzzy matching at 0.95 or above reduces this; the rate is tracked.

## Alternatives
Trusting model citations: rejected. Agentic research loops: deferred pending evaluation.
