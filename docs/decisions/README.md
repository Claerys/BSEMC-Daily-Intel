# Architecture decision records

Format: context, decision, consequences, alternatives. Status is `Proposed` until confirmed by the project owner. A decision changes only through a new ADR that supersedes the old one.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith.md) | Modular monolith with enforced module boundaries | Proposed |
| [0002](0002-postgres-system-of-record.md) | PostgreSQL (with pgvector) as the only system of record; no graph database | Proposed |
| [0003](0003-event-centric-evidence-chain.md) | Event-centric model with a six-layer evidence chain | Proposed |
| [0004](0004-knowledge-provenance.md) | Knowledge edges require provenance; LLM edges are proposals | Proposed |
| [0005](0005-deterministic-first-quote-anchored-llm.md) | Deterministic first; LLM output quote-anchored and ID-cited; no agents | Proposed |
| [0006](0006-bitemporal-knowledge-and-documents.md) | Bitemporal knowledge model and document versioning | Proposed |
| [0007](0007-shared-research-per-watchlist-scoring.md) | Shared research, per-watchlist scoring and delivery | Proposed |
| [0008](0008-celery-redis-postgres-idempotency.md) | Celery and Redis for execution; Postgres for job state and idempotency | Proposed |
| [0009](0009-no-automatic-weight-changes.md) | Scoring weights change only through evaluated profile versions | Proposed |
| [0010](0010-instrument-identification.md) | Securities identified by MIC plus local code, never ticker alone | Proposed |
| [0011](0011-free-sources-and-search-discovery.md) | Free sources only, with search-driven discovery | Accepted |
| [0012](0012-v1-implementation-choices.md) | First implementation: deviations from the design | Accepted |
| [0013](0013-club-scope-reports-and-universe.md) | Club scope: performance, portfolio note, monthly report, EM universe | Accepted |
