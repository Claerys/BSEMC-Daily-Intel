# Open questions

Each question needs an owner and a date. Answers become ADRs or updates to the relevant design page.

## Answered (2026-11-29)
- **Q1** No prior codebase. Reviewed for ideas: BSEMC-PM-AI-Project01, dailyainews, FlatJai ([assessment](00-assessment.md#1-repository-state-and-prior-work-reviewed-2026-11-29)).
- **Q2** Internal team, plus personal use as a learning club. A human signs off before anything goes out under BSEMC's name.
- **Q3** Free sources only, with heavy use of search driven by code and tools ([ADR-0011](decisions/0011-free-sources-and-search-discovery.md)).
- **Q10** Two club members label the gold set.

## Still open

| # | Question | Why it matters | Blocks | Default if unanswered |
|---|---|---|---|---|
| Q4 | Prices: are free daily closes (yfinance or Stooq) good enough, or is FactSet export available to us? | Price reaction is the best materiality signal and needed for evaluation | Performance report, materiality v2 | Free daily closes |
| Q5 | Embedding model: hosted API or local multilingual model? | Clustering quality on Vietnamese, Korean and Chinese; cost | P4 | Measure 2 candidates on a labelled set |
| Q6 | Do watchlists carry position weights? | Relevance aggregation | P6 | Equal weight |
| Q7 | Email provider and sending domain? Expected recipient count? | Deliverability, SPF/DKIM setup | P7 | Transactional provider with a free tier |
| Q8 | First LLM provider? Any provider ruled out for data-residency or policy reasons? Monthly LLM budget? | Adapter priority, budgets | P5 | One hosted provider, plus an OpenAI-compatible local option |
| Q9 | Hosting target and monthly infra budget? | Compose on one VM vs a managed Postgres | P0 deploy | Single VM, managed Postgres optional |
| Q11 | Does BSEMC have its own definition of "material" (an existing methodology or checklist)? | Event-type priors and the gold-set labelling guide | P6, P8 | Draft guide in the event taxonomy |
| Q12 | What is the opportunity universe for the 10%: EM indices, sectors, a screen? | Discovery scope | P10 | Entities one hop from holdings plus emerging topics |
| Q13 | Digest cadence: daily, weekly, both? Also urgent alerts? | Scheduling and period logic | P7 | Daily + weekly; no alerts |
| Q14 | Should the knowledge vault be a separate repository (shared with non-engineers in Obsidian)? | Repository layout | none | Same repo under `docs/` |
| Q15 | Which digest languages? | Prompt templates, rendering | P7 | English |
