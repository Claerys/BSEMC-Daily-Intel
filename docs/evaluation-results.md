# Evaluation results: first self-evaluation (2026-11-29)

**Read this first.** Every label here was written by Claude (`labelled_by: claude-provisional`), not by the club. Treat the numbers as a first calibration and a test of the evaluation machinery, not as a verdict. Re-label `data/eval/labels-nov2026.yaml` and `data/eval/gold-nov2026.yaml` before tuning anything on them (ADR-0009).

## Setup

| Briefing | Window (UTC) | Role | Notes |
|---|---|---|---|
| D | 28 Nov 11:42 to 29 Nov 11:42 | development (tuning) | live ingestion |
| A | 10 to 12 Nov | held-out test | backfill, low fidelity |
| B | 12 to 14 Nov | held-out test | backfill, low fidelity |
| C | 24 to 27 Nov | held-out test | backfill, low fidelity |

- **Engine:** scoring profile v3, local Qwen3 8B (reasoning off) for claims and interpretations, bge-m3 embeddings. All free.
- **Gold set:** 12 events in A, B and C, compiled from SEC EDGAR filings and an independent SearXNG sweep (queries different from the pipeline's). 10 are high or medium materiality.
- **Labels:** each digest item is useful, irrelevant, duplicate or misinterpreted.
- **Baseline B0:** what a plain news aggregator does. The 10 latest headlines naming a holding, deduplicated only by URL, with no events, evidence, exposure paths or materiality. I labelled them the same way.
- **Backfill fidelity:** for backfilled windows first_seen = published, so the replay can't see when a story first became visible (docs/09).

## Run 1: held out (profile v3 as tuned on D, before seeing A, B or C)

| Briefing | P@5 | Precision (15 items) | Duplicate rate | Gold recall (high + medium) | Gold event formed anywhere |
|---|---|---|---|---|---|
| A | 0.80 | 0.47 | 0.20 | 4 / 5 | 4 / 5 |
| B | 0.40 | 0.33 | 0.40 | 2 / 4 | 4 / 4 |
| C | 0.80 | 0.60 | 0.00 | 1 / 1 | 1 / 1 |
| D (dev) | 0.80 | 0.67 | 0.13 | no gold | no gold |
| **A + B + C** | **0.67** | **0.47** | **0.20** | **7 / 10** | **9 / 10** |

**B0, same windows (top 10, same labelling):** about 0.30 useful on A, B and C (9 of 30) and 0.40 on D. It caught 4 of the 10 gold events. Its failures are the ones the engine is designed against: four copies of the BHP CFO story, share-price chatter ("BHP shares back at A$60", "Should I buy BHP shares?"), options-flow pieces, and nothing on macro (it missed the Bank of Korea hike, which the engine caught from the BOK's own feed).

**Hard checks that held on every briefing:**
- Links from the store: 1.0. Every link in every digest resolves to a stored document; no model-supplied URL can appear.
- Unsupported numbers: 0. Interpretations that cite unknown facts or add numbers not found in the facts are rejected and replaced by a template.
- Quote anchoring: across the four run-1 briefings the local LLM proposed 91 claims from primary documents and code rejected 20 whose quote was not in the source text (22%; 15 of 38 on the live day, 5 of 53 on the replays). An 8B model paraphrases often, so the guard is doing real work.

## What went wrong (run 1)

1. **Fragmentation is the main problem.** One story became several events: the Jensen Huang resignation split into six (one with 21 independent sources), and the BHP CFO change appeared three times in B (the 6-K filing and two news clusters). Duplicates also crowded out two real gold events in B (BHP's iron ore overhaul, Samsung's HBM packaging plant): both formed events but were trimmed.
2. **Repeats across windows.** B re-listed A's stories, because preview digests don't suppress what an earlier digest covered and old events with fresh coverage counted as new.
3. **Two misinterpretations in 60 items.**
   - TSMC's revenue 6-K and its data-leak 6-K merged on shared filing boilerplate, so the text and the link disagreed.
   - The model wrote that the BOK hiked "by 3.25%" (it raised the rate by 25 bps to 3.25%). The number check passed, because 3.25 is in the facts.
4. **Low-value company PR got in:** community investment, a foundation grant, a coach award, recruitment notices. Event typing had no class for them.
5. **One gold miss was never ingested** (Morgan Stanley cutting its Samsung and SK hynix targets). Google News query coverage for analyst actions is thin.

## Fixes applied after run 1

These were made after seeing A, B and C, so run 2 is **tuned, not held out**:
- Events first reported more than 12 h before the window re-enter only when a primary source arrives (an update).
- Filings join another filing's event only at cosine 0.92 or above.
- Story threads: items sharing a non-holding company or theme (Nvidia, export controls) become one item, and a holding's items of the same event type are grouped.
- New event type `co.pr.community` (materiality 0.1).
- The interpretation prompt now distinguishes a change ("by 25 bps") from a level ("to 3.25%").

## Run 2: after fixes (tuned, not held out)

All events re-clustered from scratch, then the same four windows rebuilt (digests 9 to 12) and labelled the same way.

| Briefing | P@5 | Precision | Duplicate rate | Gold recall (high + medium) |
|---|---|---|---|---|
| A | 0.60 | 0.47 | 0.20 | 4 / 5 |
| B | 0.00 | 0.33 | 0.33 | 3 / 4 |
| C | 1.00 | 0.67 | 0.07 | 1 / 1 |
| D (dev) | 0.80 | 0.67 | 0.08 | no gold |
| **A + B + C** | **0.53** | **0.49** | **0.20** | **8 / 10** |

**Reading it honestly:**
- **Recall improved.** Threads now carry the Huang resignation, Samsung–Modine and BHP's iron ore overhaul as single items with the rest listed under them.
- **Precision barely moved.** Fewer duplicates, but different noise got in.
- **B's top 5 are all repeats or noise.** 4 of its 5 duplicates repeat stories already in A (the CFO 6-K and TSMC's AI investment re-entered as "primary updates"). Scheduled digests suppress events that an earlier digest included; preview replays are scored in isolation, so this replay penalises B more than live operation would. Excluding those cross-window repeats, B's precision is 5 / 11 = 0.45. A fair replay should chain windows; that is the next harness fix.
- **Still missed:** Morgan Stanley's Samsung target cut (never ingested), and Samsung's HBM packaging plant in B (formed, not selected).
- **New finding:** Vietnamese headlines are typed before the LLM translates them, so English-only patterns miss Vietnamese PR ("tuyển dụng", recruiting). The taxonomy needs Vietnamese and Korean terms, or typing should run on translated titles.

## Overall verdict (provisional)

- Against a plain aggregator on the same windows, the engine roughly doubles the share of useful items in its top 5 (0.53 to 0.67 depending on run, against about 0.3), and finds 8 of 10 gold events (B0: 4 of 10).
- It catches macro events an aggregator never sees (the BOK hike from the BOK's own feed), and it never produced an unsupported link or number.
- **It is not yet good enough to send unreviewed.** About half of each 15-item digest is useful. The rest is low-value company news, story fragments and repeats, which is why the human approval step exists.
- The largest remaining gains are in event consolidation and in typing non-English and PR items, not in scoring weights.

## Next steps for the club

1. Re-label the 60 items and 12 gold events (2 people, about an hour), then re-run `bsemc eval nov2026 <ids> --baseline`.
2. Add gold events for Exxaro, Vietnam Airlines, Dr Reddy's and EPU: those holdings have the least coverage, and recall there is unknown.
3. Add a fresh held-out week before changing profile weights again.
