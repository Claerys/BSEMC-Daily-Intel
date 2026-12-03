# 01 Product requirements

## Purpose
Find the developments investors in monitored holdings actually need to know about, explain why they matter, and deliver concise, evidence-backed intelligence by email on a schedule.

## Users
- **Administrator / analyst:** manages watchlists, recipients, schedules and preferences; triggers runs; inspects findings and evidence; labels findings.
- **Recipient:** receives digests by email. Has no login in the first scope.

## Functional requirements

### Admin (thin UI; an API-first design means everything is also scriptable)
- FR1 Add or remove securities on a watchlist. A security is identified by exchange (MIC) plus local code, with ISIN and FIGI where available. Free-text tickers are resolved to a confirmed instrument before saving.
- FR2 Manage recipients and subscriptions: watchlist, schedule (cron-like), timezone, digest format.
- FR3 Research preferences per watchlist: attention allocation, minimum score thresholds, topics to include or exclude, maximum digest length.
- FR4 Trigger a manual run (ingest now, then assemble a preview digest without sending, or send).
- FR5 Inspect runs: job status, per-source fetch health, documents in, events formed, LLM cost, errors.
- FR6 Inspect a finding: event, documents, claims, facts and verification status, interpretation, score breakdown, exposure path.
- FR7 Label findings: useful, irrelevant, duplicate, misinterpreted. Report a missed event (with URL).
- FR8 Review the knowledge model: approve or reject proposed relationships and emerging topics.

### Research engine
- FR9 Collect from registered sources with full provenance (URL, publisher, published, first-seen and retrieved times, content hash).
- FR10 Resolve entities and instruments without assuming tickers are globally unique.
- FR11 Detect events, consolidate duplicate and syndicated coverage, and track source independence.
- FR12 Link macro, industry and company events to holdings through direct and indirect exposures, including ETF look-through.
- FR13 Score with separate, explainable dimensions; rank with a versioned profile.
- FR14 Verify claims; label each statement as confirmed, well-sourced, unverified, or disputed.
- FR15 Produce company, industry and macro analysis that cites facts by ID.
- FR16 Assemble and send digests idempotently; never send the same period twice.
- FR17 Evaluate: offline metrics, historical replay without look-ahead, and feedback-driven evaluation sets.

## Non-functional requirements
- NFR1 Every digest statement is traceable to stored evidence. Generated links, dates or figures are never shown.
- NFR2 Jobs are idempotent and safe to retry. Each job has a natural idempotency key.
- NFR3 Full audit: fetch runs, LLM calls (prompt version, model, tokens, cost), score profile used, and digest contents as sent.
- NFR4 Scheduling is timezone-aware and correct across DST.
- NFR5 There are no hardcoded LLM providers. Model choice is configuration per task.
- NFR6 Secrets come from the environment or a secret manager only.
- NFR7 Demonstrations use real, traceable data, or are clearly labelled synthetic.

## Out of scope (first release)
Recipient-facing app, trading signals or recommendations, real-time alerts (the design allows them later as an "urgent" digest type), multi-tenancy, mobile.

## Digest shape (initial)
1. Headline: up to 5 items above the high-priority threshold, or "Quiet period: nothing material" if there are none.
2. Holdings: grouped by holding, only holdings with material items.
3. Macro and emerging markets.
4. Opportunities and emerging themes (optional section).
5. Watching: unverified but potentially high-impact items, clearly labelled.

Each item shows: a one-line what-happened statement, a "why it matters for [holding]" line with the exposure path, a verification badge, 1 to 3 source links (primary first), and the publication time.
