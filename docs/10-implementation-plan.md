# 10 Implementation plan

Small, testable phases. Each phase ends with an exit criterion that uses **real, traceable examples**, never synthetic data presented as research. Research infrastructure comes first, and the UI comes last.

```mermaid
flowchart LR
  P0["P0 Foundation"] --> P1["P1 Knowledge model + seed securities"]
  P1 --> P2["P2 Ingestion: 3 primary + 1 discovery source"]
  P2 --> P3["P3 Entity resolution"]
  P3 --> P4["P4 Events + clustering"]
  P4 --> P5["P5 Claims + verification"]
  P5 --> P6["P6 Exposure propagation + scoring v1"]
  P6 --> P7["P7 Digest + email + scheduling"]
  P2 -. parallel .-> G["Gold set labelling (analyst)"]
  G --> P8["P8 Evaluation harness + replay"]
  P7 --> P8
  P8 --> P9["P9 Analysis + implications (LLM)"]
  P8 --> P10["P10 Topic intelligence"]
  P9 --> P11["P11 Admin UI"]
  P10 --> P11
  P11 --> P12["P12 Source expansion driven by coverage metrics"]
```

Status (2026-12-03): **P0 to P9 and P11 are built** (P11 as the Next.js admin). P10 topic intelligence is not built, so the momentum score stays 0. P12 is ongoing.

### Thin slice for the club's 2026-12-10 target
The planning repo targets "a first ranked feed by Dec 10". Rather than wait for P7, a thin vertical slice ships first, then each phase deepens it:
1. P1-lite: the 7 seed securities with exchange-qualified identifiers and aliases.
2. P2-lite: Google News RSS per alias and theme, SEC EDGAR for the ADR issuers, and SearXNG primary-source checks.
3. P4-lite: MinHash syndication collapse and entity-plus-time grouping into events.
4. Scoring v0: relevance by direct mention only, source role, independent-source count, recency.
5. A ranked HTML digest preview (not sent) that a human reviews.
Everything in the slice already writes the final tables, so nothing is thrown away.

Critical path: P0 → P4, then P8. Gold set labelling must start during P2, or P8 stalls waiting for analysts.

| Phase | Scope | Exit criterion |
|---|---|---|
| **P0 Foundation** (Step 4 of the brief) | Repository layout, uv and pyproject, pydantic-settings, FastAPI app with health and readiness, SQLAlchemy 2 session, Alembic baseline, Celery and Redis with a `tick` beat task, `job_run` idempotency helper, structlog, error hierarchy, pytest with testcontainers Postgres (pgvector image), import-linter contracts, Docker Compose (api, worker, beat, postgres, redis, minio), CI | `docker compose up` passes health checks. A test proves a task with the same idempotency key runs once under concurrent enqueue. |
| **P1 Knowledge model** | Entity, alias, issuer, security, identifiers, relationship, exposure, fund holding (bitemporal). Registry YAML sync. OpenFIGI lookup. Seed the 7 securities with identifiers verified against primary sources. Hand-curate about 5 to 10 exposures per seed company with evidence links (annual report pages). | Ticker ambiguity tests: `HVN` without an exchange returns 2 or more candidates; `BHP` resolves per MIC. EPU look-through from a real dated iShares holdings file. An as-of query returns different holdings for two dates. |
| **P2 Ingestion** | Fetcher framework, blob store, fetch runs, normalization, versioning. Sources: SEC EDGAR (TSMC, BHP and Dr Reddy's US filings), OpenDART (Samsung), one central bank, GDELT (discovery). | A week of real documents stored with all timestamps. A re-run inserts 0 duplicates. A changed document creates version 2. Source health dashboard query. |
| **P3 Entity resolution** | Alias automaton, NER, disambiguation, mentions, review queue for unmatched organisations | Labelled sample of 200 mentions: precision ≥ 0.95 for seed entities. Samsung group vs Samsung Electronics test cases pass. |
| **P4 Events and clustering** | Event taxonomy load, rule classifier, MinHash syndication, incremental same-event linking, merge log, embedding model choice (measured) | A real earnings release plus its press coverage forms one event with correct independent-source count. Duplicate-event and over-merge rates measured on a labelled pairs set. |
| **P5 Claims and verification** | Rule extractors (EDGAR and DART structured fields), LLM adapter (first provider) and prompt registry, quote-anchored claim extraction, fact clustering, status rules, document-version retraction | On 20 real events: evidence support rate ≥ 0.98 on manual check. A planted bad quote is rejected in tests. |
| **P6 Scoring v1** | Exposure propagation (recursive CTE), relevance gate, 8 dimensions, profile v1, explanations | For a real macro event (a central bank decision), relevance reaches the right holdings through stored paths, and the explanation shows the path. |
| **P7 Digest** | Watchlists, subscriptions, timezone windows, digest assembly, renderer with placeholder validation, email adapter (provider TBD), delivery idempotency, manual run API | A real digest for the seed watchlist sent to a test inbox. Re-running the same period sends nothing. A quiet-day digest says so. |
| **P8 Evaluation** | Gold set import, replay harness with as-of filters, metric suite, CI frozen evaluation, feedback API | First baseline report on the June to August window. |
| **P9 Analysis** | Company, industry and macro interpretation prompts, implications, direction consistency check, budgets | Interpretations cite only valid fact IDs (100%). Analyst review of 30 interpretations. |
| **P10 Topic intelligence** | Taxonomy matching, topic daily statistics, burst scores with breadth guard, clustering, proposed topics | A known historical surge in the replay window is detected, and syndication-only spikes are not. |
| **P11 Admin UI** | Next.js: watchlists, recipients, schedules, run status, finding inspector with evidence chain, labelling, review queues | An admin can do FR1 to FR8 without the API. |
| **P12 Expansion** | Add sources where the coverage metric shows gaps (JSE, HOSE, BSE, TWSE MOPS, SMV/BVL, ASX), translation, price data | Coverage per holding ≥ target. |

## Critical-path decisions needed before or during early phases
- Data budget and licensing (affects P2 and P12): [Q3](open-questions.md)
- Embedding model (P4): [Q5](open-questions.md)
- First LLM provider (P5): [Q8](open-questions.md)
- Email provider and sending domain (P7): [Q7](open-questions.md)
- Analyst time for the gold set (starts in P2): [Q10](open-questions.md)
