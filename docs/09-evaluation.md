# 09 Evaluation methodology

Evaluation is a module with its own tables, CLI and CI job, not a notebook.

## Datasets

1. **Gold material events (recall set).** For each seed holding and a fixed historical window (proposal: 2026-06-01 to 2026-08-31), analysts list the material events. Each entry has a description, entities, occurrence time, a primary URL and a materiality label.
   - Primary disclosure feeds make this tractable: the full announcement list for each company in the window is the candidate set, and the analyst marks which are material.
   - Macro events: central bank decisions, major data releases and sanctions in the window for the relevant countries.
   - Size target: about 150 to 300 events. That is roughly 2 to 3 analyst-days ([Q10](open-questions.md)).
2. **Duplicate pairs set.** Sampled document pairs labelled same-event or different-event, including all `needs_review` links. It measures clustering both ways.
3. **Claim set.** Sampled claims labelled supported or unsupported by their document (does the quote say this, with this value?).
4. **Feedback set.** Admin labels from production (useful, irrelevant, duplicate, misinterpreted, missed). Biased toward what was shown, so it is used for precision and never alone for recall.

## Metrics

| Metric | Definition | Initial target (to calibrate) |
|---|---|---|
| Precision@K | Share of a digest's top K items labelled useful (K = 5 and 10) | ≥ 0.7 at K=5 |
| Recall of material events | Share of gold events (materiality high or medium) that appear in the digest for that period at or above the include threshold | ≥ 0.85 high, ≥ 0.6 medium |
| Time to inclusion | Delay from the gold event's primary publication to its first digest | median within 1 digest period |
| Duplicate-event rate | Gold same-event pairs split into separate events | ≤ 5% |
| Over-merge rate | Gold different-event pairs merged | ≤ 2% |
| Evidence support rate | Share of sampled displayed facts whose claims are supported by their quoted document | ≥ 0.98 |
| Unsupported figure rate | Displayed numbers not traceable to a fact | 0, enforced by the renderer and tested |
| Source coverage | Per holding: share of gold events whose primary source we ingested at all | tracked; it drives the data budget |
| Ranking consistency | Kendall tau of item order between two runs with identical input (determinism), and between adjacent profile versions (stability) | 1.0 with identical input |
| False-positive rate | Share of included items labelled irrelevant | ≤ 0.2 |
| Missed material developments | Count of `missed` feedback reports plus gold events not included | reviewed every week |
| Cost per useful finding | LLM and data cost in the window ÷ items labelled useful | tracked |

Recall is evaluated separately by attention bucket (holdings, macro, opportunities), so a good holdings score can't hide a weak macro score.

## Historical replay (backtesting)
- **Clock:** the replay processes documents in `first_seen_at` order. A document is visible at time *t* only if `first_seen_at ≤ t`. For historical documents ingested later (backfill), `first_seen_at` is unknown, so `published_at` is used and the run is labelled `backfill_fidelity=low`, because back-dated and edited articles leak.
- **Knowledge as of t:** exposure, relationship and fund-holding queries take `as_of=t` for valid time and `known_at=t` for recorded time. A curated edge recorded in December cannot influence a replay of July unless the run explicitly allows `known_at=now` (labelled as such).
- **Document versions:** the version visible at *t* is used, never a later edit.
- **LLM determinism:** cached responses by input hash. A replay with a new model or prompt version is a new eval run, compared against the old.
- **Output:** a simulated digest per period per watchlist, stored in eval tables and never sent, scored against the gold set.

## Process
- CI runs a small frozen evaluation (around 30 events, cached LLM responses) on every change to `events`, `evidence` or `scoring`, and fails if metrics regress past tolerance.
- Each week a full evaluation runs on the gold and feedback sets and reports in the admin UI.
- Scoring profiles are activated only with a linked `eval_run` that is at least as good on recall and Precision@5 ([ADR-0009](decisions/0009-no-automatic-weight-changes.md)).
