# Build log

## 2026-11-29
- Design vault written (`docs/`): assessment, architecture, data model, pipeline, topics, scoring, verification, LLM strategy, evaluation, plan, registries, ADR-0001 to 0010 (proposed).
- Answers: no prior codebase; internal club use; free sources only; Two club members label the gold set. ADR-0011 (free sources and search-driven discovery) accepted.
- Reviewed BSEMC-PM-AI-Project01, dailyainews and FlatJai. Adopted: source roles, Google News RSS discovery, polite fetcher, typed LLM calls, SearXNG, FlatJai's eval method. Club rules adopted: human sign-off, no committed positions.
- Phase 0 done: uv project, settings, structlog, error hierarchy, sync SQLAlchemy, Alembic baseline (vector, pg_trgm, job_run), idempotent job claims, FastAPI /health and /ready, Celery with one-minute tick, Docker Compose, Makefile, CI.
- Verified: 11 tests pass on real Postgres, including 16 concurrent claimers on one key with exactly one winner. In Compose, a task enqueued 3 times ran once (2 skipped). Beat tick reaches the worker. `/ready` reports Postgres and Redis.
- Found: SearXNG's Brave engine returned scheme-less redirect links for 20 of 26 results; disabled. Google CSE and Yahoo remain (27 clean results for "TSMC monthly revenue", first hit investor.tsmc.com).
- Found: Celery re-logged structlog output as WARNING; fixed with `worker_redirect_stdouts=False`.

## 2026-11-29 (later): end-to-end engine
- Built: knowledge model and registry sync (80 entities, 252 aliases, 74 seed exposures), free-source ingestion (Google News RSS, SEC EDGAR, Fed/RBI/RBA/BOK RSS), entity matching, event clustering with bge-m3, quote-anchored evidence, exposure-path implications, scoring profiles v1 to v3, digest assembly with story threads, approve-then-send delivery, prices, admin API, Celery scheduling, Next.js admin, evaluation module. 34 tests pass.
- Calibration (development day = live 2026-11-29): v1 let 288 of 391 events through; v3 lets 20 through. Clustering join threshold 0.75, set from measured TSMC headline pairs.
- Anti-fabrication check, measured live: the local LLM proposed 38 claims and code rejected 15 whose quotes were not in the source.
- Provisional self-label of digest 3 (before fixes): about 7 of 15 useful. Digest 5 after fixes is better but has not been labelled formally yet.
- Evaluation done (docs/evaluation-results.md): four briefings (live day for tuning, three backfilled windows held out), 12-event gold set, 117 provisional labels, naive-aggregator baseline.
  - Run 1, held out: P@5 0.67, precision 0.47, gold recall 7/10.
  - Run 2, after fixes and no longer held out: precision 0.49, recall 8/10.
  - Baseline: about 0.3 useful, recall 4/10.
- Bugs found by evaluation:
  - CLI labels were keyed by URL only, so later digests' labels overwrote earlier ones.
  - Two same-day TSMC 6-Ks merged on boilerplate.
  - The LLM wrote "hiked by 3.25%" for a 25 bp hike to 3.25%.
  - Cross-window repeats.
- Next: chain replay windows in the harness, Vietnamese/Korean taxonomy terms, club re-labelling, more gold events for Exxaro, Vietnam Airlines, Dr Reddy's and EPU.

## 2026-12-03: admin sign-in
- One admin username and password (`bsemc admin-user`). Only a scrypt hash and a random session secret are stored in backend/.env. Every `/api` route needs a signed HttpOnly session cookie (HMAC-SHA256, 7 days); `/health` and `/ready` stay open. With no admin configured, the API answers 503 and lets nothing through.
- The admin UI now proxies `/api` to FastAPI, so the cookie is first-party. Next middleware redirects to `/login` when there is no cookie, and the API still checks the signature. Five failed attempts lock an IP for 15 minutes (in memory, one API process).
- Verified live with a throwaway user on separate ports: no cookie gives a 307 to /login and a 401 from the API; a wrong password gives a 401; signing in returns you to the page you came from; the email iframe loads with the cookie. 41 tests pass.

