# ADR-0002 PostgreSQL (with pgvector) as the only system of record; no graph database
Status: Proposed (2026-11-29)

## Context
The knowledge model is a graph (entities, relationships, exposures). Semantic search needs vectors. Separate stores (Neo4j, a vector DB, Elasticsearch) are common choices.

## Decision
PostgreSQL holds all structured state: relational tables, pgvector HNSW indexes for embeddings, `pg_trgm` for fuzzy alias match, and recursive CTEs for exposure propagation (path depth 3 or less). Raw document bytes go to a content-addressed blob store (MinIO or local volume) with keys in Postgres.

## Consequences
- One backup, one consistency model, transactional writes across documents, events and scores.
- Graph traversal is limited to shallow, bounded paths. That is all relevance scoring needs.
- Revisit if: traversal over more than 3 hops becomes necessary, propagation p95 exceeds 500 ms at production edge counts, or the vector corpus exceeds what HNSW in Postgres serves within latency targets. A new ADR with measurements is required.

## Alternatives
Neo4j: rejected for now (a second consistency domain with no demonstrated need). A dedicated vector DB: rejected for now (volume is small). Elasticsearch: deferred (Postgres full text is sufficient for admin search).
