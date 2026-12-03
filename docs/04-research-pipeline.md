# 04 Research pipeline specification

Initial thresholds below are starting values to be calibrated in the evaluation phase, not settled choices.

## 1. Source ingestion

**Three ingestion modes**, all driven by data in the [source registry](registry/source-registry.md):

1. **Entity-driven:** for each monitored issuer, pull its primary disclosure feeds (exchange announcements, regulator filings, IR press releases) and run news queries built from its aliases.
2. **Theme-driven:** central banks, statistics agencies, commodity reports, sanctions lists, trade ministries, filtered by countries and commodities that appear as exposure targets of anything on any watchlist.
3. **Discovery:** a sampled broad emerging-market news stream (for example GDELT filtered by EM countries and the economic taxonomy). It feeds topic statistics and opportunity discovery.

**Fetcher contract**

```python
class Fetcher(Protocol):
    def fetch(self, source: Source, cursor: Cursor | None) -> Iterator[RawItem]: ...
    # RawItem: url, raw bytes, content type, publisher-claimed timestamps, http headers
```

- Each fetcher persists a cursor (last seen ID, timestamp or ETag) in `fetch_run`. A rerun with the same cursor is harmless because writes are upserts.
- Politeness is configured per source: rate limit, user agent, and respect for robots.txt and terms. A source whose terms forbid automated access is `access=manual` or `licensed` and is not scraped.
- Raw bytes go to the blob store keyed by `sha256`. Postgres stores only the key.
- Fetch health is tracked per source (success rate, latency, new items per day). A source that drops to zero new items for longer than its expected cadence raises an alert, because silent source death is the most common ingestion failure.

## 2. Normalization and metadata
- Text extraction: trafilatura for HTML, pdfplumber or pypdf for PDFs, structured parsers for API JSON and XBRL where available.
- Canonical URL: strip tracking parameters, follow `rel=canonical`.
- Language detection: fastText lid or lingua.
- **Timestamps:** keep the publisher-claimed `published_at` with its precision (date only vs minute), plus our own `first_seen_at` and `retrieved_at`. Convert all to UTC with the source's local timezone as fallback. If `published_at` is later than `first_seen_at` by more than a tolerance, flag the document (wrong clock or time zone). If it is much earlier, flag it as possibly back-dated or archive content.
- `origin_publisher`: detect wire origin ("(Reuters) -", "Bloomberg", "PTI", "Yonhap", "VNA", "Bernama", "AP", "AFP") through bylines and dateline patterns. This is used for source independence.
- Versioning: the same canonical URL with a new content hash creates a new version linked to the previous one.
- Translation: not at ingestion. `text_en` is filled lazily, only for documents attached to gated events. The original text stays authoritative for quote matching.

## 3. Entity and instrument resolution

**Instrument resolution (admin input path):** the input is a free-text ticker plus an optional exchange. The system queries the internal `security` table, then OpenFIGI (which maps ticker plus exchange code to FIGI, with ISIN where available), then returns candidates. The admin must confirm when more than one candidate exists. Stored as `(mic, local_code)` plus identifiers.

Real ambiguity in the seed set (to verify):
- `HVN` is Vietnam Airlines on HOSE, and also Harvey Norman on ASX.
- `BHP` is listed on ASX (primary), LSE and NYSE (ADR). On JSE it trades under a different code.
- `2330` and `005930` are numeric codes that are only meaningful with their exchange (TWSE and KRX).
- `500124` is Dr Reddy's BSE scrip code. On NSE it is `DRREDDY`, and on NYSE the ADR is `RDY`.

**Entity resolution (document path):**
1. **Alias match:** an Aho-Corasick automaton over normalized aliases (all scripts: 삼성전자, 台積電, Vietnam Airlines and its Vietnamese name). Fast and deterministic.
2. **NER:** spaCy multilingual or a transformer NER model finds organisation and location spans the alias list does not cover. Unmatched organisations are logged as alias candidates for review.
3. **Disambiguation:** a score per candidate from these features:
   - context agreement (country, industry words, exchange names near the mention)
   - co-mentions of related entities
   - the source's country
   - whether the alias is flagged ambiguous (`Samsung` could be Samsung Electronics, Samsung SDI, Samsung C&T or the group)
   - ticker mentions need an exchange or price context nearby
   
   Above 0.85 the match is accepted. Between 0.5 and 0.85 the match is accepted with low confidence, and only if the document reaches a gated event is an LLM asked, from a fixed candidate list, with the answer cached. Below 0.5 it is dropped.
