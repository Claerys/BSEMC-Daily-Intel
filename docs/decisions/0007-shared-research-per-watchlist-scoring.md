# ADR-0007 Shared research, per-watchlist scoring and delivery
Status: Proposed (2026-11-29)

## Context
Many watchlists and recipients overlap in holdings and macro scope.

## Decision
Ingestion, events, claims, facts, interpretations and implications are global. Relevance, scores, digests and deliveries are per watchlist and subscription. Digest items freeze the text and score snapshot as sent.

## Consequences
- Research cost scales with distinct entities, not with recipients.
- Interpretations must be written per event and affected entity, not per audience. Audience-specific framing happens only at render time.