## 2026-12-03: admin clarity pass
- Briefings get readable titles ("Mon 30 Nov 2026", "Manual run · …", "Replay D (v2) · …") from `delivery/naming.py`; period keys stay as idempotency keys. Test runs (previews, manual runs, replays) are hidden behind a "Show test runs" switch. New subjects read "BSEMC daily briefing · Mon 30 Nov 2026: 13 items".
- Briefings left unsent 36 hours after their window are marked `expired` by the scheduler tick (`bsemc expire` by hand). Expired briefings no longer count for repeat suppression, since nobody read them. Locally, two expired: #13 (an empty quiet day) and #15.
- Short names: an optional `short` per entity in knowledge.yaml (TSMC, Peru ETF (EPU) …), else the legal suffix is dropped. They're used in write-ups, holder lists and impact paths. The interpretation prompt no longer adds "reportedly", since the verification badge already says it.
- Feed-truncated headlines ("…: What we kno") are cut back to the last clause break for event titles and fact statements. Verbatim quotes stay verbatim.
- Admin: the display name is asked once and shown in the header, replacing three name inputs. Delivery mode is a two-option control with an inline confirmation for full auto. Overview gained a setup checklist, the next scheduled briefing, run progress and readable job names, with failures older than a day hidden. Hover hints were added on stats, scores, tags and dimensions. On the event page, syndicated copies are folded and facts are numbered. Watchlist has an exchange dropdown with names, a role choice and a two-click remove. Recipients has a timezone dropdown and a placeholder tag. The Next dev badge is off.
- Verified: 44 tests pass; no horizontal scroll on any page at 1400px or 390px; no console errors.

## 2026-12-03: refinements from the clarity pass
- Fix: labels looked lost after a reload because the briefing page never loaded saved labels. The briefing API now returns each item's latest label and who made it. Test added.
- Feed-truncated headlines are quoted up to their last clean break. The quote is still a verbatim prefix of the stored title, so the quote check holds. 468 stored headline quotes trimmed.
- Write-ups only see exposure links of strength 0.15 or more (`MIN_LINK`), the same bar as the holder list. Item 1 of #15 had named the Peru ETF and Exxaro through a 0.08 path. Applies to newly built briefings.
- Score explanations in plain words, e.g. "Linked to Samsung Electronics (path strength 0.95)" and "Technology news starts at 0.4; +0.2 for coverage by 41 independent sources". Older stored ones are reworded by the API. Event type labels moved to `events/taxonomy.py`.
- Publisher names in other scripts show the web address instead, in the admin and the email. Event tags use short names. Times use one 24-hour format. Hover hints respond to taps on touch screens. The About modal explains briefing statuses, test runs and the name prompt.
- The sign-in lockout counts failures in Redis, shared across processes and surviving restarts, with an in-memory fallback if Redis is down.
- Tests added for briefing expiry and the setup checklist. 46 pass.
- Checked: the RBA media-release feed only ever holds its latest release, so 1 document a week is expected, not a broken source.

## 2026-12-03: the club's full scope
Measured against BSEMC-PM-AI-Project01's README, every scope item now has a working feature (ADR-0013).
- 2.2: performance against EEM (1D, 7D, MTD, YTD) per holding and for the portfolio, with equal weights unless private weights exist.
  - Dr. Reddy's had no prices: Yahoo has nothing for 500124.BO. The fetcher now falls back to a same-currency sibling listing (DRREDDY.NS).
  - TSMC's 1 Dec close repeats 30 Nov's exactly, a free-data artefact. Holdings whose last close lags are flagged.
- 2.3: a checked portfolio note on every briefing. The first live note was valid on numbers, but said news "contributed to the performance", so the prompt now forbids attributing price moves to news.
- 3.1: the monthly report, built from the month's daily items with each event once at its best score. Monthly subscriptions, a 7-day expiry, and a plain-text channel post for any briefing.
- 1.3: 11 EM central banks through Google News `site:` searches of their official domains. A test run brought in 24 releases, tagged as each bank's own statements. Most of these banks publish no RSS feed.
- 1.2: a timeline page per company, with a price chart marking events that made a briefing.
- 3.2: the EM universe.
  - 2,748 members from State Street's public SPEM holdings file (S&P Emerging BMI), plus Korea's 30 largest listings by hand. The iShares file is blocked to automated clients.
  - 406 of 430 checked names got a confirmed Yahoo symbol. India's Bloomberg-style codes resolve by name search (HDFCB to HDFCBANK.NS); the UAE listings are still missing.
  - Dividend yield first read 69% for ICICI, because Yahoo's field is now a percent, then 8.3% for Alibaba, because the trailing field mixes ADR and HK units. Fixed to use the percent field first.
  - "Track" creates the company and searches its news by name.
- `tickers.csv` from the club repo imports and exports.
- 55 tests pass, including the performance maths, note checks, the monthly report, the CSV round trip, the universe loader and tracking.

