# 05 Topic intelligence

## Purpose
Topic intelligence answers "what is gaining attention that we might be missing?". It feeds two things: the **momentum** scoring dimension and **opportunity discovery** (the 10% allocation). It never decides on its own that something is relevant to a portfolio.

## Layers

| Layer | Method | Output | Deterministic? |
|---|---|---|---|
| Curated taxonomy | Hand-maintained topics with multilingual terms and regexes ([topic taxonomy](registry/topic-taxonomy.md)) | `document_topic` with method `taxonomy` | yes |
| Entity-derived topics | Entity kinds map to topics (a commodity entity maps to a commodity topic) | `document_topic` with method `entity` | yes |
| Keyphrases | YAKE per document; TF-IDF over a rolling 30-day corpus for distinctive terms | candidate terms | yes |
| Semantic | Document embedding; nearest curated-topic centroid | `document_topic` with method `embedding` and a score | yes, for a fixed model |
| Clustering | HDBSCAN over **event** centroids (not documents) in a rolling 14-day window; c-TF-IDF labels per cluster | discovered clusters | yes, for a fixed seed |
| Emerging-topic proposals | Clusters that match no curated topic and pass growth tests | `topic(kind=discovered, status=proposed)` | yes |
| Labeling | LLM writes a human-readable name and description for proposed clusters only | proposed name | no (logged, cached) |

## The counting unit
Raw article counts are banned as a signal. For each topic and day:

- `event_count`: distinct events tagged with the topic (syndicated copies collapse into one event).
- `weighted_event_count`: Σ over events of `log2(1 + independent_sources)`, multiplied by a tier weight for the best source. Ten outlets rewriting one wire story count once, with a small bonus for independent pickup.
- `independent_sources`: distinct origin publishers across the topic's events that day.

## Burst and acceleration

For topic *t* on day *d*, with baseline window *B* = days *d*-90 to *d*-8 (excluding the last week so a building trend doesn't raise its own baseline):

- **Surprise:** model `weighted_event_count` as Poisson with rate λ = mean over *B*, using a negative binomial if the variance is more than 1.5 times the mean. The burst score is `-log10(P(X ≥ observed))`, capped at 10.
- **Acceleration:** slope of a 7-day exponentially weighted moving average, divided by the baseline SD.
- **Breadth guard:** a burst counts only if `independent_sources ≥ 3` and at least 2 countries of origin. This blocks one outlet's campaign or one press release echoing through syndication.
- **Day-of-week and holidays:** baselines are per weekday where data allows. Market holidays in the topic's main country are marked so a post-holiday catch-up is not flagged as a burst.

Kleinberg's burst automaton is a later option if the simple surprise score proves noisy. It is not built until the evaluation shows a need.

## Emerging-topic discovery
A discovered cluster becomes a **proposed topic** when all of these hold:
- it persists across at least 3 consecutive daily clusterings (stable by Jaccard of member events ≥ 0.5)
- it has at least 5 independent sources and at least 8 events
- its centroid is more than 0.35 cosine distance from every curated topic
- its growth is positive over 7 days

An admin approves it (it joins the curated taxonomy and gets terms) or rejects it (it is suppressed). Nothing joins the taxonomy automatically.

## How topics feed scoring
- `momentum(event)` = max burst score among the event's topics, scaled to [0,1], with zero weight unless the breadth guard passes.
- Momentum has a low default weight and **cannot carry an event past the relevance gate by itself**. It can only reorder items that are already relevant, or surface items in the opportunities section.

## Open design choice
The embedding model is the biggest variable. A multilingual model avoids translating before embedding, but quality on Vietnamese and Korean financial text has to be measured. Options are a hosted embedding API or a local multilingual model. This is decided in Phase 4 using a small labelled same-event test set ([Q5](open-questions.md)).
