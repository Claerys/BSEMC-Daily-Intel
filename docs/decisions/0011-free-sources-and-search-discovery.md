# ADR-0011 Free sources only, with search-driven discovery
Status: Accepted (2026-11-29, answer to Q3)

## Context
The project is an internal tool and learning club with no data budget. Licensed feeds (wires, JSE SENS, consensus estimates) are out. Recall has to come from breadth of free sources and smart searching.

## Decision
Sources come in five free families, each with its own fetcher:
1. **Official structured APIs:** SEC EDGAR, OpenDART, FRED and other macro APIs, OpenFIGI, GLEIF.
2. **Official sites and feeds:** exchange announcement pages, central banks, statistics agencies, company IR RSS, scraped politely (robots.txt, per-domain rate limits, terms checked per source in the registry).
3. **Google News RSS queries:** per issuer alias, per macro theme, per language and country edition. The real publisher is taken from the feed's `<source>` element.
4. **Self-hosted SearXNG:** targeted searches by code (`site:` queries on exchanges and regulators, primary-source hunts for high-impact claims, gap filling when a holding is quiet).
5. **GDELT:** broad EM discovery stream and historical backfill (low-fidelity replay).

Every source carries a **role**: `primary` (cite), `citation` (open access, cite), `screening` (paywalled or partial: discovery only; the system must find the same event on a primary or citation source before citing). Screening documents can create event candidates and count toward momentum, but never appear as a digest link.

Prices: free daily closes (Yahoo Finance via `yfinance`, or Stooq) for the performance report and later price-reaction materiality. Both are unofficial; the price module records the source per row and tolerates gaps.

## Consequences
- Recall on Vietnamese, South African and Peruvian disclosures depends on scraping official sites. The source coverage metric ([09](../09-evaluation.md)) shows where it falls short.
- Search engines rate-limit; SearXNG queries are budgeted and cached like LLM calls.
- No redistribution of paywalled text: screening content is used only to discover.

## Alternatives
Paid news API: rejected (Q3). LLM web search tools as the main source: rejected (not repeatable, provider-locked); they may be used later as one more fetcher if an evaluation shows the gain.

## Addendum (2026-11-29): robots.txt and feeds
Google News' robots.txt disallows `/rss/search` for crawlers. We treat RSS and API endpoints as
syndication interfaces meant for feed readers, not as pages to crawl: they are polled at feed-reader
rates (at most one request every 2 seconds per host; about 40 queries an hour), and only headline,
publisher, time and link are stored. Page fetches (article bodies, company sites) obey robots.txt.
This is a judgement call for the club to confirm; if it is rejected, set `enabled: false` on the two
`gnews-*` sources and rely on official feeds, EDGAR and SearXNG.