## 2026-12-03: gaps found on recheck
- No daily briefing was built on 1 or 2 Dec because Docker was stopped at 07:30, and missed days are not rebuilt. Overview now lists missed scheduled briefings from the last 7 days.
- The November portfolio note passed the number check but invented a reason ("reflecting sector-specific pressures"). The note check now also rejects causal phrases (driven by, due to, reflecting, amid …) and falls back to the template note.
- The monthly report took only what daily briefings had carried, which covered 3 days of November, and 4 of its 7 holding stories were about Samsung. It now draws on every gated event scored in the month, with at most 2 stories per holding. November now covers BHP, TSMC, Vietnam Airlines and Samsung, and includes stories no briefing had carried.
- The setup checklist now carries a standing reminder to align portfolio weights with FactSet: equal weights until the club shares its weights. The Universe page has a "Focus markets" filter, which is the holdings' countries (club scope 3.2, "starting from focused/preferred ones").
- Still open, waiting on the club: how this joins their repo, PT's dashboard (2.4), and what the BSEMC channel is.

## 2026-12-03: Milan as the club's time zone
- New setting `BSEMC_CLUB_TIMEZONE`, default `Europe/Rome` (Milan, Bocconi). It sets edition dates, briefing titles, monthly report boundaries (calendar months in Milan), window labels ("1 Dec 19:19 to 2 Dec 19:19, Milan time") and every time shown in the admin. New recipients default to it.
- Each recipient still gets briefings at their own local time. The existing Hong Kong subscription was left as it is.
- docs/04 claimed a missed run is never skipped and the next run covers the gap. The code never did that; the doc now says what happens.

## 2026-12-03: an empty window is not a quiet day
- Briefing #20 (Wed 2 Dec) was built after the engine had been off for its whole window: 0 documents, so day kind "quiet". It was then approved and sent (to the outbox). Saying "a quiet day for the portfolio" when nothing was collected is wrong.
- The scheduler now skips a window with no source collection at all, and the day shows under missed briefings. Every briefing records `coverage`, the share of its hours with at least one fetch. The briefing page warns below 50%. Stored daily briefings were back-filled; #20 and two older ones were below 50%.

## 2026-12-03: exposure editor and quality page
- Company pages have a "What moves this company" editor.
  - Club members add, change, verify (with a source link) or remove exposure links, and can create a new thing to link to (a country, commodity or theme) when it is missing.
  - Every change is a new row signed with the editor's name. Admin rows (`admin:` source key) override the registry link for the same holder, target and channel, and survive `sync-registry`. Removing a link records a rejected row, so a registry link stays gone. Tested against a sync.
  - Seeded links show as "starting assumption" until someone adds a source.
- Badge tones warn, info and bad were missing from the colour map, so several badges across the admin rendered grey. Fixed.
- New Briefings > Quality page, built from the club's labels in the admin (latest label per item).
  - Shows the useful share and the useful share in the top 5, per briefing, per section and per person, plus reported missed stories.
  - Monthly reports keep their own row but stay out of the totals, since they repeat daily items. Percentages need at least 3 labels.
  - My provisional command-line labels are not included.
- Checked with temporary labels in the browser, which were then deleted. 60 tests pass.

## 2026-12-03: exposure editor removed (lean)
- The admin exposure editor was more machinery than the club needs: add, edit and remove, sources, history, entity creation and registry overrides. Links change rarely and are checked against annual reports, so editing stays in `data/registry/knowledge.yaml`, reviewed like any change.
- Removed: the editor card, the entity search and create endpoints, the exposure write endpoints, the admin override logic in the registry sync, and their test.
- Kept: a read-only "Moved by" line of chips under each company's title. Each hover shows the link type, its strength and its direction.

## 2026-12-03: gap check against the club repo
- Re-checked the club repo (unchanged since 21 Nov). Its feature scope is covered.
- Remaining gaps written down in docs/club-alignment.md: FactSet numbers vs free prices and equal weights, PT's dashboard (2.4) not built, the BSEMC channel undefined, and the club's branch, PR and "explain the code" rules not yet met (a reviewer walkthrough is the fix).
- docs/README.md said "nothing implemented yet"; it now says what exists.

## 2026-12-03: "Corroborated" is now "Well-sourced"
- The evidence label for two or more independent publishers reads "Well-sourced" everywhere people see it (email, channel post, admin, About), and the internal status is `well_sourced` to match. Confirmed, Unverified and Disputed are unchanged.
- Migration 0004 renames stored data: 339 facts, 87 briefing items (status and badge) and 165 score explanations. Database backed up first (var/backups, not committed).
- The email and channel post now take the label from the status, so a stored briefing shows renamed labels when re-rendered. Unsent briefings were re-rendered; the one sent briefing (#20) keeps what was sent.
- Same for Disputed: the internal status `contradicted` is now `disputed` (migration 0005, 8 facts; no stored briefing item or score explanation held it). Every visible label now matches its status: primary_confirmed / Confirmed, well_sourced / Well-sourced, unverified / Unverified, disputed / Disputed. The claim stance `supports|contradicts` is a different thing and is unchanged.
