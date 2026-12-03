# 02 Architecture

## System diagram

```mermaid
flowchart LR
  subgraph External
    SRC["Sources: exchanges, regulators, central banks, stats agencies, company IR, news, GDELT"]
    LLM["LLM providers: Anthropic, OpenAI, Gemini, local"]
    MAIL["Email provider"]
    REF["Reference data: OpenFIGI, GLEIF, ETF holdings files"]
  end

  subgraph Platform["Modular monolith (one codebase)"]
    API["FastAPI: admin and inspection API"]
    WK["Celery workers: ingest, process, analyse, deliver"]
    SCH["Scheduler: one beat process, schedules read from Postgres"]
  end

  UI["Next.js admin (thin)"] --> API
  API --> PG[("PostgreSQL + pgvector")]
  WK --> PG
  SCH --> RQ[("Redis: broker and locks")]
  API --> RQ
  RQ --> WK
  WK --> BLOB[("Blob store: raw HTML/PDF, content-addressed")]
  WK --> SRC
  WK --> REF
  WK --> LLM
  WK --> MAIL
```

Processes: `api`, `worker` (separate queues: `ingest`, `process`, `llm`, `deliver`), `beat`, `web`, plus `postgres`, `redis` and `minio` (or a local volume) in Docker Compose.

Redis is only a broker and lock service. **Postgres is the source of truth** for job state. If Redis is wiped, runs can be rebuilt from Postgres.

## Research pipeline

```mermaid
flowchart TD
  A["1 Collect: per-source fetchers, cursors, rate limits"] --> B["2 Normalize: extract text, language, timestamps, content hash, versioning"]
  B --> C["3 Resolve entities: alias match, NER, instrument resolution, confidence"]
  C --> D["4 Topics and keywords: taxonomy match, keyphrases, embedding"]
  D --> E["5 Detect event candidates: event-type rules plus classifier"]
  E --> F["6 Cluster: syndication collapse (MinHash), same-event linking (embeddings, entities, time, figures)"]
  F --> G{"Relevance gate: exposure path to any watchlist, or macro/theme of interest"}
  G -- no --> T["Kept for topic statistics only"]
  G -- yes --> H["7 Extract claims (rules, then LLM with quote anchoring)"]
  H --> I["8 Verify: quote match, primary-source check, cross-source corroboration"]
  I --> J["9 Analyse: company, industry, macro interpretation citing fact IDs"]
  J --> K["10 Portfolio impact: exposure propagation, direction, horizon"]
  K --> L["11 Score per watchlist: dimensions, profile, explanation"]
  L --> M["12 Digest: select by threshold, allocate sections, render, send once"]
  T --> D2["Topic momentum and emerging-topic discovery"]
  D2 --> L
```

Steps 1 to 6 are cheap and deterministic, and run on everything. Steps 7 to 10 cost money and run only on events that pass the gate. Step 11 is cheap, and is recomputed per watchlist and whenever a profile changes. Step 12 runs per subscription period.

Events are **living objects**. A new document can join an open event at any time. That triggers re-verification, and re-analysis if the facts change materially. An event closes after a quiet window (72h by default).

## Modules

Each module is a Python package with its own `models.py`, `service.py` (public interface), `tasks.py` (Celery tasks) and `tests/`. Modules import other modules only through `service.py`. An import-linter contract in CI enforces this.

| Module | Owns | Depends on |
|---|---|---|
| `core` | config, logging, DB session, job runs, idempotency, time utilities | nothing |
| `knowledge` | entities, aliases, securities, issuers, relationships, exposures, fund holdings | core |
| `sources` | source registry, fetchers, fetch runs, blob store | core |
| `documents` | documents, versions, normalization, embeddings, mentions | core, sources, knowledge |
| `topics` | taxonomy, document-topic links, daily statistics, bursts, discovered topics | core, documents |
| `events` | event types, events, event-document and event-entity links, clustering | core, documents, knowledge |
| `evidence` | claims, facts, verification | core, events, documents, llm |
| `analysis` | interpretations, implications, exposure propagation | core, evidence, knowledge, llm |
| `scoring` | profiles, event scores, explanations | core, events, evidence, analysis, topics |
| `delivery` | watchlists, recipients, subscriptions, digests, deliveries, rendering, email adapter | core, scoring, knowledge |
| `llm` | provider adapters, prompt registry, structured output, call log, cost | core |
| `evaluation` | gold sets, feedback, eval runs, replay harness | everything (read-only) |

## Scheduling and runs
- **Ingestion:** a schedule per source in the `source` table (for example EDGAR every 10 minutes, central banks hourly, GDELT every 15 minutes). The beat process runs one `tick` task each minute. It reads due schedules from Postgres and enqueues them. Schedules are therefore editable from the admin UI with no redeploy.
- **Processing:** event-driven. When a document is stored, its normalize and resolve chain is enqueued.
- **Digest:** for each subscription, the next period is computed in the subscription's IANA timezone and stored as a UTC window. The assembly task is keyed `digest:{subscription_id}:{period_key}`.
- **Idempotency:** each task has a natural key with a unique constraint in `job_run`. Writes are upserts on natural keys (document `(source_id, canonical_url, content_hash)`, delivery `(digest_id, recipient_id)`). Email sending records the provider's message ID before marking the job done, and checks for it on retry. See [ADR-0008](decisions/0008-celery-redis-postgres-idempotency.md).

## Proposed repository layout

```
bsemc-flagship-one/
  backend/
    pyproject.toml           # uv-managed; ruff, mypy, pytest, import-linter
    alembic/                 # migrations
    src/bsemc/
      core/ knowledge/ sources/ documents/ topics/ events/
      evidence/ analysis/ scoring/ delivery/ llm/ evaluation/
      api/                   # FastAPI routers (thin, call services)
      prompts/               # versioned prompt templates (YAML/Jinja)
      registry/              # loaders for docs/registry data files
    tests/                   # unit, integration (testcontainers Postgres), fixtures of real documents
  web/                       # Next.js admin
  data/registry/             # machine-readable sources, taxonomies, seed securities (YAML)
  docs/                      # this vault
  docker-compose.yml
  .env.example               # names only, never values
```

Registries are machine-readable YAML under `data/registry/` and are loaded into Postgres by an idempotent sync command. The Markdown pages in `docs/registry/` explain them and link to the YAML.

## Cross-cutting
- **Logging:** structured JSON (structlog). Every log line in a task carries `job_run_id`, `event_id` and `document_id` where relevant.
- **Errors:** a typed hierarchy split into retryable and permanent. Retryable errors use exponential backoff with jitter. Permanent errors mark the job failed and appear in the run inspector.
- **Metrics:** Prometheus counters for documents, events, LLM tokens and cost, fetch failures per source, and digest send outcomes.
- **Config:** pydantic-settings, environment-driven, with one `Settings` object. Profiles and thresholds that analysts tune live in the database (versioned), not in environment variables.
