# 06 Scoring methodology

## Principles
- Eight dimensions, each in [0,1], each computed by its own function, each separately stored and testable.
- **Gates before weights.** An event that fails relevance never ranks, however popular or urgent it is.
- **Absolute thresholds, not top-N.** Quiet days produce short digests. No holding is forced to have coverage.
- Weights, gates and thresholds live in a versioned `scoring_profile`. One profile is `active`, and others can run in `shadow` to compare without affecting delivery.
- Scores are per `(event, watchlist, profile)`. The same event can be critical for one watchlist and irrelevant for another.

## Dimensions

### Portfolio relevance
Exposure propagation through the knowledge graph.

- Path weight = Π of edge weights along the path × the hop decay `0.6^(hops-1)`.
- Edge weight comes from `share` where known (25% of revenue from China gives 0.25). Otherwise it comes from the magnitude bucket (high 0.6, medium 0.3, low 0.1), multiplied by edge confidence.
- An ETF holding edge weight = the holding's fund weight on the event date, from `fund_holding` as of that date.
- Relevance to one watchlist security = max over paths, or a noisy-OR across distinct paths: `1 − Π(1 − w_path)`.
- Relevance to the watchlist = Σ over securities of `position_weight × security_relevance`, capped at 1. Equal weights if none are given.
- The best path is stored in `explanation`. Example (to verify): BCRP rate decision, then Peru (country), then EPU (country exposure 1.0, direct). Second example: Chile copper strike, then copper (commodity, supply shock), then BHP (copper revenue share, sensitivity +1).

### Event materiality
- A prior from the event type (`event_type.default_materiality`): an earnings release is 0.6, a CEO departure 0.7, a routine AGM notice 0.1, a sanctions designation on a counterparty 0.9.
- Multiplied by a magnitude factor where measurable: a % change versus the prior period or guidance, deal size relative to market cap, or a rate move in basis points versus expectations if a consensus source exists. Without a magnitude, the factor is 1.0. Magnitude extraction comes from verified claims only.
- Later: price reaction (abnormal return versus the market index) once price data exists. That is the best empirical materiality signal ([Q4](open-questions.md)).

### Novelty
- `1 − max cosine(event centroid, events for the same subject entities in the prior 30 days)`, but a `follows` event inherits only partial novelty depending on whether it carries new facts (new fact predicates or values).
- Repeat coverage of a known event scores near 0 even if it is newly published.

### Evidence quality
From the statuses of the event's key facts (those used in the headline claim): primary-confirmed 1.0, well-sourced 0.75, unverified with a tier-1/2 source 0.4, unverified otherwise 0.2, disputed 0.

### Source credibility
Max tier weight across the event's non-syndicated sources: tier 1 (primary: exchange, regulator, company, statistics agency) 1.0; tier 2 (major financial press and wires) 0.8; tier 3 (reputable national or trade press) 0.6; tier 4 (aggregators, blogs with track record) 0.3; tier 5 (unknown or social) 0.1. Tiers are curated in the source registry, and every tier change is recorded.

### Urgency
Event-type default (a trading halt, sanctions or a rate decision is high) × time decay `exp(−age_hours / τ)`, with τ set per type (24h for market-moving types, 168h for structural ones). Upcoming scheduled events (an earnings date in 2 days) score urgency from proximity.

### Topic momentum
See [05](05-topic-intelligence.md#how-topics-feed-scoring). Default weight is low.

### Cross-source confirmation
`min(1, log2(1 + independent_sources) / log2(1 + 5))`, plus 0.3 (capped at 1) if a primary source is present.

## Combination (profile v1, a starting point)

```
gates:
  relevance >= 0.10            # must have a meaningful exposure path
  evidence_quality > 0         # no disputed headline facts

priority = 0.30·relevance + 0.25·materiality + 0.12·novelty + 0.10·evidence_quality
         + 0.08·source_credibility + 0.07·urgency + 0.03·momentum + 0.05·confirmation

thresholds:
  headline  >= 0.65
  include   >= 0.40
  watching  : materiality >= 0.7 AND evidence_quality < 0.5   # high impact, not yet verified
```

Why a weighted sum and not something more clever: it is transparent, each contribution can be shown in the explanation, and it is easy to evaluate against alternatives. A learned ranker (pairwise, trained on feedback labels) is a later candidate. It would only replace this sum after it beats the sum on held-out data ([09](09-evaluation.md)).

## Explanations
For every item at or above the include threshold, `explanation` stores:
- each dimension's value and weighted contribution
- the best exposure path with edge evidence links
- the facts that drove materiality and evidence quality
- a one-sentence template rendering, for example: "Ranked high: direct cost exposure (jet fuel), primary-confirmed figure, 3 independent sources, new versus last 30 days."

## Changing weights
Feedback does not change weights automatically. The loop: labels accumulate, a candidate profile is drafted, an offline evaluation runs on the gold set and feedback set, the candidate runs in shadow for at least one week, then an admin activates it. The `eval_run` is linked from the profile. See [ADR-0009](decisions/0009-no-automatic-weight-changes.md).
