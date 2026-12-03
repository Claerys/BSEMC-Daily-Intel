# 03 Data model

## The evidence chain

```mermaid
flowchart LR
  D["Document: URL, publisher, published_at, first_seen_at, text, hash"] -->|"quoted span"| C["Claim: subject, predicate, value, unit, period, quote"]
  C -->|"supports / contradicts"| F["Fact: canonical statement, verification status"]
  F -->|"cited by ID"| I["Interpretation: analysis kind, reasoning, uncertainty"]
  I --> P["Implication: holding, direction, horizon, exposure path, confidence"]
  P --> R["Finding: event + implications + scores, per watchlist"]
  E["Event: type, entities, time, cluster of documents"] --- D
  E --- F
  E --- I
```

Rules:
- A **claim** always points to exactly one document and holds a verbatim quote with character offsets. If the quote is not in the stored text, the claim is rejected.
- A **fact** exists only when at least one claim supports it. Its status is computed from its supporting and contradicting claims and from source tiers (see [07](07-evidence-verification.md)).
- An **interpretation** lists the fact IDs it relies on. If it cites an unknown ID, or a fact that is `disputed` or `retracted`, it fails validation.
- An **implication** stores the exposure path that produced it, as a list of edge IDs.
- A **finding** is a view: `event × watchlist` with its score row. It is not a separate copy of the content.

## Knowledge model

A single `entity` supertype table keeps edges uniform: companies, countries, currencies, commodities, industries, products, themes, regulators, indices and people are all entities. Typed detail tables hold kind-specific columns.

```mermaid
erDiagram
  ENTITY ||--o{ ENTITY_ALIAS : "known as"
  ENTITY ||--o| ISSUER : "is (company)"
  ISSUER ||--o{ SECURITY : issues
  SECURITY ||--o{ SECURITY_IDENTIFIER : "has"
  ENTITY ||--o{ RELATIONSHIP : "src"
  ENTITY ||--o{ RELATIONSHIP : "dst"
  ENTITY ||--o{ EXPOSURE : "exposed entity"
  ENTITY ||--o{ EXPOSURE : "exposure target"
  SECURITY ||--o{ FUND_HOLDING : "fund"
  SECURITY ||--o{ FUND_HOLDING : "holding"

  SOURCE ||--o{ FETCH_RUN : runs
  SOURCE ||--o{ DOCUMENT : publishes
  DOCUMENT ||--o{ MENTION : contains
  ENTITY ||--o{ MENTION : "mentioned"
  DOCUMENT ||--o{ EVENT_DOCUMENT : "evidence for"
  EVENT ||--o{ EVENT_DOCUMENT : has
  EVENT ||--o{ EVENT_ENTITY : involves
  EVENT_TYPE ||--o{ EVENT : classifies
  DOCUMENT ||--o{ CLAIM : yields
  EVENT ||--o{ CLAIM : about
  CLAIM ||--o{ FACT_CLAIM : ""
  FACT ||--o{ FACT_CLAIM : ""
  EVENT ||--o{ FACT : establishes
  EVENT ||--o{ INTERPRETATION : analysed
  INTERPRETATION ||--o{ IMPLICATION : implies
  ENTITY ||--o{ IMPLICATION : "affected"

  WATCHLIST ||--o{ WATCHLIST_ITEM : contains
  SECURITY ||--o{ WATCHLIST_ITEM : ""
  WATCHLIST ||--o{ SUBSCRIPTION : ""
  RECIPIENT ||--o{ SUBSCRIPTION : ""
  SCORING_PROFILE ||--o{ EVENT_SCORE : ""
  EVENT ||--o{ EVENT_SCORE : ""
  WATCHLIST ||--o{ EVENT_SCORE : ""
  SUBSCRIPTION ||--o{ DIGEST : ""
  DIGEST ||--o{ DIGEST_ITEM : ""
  DIGEST ||--o{ DELIVERY : ""
```

## Tables (key columns)

### Knowledge
- `entity(id, kind, canonical_name, country_code, attrs jsonb, created_at)`
- `entity_alias(entity_id, alias, normalized, lang, alias_type[name|ticker|abbrev|local_script], is_ambiguous, source)`: unique `(normalized, entity_id)`
- `issuer(entity_id PK, lei, domicile, primary_industry_id)`
- `security(id, issuer_entity_id null, kind[equity|etf|adr|gdr|pref|bond|index], name, currency, mic, local_code, is_primary_listing)`: unique `(mic, local_code)`. A ticker alone never identifies a security.
- `security_identifier(security_id, scheme[isin|figi|composite_figi|share_class_figi|cusip|sedol|local], value, valid_from, valid_to)`
- `relationship(id, src_entity_id, dst_entity_id, rel_type, attrs, weight, valid_from, valid_to, recorded_at, superseded_at, method[curated|extracted|llm_proposed|reference_data], confidence, status[proposed|active|rejected], evidence_document_id, evidence_claim_id, reviewed_by)`
  - rel_type examples: `subsidiary_of`, `parent_of`, `supplier_to`, `customer_of`, `competitor_of`, `produces`, `operates_in`, `in_industry`, `member_of_theme`, `regulated_by`, `jv_partner`, `associate_of`.
