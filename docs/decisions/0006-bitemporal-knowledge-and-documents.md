# ADR-0006 Bitemporal knowledge model and document versioning
Status: Proposed (2026-11-29)

## Context
Backtesting must avoid look-ahead bias. ETF holdings, exposures and relationships change over time, and articles get edited after publication.

## Decision
Knowledge edges and fund holdings carry valid time (`valid_from`, `valid_to`) and recorded time (`recorded_at`, `superseded_at`). Updates supersede; they never overwrite. Documents carry `published_at`, `first_seen_at` and `retrieved_at`, and changed content creates a new version. The replay clock is `first_seen_at`. Backfilled documents are labelled low fidelity.

## Consequences
- Queries take `as_of` and `known_at` parameters, which adds complexity to every knowledge read (wrapped in service functions).
- Storage grows with versions, which is acceptable at this volume.

## Alternatives
Current-state-only tables plus audit log: rejected (as-of reconstruction is error-prone).
