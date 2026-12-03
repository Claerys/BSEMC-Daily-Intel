# ADR-0010 Securities identified by MIC plus local code, never ticker alone
Status: Proposed (2026-11-29)

## Context
Tickers collide across exchanges (HVN is Vietnam Airlines on HOSE and Harvey Norman on ASX; BHP trades on several exchanges). Numeric codes (2330, 005930, 500124) mean nothing without their exchange.

## Decision
`security` is unique on `(mic, local_code)` and carries ISIN and FIGI identifiers with validity ranges. Issuers are separate entities (LEI where available), so one issuer can have many listings. Admin input resolves through internal data and OpenFIGI, and requires explicit confirmation when more than one candidate exists. Events attach to issuer entities. Watchlists reference securities, and relevance maps across listings of the same issuer.

## Consequences
- A BHP event reaches a watchlist holding BHP on any exchange.
- Admin input has one extra confirmation step for ambiguous tickers.