- `exposure(id, entity_id, target_entity_id, channel[revenue|cost_input|asset_location|listing|funding_currency|reporting_currency|regulatory|demand], share numeric null, sensitivity smallint[-1,0,1], magnitude_bucket, valid_from, valid_to, recorded_at, superseded_at, method, confidence, status, evidence_document_id, notes)`
  - **Direct** exposure: the entity itself (Vietnam Airlines' `cost_input` on jet fuel). **Indirect** exposure: reached through paths (EPU, holding, an issuer, the copper price).
- `fund_holding(fund_security_id, holding_security_id null, holding_entity_id null, weight, as_of, source_document_id)`: the full holdings file for each `as_of` is stored, so look-through on any past date is exact.

Bitemporal columns (`valid_*` = true in the world, `recorded_at`/`superseded_at` = when we knew it) are why a backtest can ask "what did we believe on date X about the world on date X" ([ADR-0006](decisions/0006-bitemporal-knowledge-and-documents.md)).

### Sources and documents
- `source(id, slug, name, kind[exchange|regulator|central_bank|statistics|government|company_ir|wire|news|aggregator|reference], tier[1..5], country, languages, access[api|rss|scrape|licensed|manual], terms_note, fetcher, fetch_config jsonb, schedule, enabled)`
- `fetch_run(id, source_id, started_at, finished_at, status, cursor_before, cursor_after, fetched, new, errors)`
- `document(id, source_id, url, canonical_url, origin_publisher, title, author, published_at, published_precision, first_seen_at, retrieved_at, language, doc_type, content_hash, minhash bytea, raw_blob_key, text, text_en null, version_no, previous_version_id, fetch_run_id)`: unique `(source_id, canonical_url, content_hash)`. A changed article becomes a new version, never an overwrite.
- `document_embedding(document_id, model, dim, embedding vector)`: the model is recorded so embeddings can be re-indexed after a model change.
- `mention(document_id, entity_id, start, end, surface, method[alias|ner|llm], confidence)`

### Topics
- `topic(id, slug, name, kind[curated|discovered], status[active|proposed|retired], parent_id, taxonomy_version)`
- `topic_term(topic_id, term, lang, weight, is_regex)`
- `document_topic(document_id, topic_id, score, method)` and `event_topic(event_id, topic_id, score)`
- `topic_daily(topic_id, day, event_count, weighted_event_count, independent_sources, baseline_mean, baseline_sd, burst_score)`

### Events and evidence
- `event_type(code, parent_code, name, default_materiality, default_urgency, verification_level)`: loaded from the [event taxonomy](registry/event-taxonomy.md)
- `event(id, event_type, title, summary, status[open|closed|merged], merged_into_id, occurred_at, first_reported_at, last_document_at, centroid vector, independent_source_count, primary_source_present)`
- `event_document(event_id, document_id, role[primary|independent|syndicated_copy|follow_up], similarity, linked_by[rule|minhash|embedding|manual], linked_at)`
- `event_entity(event_id, entity_id, role[subject|counterparty|affected_target|location], method, confidence)`
- `event_merge_log(from_event_id, to_event_id, reason, at)`
- `claim(id, document_id, event_id, subject_entity_id, predicate, object_entity_id, object_text, value numeric, unit, currency, period, as_of, quote, quote_start, quote_end, extractor[rule|llm], llm_call_id, prompt_version, created_at)`
- `fact(id, event_id, statement, predicate, value, unit, period, status[unverified|well_sourced|primary_confirmed|disputed|retracted], status_reason, verified_at, impact_level)`
- `fact_claim(fact_id, claim_id, stance[supports|contradicts])`
- `interpretation(id, event_id, kind[company|industry|macro], body, structured jsonb, cited_fact_ids int[], uncertainty, llm_call_id, prompt_version, superseded_by)`
- `implication(id, interpretation_id, entity_id, security_id null, direction[positive|negative|mixed|unclear], horizon[days|quarter|year_plus], magnitude_bucket, exposure_path int[], confidence, rationale)`

### Scoring, delivery, operations
- `scoring_profile(id, name, version, weights jsonb, gates jsonb, thresholds jsonb, status[draft|shadow|active|retired], created_by, eval_run_id, notes)`
- `event_score(event_id, watchlist_id, profile_id, relevance, materiality, novelty, evidence_quality, source_credibility, urgency, momentum, confirmation, overall, passed_gates, explanation jsonb, computed_at)`: unique `(event_id, watchlist_id, profile_id)`
- `watchlist(id, name, preferences jsonb)`, `watchlist_item(watchlist_id, security_id, weight null, added_at, removed_at)`
- `recipient(id, email, name, status)`, `subscription(id, recipient_id, watchlist_id, schedule, timezone, format, active)`
- `digest(id, subscription_id, period_key, window_start_utc, window_end_utc, profile_id, status, rendered_html, rendered_text, created_at)`: unique `(subscription_id, period_key)`
- `digest_item(digest_id, event_id, section, rank, score_snapshot jsonb, text_snapshot)`: what was actually sent, frozen
- `delivery(digest_id, recipient_id, provider, provider_message_id, status, sent_at)`: unique `(digest_id, recipient_id)`
- `job_run(id, task, idempotency_key unique, status, attempts, payload, started_at, finished_at, error)`
- `llm_call(id, task, provider, model, prompt_template, prompt_version, input_hash, request jsonb, response jsonb, parsed_ok, input_tokens, output_tokens, cost_usd, latency_ms, created_at)`: `input_hash` serves as the cache key
- `feedback(id, event_id, digest_item_id, user, label[useful|irrelevant|duplicate|misinterpreted|missed], note, url, created_at)`
- `gold_event(id, dataset, description, entity_ids, occurred_at, primary_url, materiality[high|medium|low], labelled_by)`
- `eval_run(id, dataset, profile_id, code_version, window_start, window_end, metrics jsonb, created_at)`

## Indexes worth deciding now
- `entity_alias(normalized)` btree, plus a trigram index for fuzzy match.
- `document(first_seen_at)`, `document(published_at)`, `document(content_hash)`.
- `document_embedding` and `event.centroid`: HNSW (pgvector) with cosine distance.
- `event(status, last_document_at)` for finding open events.
- `exposure(target_entity_id) WHERE status='active' AND superseded_at IS NULL` for propagation from a macro target back to companies.
