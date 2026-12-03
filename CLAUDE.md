# BSEMC Daily Intel: context for Claude

Research-first investment intelligence backend for the BSEMC learning club's emerging-markets portfolio (internal recipients only). Built by two club members, who also label the evaluation gold set.

## Read first
- `docs/00-assessment.md` (the proposal on one page, prior work reviewed), `docs/10-implementation-plan.md` (phases and exit criteria), `docs/decisions/` (ADRs), `docs/open-questions.md`.
- The brief that started this project is summarised in `docs/01-product-requirements.md`.

## Decisions that hold (change only through a new ADR)
- Modular monolith, Python 3.13, FastAPI, sync SQLAlchemy 2, Alembic, Celery + Redis, Postgres 17 + pgvector. No graph DB, no microservices, no agent frameworks.
- Event-centric evidence chain: document, claim (verbatim quote, string-matched), fact, interpretation (cites fact IDs), implication (cites exposure path). The LLM never supplies URLs, dates or figures.
- Free sources only (ADR-0011): official APIs/sites, Google News RSS, self-hosted SearXNG, GDELT. Source roles primary / citation / screening (screening = discovery only, never linked).
- Every task idempotent via `bsemc.core.jobs.claim` / `run_once` on a natural key.
- Bitemporal knowledge (valid + recorded time); replay clock is `first_seen_at`.
- Scoring: separate dimensions, gates, absolute thresholds, versioned profiles; no automatic weight changes.

## Working rules
- Tests hit real Postgres (testcontainers, `pgvector/pgvector:pg17`). `test_models_match_migrations` fails if a model changes without a migration.
- `make lint` must pass: ruff, mypy --strict, import-linter layers.
- Phase exit criteria use real, traceable examples; nothing synthetic presented as research.
- Mark unverified facts about markets and sources `to verify` in docs. Record journal entries in `BUILD_LOG.md`.
- Never commit live watchlists, positions or weights. Few em dashes in docs.
- Reused patterns: a polite fetcher, typed LLM calls with one repair retry, SearXNG discovery, and Google News RSS with source roles.
