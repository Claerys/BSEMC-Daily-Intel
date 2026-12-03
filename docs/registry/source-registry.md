# Source registry

Seed list for design and planning. **Every row is `to verify`:** check access method, terms of use, rate limits and language before a fetcher is built. Terms that forbid automated access mean `manual` or `licensed`, never scraping. The machine-readable registry will live in `data/registry/sources.yaml`.

Roles (from [ADR-0011](../decisions/0011-free-sources-and-search-discovery.md)): `primary` cite directly; `citation` open access, cite; `screening` paywalled or partial, discovery only, never linked.

Tiers: 1 primary (issuer, exchange, regulator, central bank, statistics agency), 2 major financial press and wires, 3 reputable national or trade press, 4 aggregators, 5 unknown.

## Company and market disclosures (tier 1)

| Source | Covers | Expected access | Language | Status |
|---|---|---|---|---|
| SEC EDGAR | US-listed filers and foreign private issuers (6-K, 20-F): TSMC, BHP and Dr Reddy's ADRs; iShares fund filings | Public API, declared user agent, fair-access rate limit | EN | to verify |
| OpenDART (Korea FSS) | KRX disclosures: Samsung Electronics | Free API with key | KO | to verify |
| TWSE MOPS | Taiwan listed company disclosures and monthly revenue: TSMC | Website; check for structured endpoints | ZH, partly EN | to verify |
| BSE India corporate announcements | Dr Reddy's (500124) | Website / feeds; check terms | EN | to verify |
| NSE India announcements | Dr Reddy's (DRREDDY) | Website; check terms | EN | to verify |
| JSE SENS | Exxaro | Licensed feed; company IR republishes announcements | EN | to verify |
| HOSE / SSC Vietnam | Vietnam Airlines | Website disclosures | VI, partly EN | to verify |
| ASX announcements | BHP | Website; check terms | EN | to verify |
| SMV / BVL Peru | Peruvian issuers (EPU constituents) | Website | ES | to verify |
| Company IR sites (press release RSS) | All seed issuers | RSS where available | mixed | to verify |
| iShares fund pages | EPU holdings file (daily) | Public download | EN | to verify |

## Macro and policy (tier 1)

| Source | Covers | Status |
|---|---|---|
| Central banks: BCRP (Peru), SBV (Vietnam), SARB (South Africa), CBC (Taiwan), BOK (Korea), RBI (India), RBA (Australia), Federal Reserve | Rate decisions, statements, FX policy | to verify |
| Statistics agencies (INEI, GSO, Stats SA, DGBAS, KOSTAT, MoSPI, ABS) | CPI, GDP, trade, industrial production | to verify |
| FRED, IMF, World Bank data APIs | Macro time series, baselines | to verify |
| Sanctions lists: OFAC SDN, EU, UK, UN | Designations affecting counterparties | to verify |
| Trade ministries / customs | Export controls, tariffs | to verify |

## News and discovery (tier 2 to 4)

| Source | Role | Status |
|---|---|---|
| Google News RSS (per alias, theme, edition) | Main free news discovery; real publisher from `<source>`; each article then classified by its publisher's role | to verify |
| SearXNG (self-hosted) | Targeted search by code: primary-source hunts, `site:` queries, quiet-holding gap fill | proven in FlatJai |
| GDELT | Broad discovery stream, topic statistics, historical replay (low fidelity) | to verify |
| Publisher RSS feeds (national financial press per market) | Context and corroboration | to verify |
| Paywalled outlets (Bloomberg, FT, Nikkei, WSJ, Reuters where gated) | `screening` role: headlines for discovery only | policy set |
| Yahoo Finance (yfinance) / Stooq | Daily closes for the performance report; unofficial | to verify |

## Reference data

| Source | Role | Status |
|---|---|---|
| OpenFIGI | Ticker + exchange to FIGI mapping | to verify |
| GLEIF | LEI and corporate hierarchy | to verify |
| ISO 10383 MIC list | Exchange identifiers | to verify |