4. **Group vs operating company:** "Samsung" defaults to the group entity, not Samsung Electronics. The relevance of a group to Samsung Electronics then flows through the `subsidiary_of` relationship with a lower weight. This prevents false positives.

## 4. Topic and keyword identification
See [05 Topic intelligence](05-topic-intelligence.md). At this stage: taxonomy term matching, keyphrase extraction (YAKE, fast and language-light), and the document embedding.

## 5. Event detection
- Each document gets candidate event types from the [event taxonomy](registry/event-taxonomy.md):
  - **Rules first:** filing-type metadata (a Form 6-K, a DART report type and BSE announcement categories are structured, high-precision signals) plus keyword patterns per event type.
  - **Then a classifier:** a small supervised model (logistic regression on embeddings) trained on labelled examples once we have about 50 per type. Until then, an LLM classifies, on gated candidates only, using a fixed label set.
- A document can carry more than one event type (an earnings release with a CEO change).
- Documents with no event type, such as commentary, opinion and market wraps, are kept as **context documents**. They feed topics but do not create events.

## 6. Duplicate detection and event clustering

Two separate problems, solved in two steps.

**6a. Syndication and near-duplicate collapse.** MinHash over word 5-shingles. Jaccard of 0.8 or more means the same text: the document is linked to the earliest copy as `syndicated_copy`. Copies add no independent confirmation. Cost: microseconds per document with LSH banding.

**6b. Same-event linking (different text, same happening).** Incremental and online.
- **Blocking:** candidate open events share at least one subject entity (or one target entity for macro), have a compatible event type (same type or parent), and have `last_document_at` within 72h (7 days for slow-moving types such as litigation).
- **Similarity:**

  `sim = 0.45·cos(doc, event centroid) + 0.25·entity Jaccard + 0.20·figure match + 0.10·time proximity`

  "Figure match" checks whether the same normalized numbers appear (revenue NT$X billion, rate 25bp).
- Above 0.72 the document joins the event. Between 0.55 and 0.72 it joins with a `needs_review` flag (sampled into the evaluation set). Below 0.55 it starts a new event.
- **Merging:** when two open events cross the threshold with each other, they merge into the older one. The move is recorded in `event_merge_log`. Merges are reversible.
- **Follow-ups:** a document about the same subject that adds a new development (guidance cut two days after earnings) becomes a new event with a `follows` relationship to the earlier one. Novelty scoring uses this link.
- `independent_source_count` = distinct `origin_publisher` values after syndication collapse, and `primary_source_present` is a separate boolean. These numbers, not article counts, feed confirmation scoring.

**Metrics** (see [09](09-evaluation.md)): duplicate-event rate (two events that should be one) and over-merge rate (one event that should be two), measured on a labelled sample of pairs every week.

## 7. Relevance gate
An event passes the gate for a watchlist when either condition holds:
- an exposure path of length 3 or less exists from any event entity to any watchlist security, with path weight of at least 0.05 (see [06](06-scoring.md#portfolio-relevance))
- the event's macro target (a country, currency or commodity) is in the watchlist's macro scope, or the event matches a subscribed theme

Events that pass no gate stay in topic statistics only. This is the main control on LLM cost.

## 8 to 10. Claims, verification, analysis, impact
- Claims and verification: [07 Evidence verification](07-evidence-verification.md).
- Analysis runs once per event and analysis kind, and re-runs only when the fact set changes (a hash of fact IDs and statuses). The prompt receives the facts with IDs, the entity profiles, and the relevant exposure paths. It returns structured output: an interpretation, cited fact IDs, uncertainty, and implications per affected entity.
- Portfolio impact: exposure propagation (deterministic) supplies the *paths*; the LLM supplies direction and rationale *given* a path. Deterministic code checks the answer: a positive sensitivity, a price rise and a "negative" output conflict, and the conflict is flagged for review.

## 11 to 12. Scoring and digest
See [06 Scoring](06-scoring.md) and [research methodology](research-methodology.md).

## Scheduling and idempotency
- The period key for a subscription is computed from its schedule in its timezone. For example, `daily-2026-12-01` for a daily 07:30 Europe/Rome (Milan) subscription; that digest covers the 24 hours before its send time. A day whose send time passes while the worker is down is not rebuilt later, because its news is stale by then. Overview lists missed days from the last week instead (changed 2026-12-03; the first design chained windows to cover the gap).
- The digest assembly task is idempotent on `(subscription_id, period_key)`. If a digest exists in status `sent`, the task returns. If it exists in `assembled`, the task resumes sending.
- Event processing tasks are keyed by `(event_id, stage, input_fingerprint)`. Reprocessing with the same inputs is a no-op. Changed inputs produce a new version, and the old one is kept.
