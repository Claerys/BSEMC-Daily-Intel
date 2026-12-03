# ADR-0013 Club scope: performance, portfolio note, monthly report, EM universe
Status: Accepted (2026-12-03)

## Context
The club's planning repo (BSEMC-PM-AI-Project01) lists eight scope items. By 2026-12-03 the engine covered news, events and the daily email (1.1, 1.2, 2.1) but only part of performance and write-ups (2.2, 2.3), and none of the monthly report (3.1) or the EM universe (3.2). This record fixes how the rest is built under ADR-0011 (free sources only).

## Decision
- **Performance (2.2).** Daily closes from Yahoo Finance for every watchlist listing, from the start of last December so year to date has a base. 1D, 7D, MTD and YTD returns per holding, for the portfolio, and for the benchmark (EEM). The portfolio is weighted by the private weights when every holding has one, and equal-weighted otherwise. Returns are in each listing's own currency; the email says so.
  - A listing with no free data falls back to a sibling listing of the same issuer in the same currency (Dr. Reddy's BSE to NSE).
  - A holding whose last close is older than the others is marked "as of".
- **Portfolio note (2.3).** Two to four sentences from the local model, given only the computed figures and the briefing's items. Code rejects any number not in those inputs and any recommendation word, and a template note replaces a rejected one. The prompt forbids saying that news caused a price move.
- **Monthly report (3.1).**
  - Built from the month's daily briefings: each event once, at its best score, capped per section. It carries the month's performance and a portfolio note.
  - Stored as a briefing with cadence `monthly`, so approval, sending and expiry work unchanged. Monthly reports expire after 7 days, not 36 hours.
  - Monthly subscriptions are built on the 1st (up to the 3rd).
  - Any briefing can be copied as a plain-text post for the BSEMC channel; the channel itself is not specified in the club repo.
- **EM universe (3.2).**
  - Members come from the daily holdings file of the SPDR Portfolio Emerging Markets ETF (SPEM, tracking the S&P Emerging BMI), about 2,750 names with index weights. State Street publishes the file openly, and its robots.txt does not disallow it.
  - S&P classes South Korea as developed while MSCI EM includes it, so Korea's 30 largest listings are added by hand (`data/registry/universe_extra.yaml`) with no index weight.
  - Yahoo symbols are found by a rule per currency first, then by Yahoo's search on the company name, accepted only on the exchange the currency implies.
  - The largest 400 names get price metrics (1, 3, 6 and 12 months, distance from the 52-week high, 3-month volatility). The largest 150 get valuations and sector.
  - The universe rebuilds weekly.
  - "Track" creates the company in the knowledge base (names and a priced listing, no exposures) and adds it to the watchlist as `watch`. Google News then searches for it by name.

## Consequences
- The full club scope exists in one engine. Their planned folders map onto our modules: `src/monitoring` to sources, events and evidence; `src/data` to prices; `src/reports` to delivery, monthly and the portfolio note; `src/universe` to universe.
- **Their `config/tickers.csv` imports and exports both ways.** Exchange names such as NYSEARCA are mapped to MICs, and weights are never exported.
- **Not covered:** FactSet (paid), and their Google Apps Script dashboard (2.4). The admin and the CSV export cover the same ground, and a Sheet export can be added if the club still wants it.
- **Known data limits:**
  - No FX history, so returns are not in USD.
  - UAE listings have no confirmed Yahoo symbol yet.
  - Yahoo data is unofficial and sometimes repeats a close.
- **To verify:** State Street's terms for reusing the holdings file in an internal research tool.

## Alternatives
- iShares EEM holdings, which would be closer to MSCI EM. Rejected: the download returns a web page to automated clients, and the site's robots rules disallow it.
- A hand-made universe list. Rejected: too small, and it would not follow index changes.
- FX-converted USD returns. Deferred: it needs FX history from another free source.
