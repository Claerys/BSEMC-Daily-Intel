# Alignment with the club repo (BSEMC-PM-AI-Project01)

Checked 2026-12-03 against https://github.com/Panyarat49/BSEMC-PM-AI-Project01 (last commit 21 Nov, "Lay down repo layout", no open issues).

Summary: the feature scope in the club README is covered. What is left is how this joins the club repo and process, PT's dashboard, and a few settings only a club member can fill in.

## Scope

| Club item | Status | Where |
|---|---|---|
| 1.1 EM news ranked by portfolio | Done | Daily briefing, per-watchlist scoring |
| 1.2 Event tracking for holdings and watchlist | Done | Company pages and timelines |
| 1.3 Global macro affecting EM | Done | 15 central banks, macro themes, exposure graph |
| 2.1 Daily or weekly email | Done | Daily and weekly briefings, plus monthly |
| 2.2 Daily performance report | Done, with a caveat (below) | Performance vs EEM: 1D, 7D, MTD, YTD |
| 2.3 Short portfolio write-up | Done | Checked "For the portfolio" note |
| 2.4 Dashboard (owned by PT) | Not built | See gap 2 |
| 3.1 Monthly report for the BSEMC channel | Done | Monthly report plus channel post text |
| 3.2 EM universe and screener | Done | Universe page (about 2,750 stocks), Track, focus markets filter |
| `config/tickers.csv` | Done | Import and export in the admin |

## Gaps

1. **FactSet (2.2).** The club README names FactSet. It is paid, so it stays out under the free-sources rule ([ADR-0011](decisions/0011-free-sources-and-search-discovery.md)); prices come from Yahoo Finance. Returns are in local currency and equal-weighted until the club shares its weights, so the numbers will not match FactSet yet. The setup checklist carries a reminder.
2. **Dashboard (2.4, owned by PT).** The club plan is a Google Sheet with an Apps Script page. Not built, by decision ("not now"). The admin covers the same ground. If PT still wants their own, the missing piece is a simple data export for the sheet.
3. **"BSEMC channel".** Not defined yet (Slack, WhatsApp, email list?). The monthly channel post is copy and paste until it is.
4. **Club process rules.**
   - "Branch per task, open a PR, someone reviews": not followed yet. This project lives in its own repo and how it joins the club repo is still parked.
   - "Whoever merges must be able to explain the code": the hardest one to meet, since the engine is large. Before asking the club to review, write a short reviewer walkthrough (entry points, the evidence chain, where scoring lives, how to run it). The About page's Tech work section is a start.
5. **Public repo and data.** No weights, positions or keys are committed; the live watchlist and `.env` are gitignored, matching the club CONTRIBUTING rules. The holdings themselves can still be read from the repo (the example watchlist, the exposure registry, the evaluation labels and the About page examples). Decide whether that is acceptable for a public repo or whether those should move to `data/private/`.

## Not gaps, unfinished setup

- Email provider key and sender domain: briefings currently go to the outbox folder ([Q7](open-questions.md)).
- SEC contact email: still the placeholder.
- Admin password: still the temporary one.
- Labelled briefings: the Quality page needs real labels from club members before its numbers mean anything.

## Decisions needed from the club

- Join their repo (as a folder or submodule) or link to this one?
- Does PT still want the 2.4 dashboard, and if so, which export?
- What is the BSEMC channel?
- Will the club share portfolio weights ([Q6](open-questions.md))?
