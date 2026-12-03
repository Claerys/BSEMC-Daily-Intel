# ADR-0003 Event-centric model with a six-layer evidence chain
Status: Proposed (2026-11-29)

## Context
Article-centric summarizers repeat the same story many times, count syndication as confirmation, and blur fact with opinion.

## Decision
The unit of research is the event. Documents attach to events with roles (primary, independent, syndicated copy, follow-up). Content is stored in separate layers: document, claim (quoted), fact (verified status), interpretation (cites fact IDs), implication (cites exposure path), finding (event × watchlist score). Expensive work runs per event, not per document.

## Consequences
- Duplicate coverage costs one analysis. Independence is measurable.
- Clustering quality becomes critical. Errors in either direction (split or merged) have to be measured continuously.
- Events are mutable while open, so downstream stages re-run on input change (fingerprinted).

## Alternatives
Per-article summarization plus LLM dedup: rejected (cost scales with noise, and it is not auditable).
