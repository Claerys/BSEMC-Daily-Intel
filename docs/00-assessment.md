# 00 Architecture assessment

## 1. Repository state and prior work (reviewed 2026-11-29)

There is no existing codebase to retain. Three related projects were reviewed for reusable ideas; nothing is adopted just because it exists.

**BSEMC-PM-AI-Project01 (the club's planning repo, placeholders only).** It confirms the scope and adds constraints:
- Scope: EM news ranked by holdings (1.1), event tracking for holdings and watchlist (1.2), global macro affecting EM (1.3), daily or weekly email (2.1), **daily performance report** (2.2), short portfolio write-up (2.3), **monthly portfolio report** (3.1), and an **EM universe and screener** growing toward MSCI EM (3.2).
- Rules we adopt: a human signs off before anything is published under BSEMC's name; live ticker lists, positions and weights are never committed (`config/tickers.csv` style, gitignored); secrets only in `.env`.
- Facts: up to 20 tickers; benchmark EEM; a target of a first ranked feed by 2026-12-10.

**dailyainews (a Claude-skill news brief with a Python RSS funnel).** Worth adopting:
- **Google News RSS queries per company** (free, no key), recovering the real publisher from the feed's `<source>` element.
- **Source roles:** `primary` (cite), `citation` (open access, cite), `screening` (paywalled: discovery only, then find the same story on a citeable source). This fits our tiers and fixes a real problem with paywalled wires. Added to the [source registry](registry/source-registry.md).
- Score breakdown kept per item, and an Excel export for humans to eyeball.
- Gmail SMTP delivery for an internal list (free).
Not adopted: running research inside a chat skill (not repeatable or testable), Jaccard-of-title clustering (too weak for multilingual EM news), the 24-hour-only window.

**FlatJai (our own agent project, with evaluated "never invent a number" design).** Directly reusable patterns:
- `ModelClient.typed_call`: OpenAI-compatible client, JSON schema from Pydantic, one repair retry, think-block and fence stripping. It becomes the `openai_compatible` adapter (Ollama, vLLM, LM Studio), next to native adapters.
- A **polite fetcher**: robots.txt obeyed, per-domain minimum interval, bot challenges raise instead of retrying, raw bytes stored by SHA-256.
- **Self-hosted SearXNG** for free web search with code, including the setting that makes `site:` queries work.
- The evaluation method: a frozen snapshot, baselines (model only, single search), ablations, and an "invented facts" rate checked by independent code.

The design below already matched these ideas; the review changes the source strategy ([ADR-0011](decisions/0011-free-sources-and-search-discovery.md)) and adds price data and reports to the roadmap.

## 2. The proposal on one page

BSEMC Flagship ONE is a **modular monolith**: one Python codebase, one Postgres, one Redis. It runs as three processes (API, Celery workers, scheduler) plus a thin Next.js admin. Ten domain modules own their tables and talk through Python interfaces, never through each other's tables.

Seven ideas carry most of the design.

1. **The unit of research is the event, not the article.** Documents are evidence attached to events. Clustering runs before anything expensive, so 40 syndicated copies of one Reuters story cost one analysis and count as one source. ([ADR-0003](decisions/0003-event-centric-evidence-chain.md))
2. **The evidence chain is stored as six separate layers:** Document, Claim, Fact, Interpretation, Implication, Finding. Each layer holds foreign keys to the layer below it, so any sentence in a digest can be traced back to a URL and a quoted span. ([03 Data model](03-data-model.md))
3. **The LLM never supplies a URL, a date or a number that is not in a stored document.** Each LLM-extracted claim must carry a verbatim quote, and code string-matches that quote against the stored text. Claims whose quote is not found are rejected. The digest renderer resolves citations from database IDs, never from model output. ([ADR-0005](decisions/0005-deterministic-first-quote-anchored-llm.md))
4. **Macro reaches companies through an exposure graph.** Companies, countries, currencies, commodities, industries and ETFs are nodes. Exposures and relationships are edges, each with a channel, a sign, a weight, a time range and provenance. "Peru cuts rates" reaches EPU even though no article mentions EPU. Every digest item can show the path it took. This uses recursive SQL in Postgres; no graph database. ([ADR-0002](decisions/0002-postgres-system-of-record.md))
5. **Research is shared; relevance belongs to each watchlist.** Events, facts and interpretations are computed once. Scores and digests are computed per watchlist. Adding a recipient costs nothing in research. ([ADR-0007](decisions/0007-shared-research-per-watchlist-scoring.md))
6. **Time is first-class.** Each document keeps `published_at`, `first_seen_at` and `retrieved_at`. Each knowledge edge keeps a valid-time range and a recorded-time range. That makes a backtest honest: when replaying 14 March, it sees only documents first seen by then, and ETF holdings and exposures as they were known on that day. ([ADR-0006](decisions/0006-bitemporal-knowledge-and-documents.md))
7. **Scoring is a set of separately measured dimensions in a versioned profile.** Absolute thresholds, not top-N, decide what enters a digest, so a quiet day gives a short email. Weights change only through an evaluated new profile version. ([06 Scoring](06-scoring.md))

## 3. Why this shape

- **Monolith over microservices.** One team, one database, and a pipeline whose stages share most of their data. Splitting would add network failure modes and distributed transactions with no scaling benefit at this volume, which is estimated below. Module boundaries are enforced in code (import rules, tested), so a module can be extracted later if one stage, most likely ingestion, needs to scale on its own. ([ADR-0001](decisions/0001-modular-monolith.md))
- **Deterministic first.** Dedup, entity matching, time filtering, burst statistics and scoring arithmetic all need to be repeatable, testable and free. LLMs are used where judgment is genuinely needed: claim extraction from long text, disambiguating hard entity cases, and interpretation. Every LLM call is logged and cached by input hash, so a rerun is reproducible.
- **Relevance-driven ingestion.** We do not try to ingest the world. Pulls are driven by watchlist entities (their filings, their aliases in news queries) and by curated macro themes. A sampled broad emerging-market feed covers discovery. This keeps volume, cost and noise down.

### Volume estimate (assumption, to be measured in Phase 2)
With 7 to 200 securities and roughly 40 sources, we expect 2,000 to 20,000 documents a day before dedup, and 200 to 2,000 events a day after clustering. Of those, about 20 to 200 a day would pass the relevance gate and receive LLM work. Postgres with pgvector on a single VM handles this comfortably. The thing to watch is LLM cost, not database load.

## 4. Diagrams
- System context and modules: [02 Architecture](02-architecture.md#system-diagram)
- Research pipeline: [02 Architecture](02-architecture.md#research-pipeline)
- Evidence chain and ER diagram: [03 Data model](03-data-model.md)

## 5. Risks

Ranked by how likely each is to sink research quality.

| # | Risk | Type | Why it matters | Mitigation |
|---|---|---|---|---|
| R1 | **Source access and licensing** | Research | Primary sources for Vietnam, South Africa and Peru are fragmented, partly non-English, and sometimes licensed (JSE SENS, for example). Quality news wires are paywalled. Free sources alone may miss material events. | Build the source registry with access terms first. Measure recall against a gold set before buying data. Decide the budget early ([Q3](open-questions.md)). |
| R2 | **Non-English primary disclosures** | Research | HVN discloses in Vietnamese, Samsung in Korean, TSMC also in Chinese. Missing them means relying on slower secondary coverage. | Store the original, translate on demand, and run claim matching against the original text. Use English US filings (6-K) where they exist for TSMC, BHP and Dr Reddy's. |
| R3 | **No ground truth for "material"** | Research | Without a labelled set, scoring can't be tuned and claims about quality can't be checked. | Build the gold set early and in parallel ([09](09-evaluation.md)). Needs analyst time ([Q10](open-questions.md)). |
| R4 | **Exposure data is thin** | Research | The macro-to-company link is only as good as the exposure edges. Revenue by country or customer is often disclosed only in annual reports. | Curate edges for the seed set by hand from annual reports, with evidence links. The LLM may propose edges but cannot activate them ([ADR-0004](decisions/0004-knowledge-provenance.md)). |
| R5 | **LLM fabrication** | Technical | Invented numbers or links in an investment email destroy trust. | Quote anchoring, ID-based citation, and a rule that high-impact facts need a primary or independent second source ([07](07-evidence-verification.md)). |
| R6 | **Look-ahead bias in backtests** | Research | News sites edit articles and back-date timestamps; holdings change. | Use `first_seen_at` as the replay clock; keep document versions and a bitemporal knowledge model. Historical archives (such as GDELT) are flagged as lower-fidelity replay. |
| R7 | **Over-building the topic engine** | Delivery | Burst detection and emerging-topic discovery are seductive, but they are not on the critical path for a useful digest. | Topic intelligence comes after the core pipeline is evaluated ([10](10-implementation-plan.md)). |
| R8 | **LLM cost creep** | Technical | Per-document LLM calls scale with noise. | LLM work happens only per event and only after the relevance gate. Per-task budgets, a cost-per-useful-finding metric, and caching. |
| R9 | **Copyright and sign-off** | Business | Recipients are the internal team and members of a learning club (Q2 answered), so investment-advice risk is low. Reproducing article text still raises copyright issues. | Short quotes and links only. A "learning club, not advice" footer. A human signs off before anything goes out under BSEMC's name. |
| R10 | **Timezone and market-calendar errors** | Technical | Holdings span UTC-5 to UTC+10. A "daily" digest at the wrong cut-off misses or repeats events. | Delivery windows are stored as UTC intervals per subscription; periods are keyed idempotently ([04](04-research-pipeline.md#scheduling-and-idempotency)). |

## 6. Assumptions (flagged; correct any that are wrong)

- A1. Greenfield, single organisation (single tenant). No multi-tenant isolation.
- A2. Scale: under 50 watchlists, under 500 recipients, under 500 monitored securities in year one.
- A3. Digests are in English; sources may be in any language.
- A4. **Free sources only** (Q3 answered): official APIs and sites, RSS, Google News RSS, GDELT and self-hosted search ([ADR-0011](decisions/0011-free-sources-and-search-discovery.md)).
- A5. Watchlists may carry optional position weights. Without weights, all holdings count equally ([Q6](open-questions.md)).
- A6. Deployment is Docker Compose on one VM (or an equivalent small managed setup). There is no Kubernetes requirement.
- A7. Daily prices come from free sources (the club's scope item 2.2). They feed the performance report and, later, price-reaction materiality.
- A8. "Research run" means a digest assembly over events already processed. Ingestion and processing run continuously on their own schedules. A manual run triggers both a fresh ingestion pass and an assembly.
- A9. Postgres 16 or newer with the pgvector extension.
- A10. The vault lives in the same repository as the code, under `docs/`, so design and code change together.
