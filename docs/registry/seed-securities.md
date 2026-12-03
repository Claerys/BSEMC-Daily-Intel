# Seed securities

Sample data for development and evaluation. Identifiers are **to verify** against exchange and issuer sources in Phase 1. ISIN and FIGI are deliberately left blank until looked up: nothing here is filled from memory.

| Brief code | Name | Kind | Primary listing (MIC: code) | Other listings | Known ambiguity | Exposure themes to curate (from annual reports) |
|---|---|---|---|---|---|---|
| EPU | iShares MSCI Peru ETF | ETF | NYSE Arca (ARCX): EPU | none | none known | Look-through to holdings; Peru country, PEN, copper and precious metals via constituents |
| HVN | Vietnam Airlines | Equity | HOSE (XSTC): HVN | none | `HVN` is also Harvey Norman on ASX | Jet fuel cost, VND/USD, tourism demand, state ownership |
| EXX | Exxaro Resources | Equity | JSE (XJSE): EXX | none | to check | Coal, iron ore (associate stake), ZAR, South African power and logistics |
| 2330 | Taiwan Semiconductor Manufacturing | Equity | TWSE (XTAI): 2330 | NYSE ADR: TSM | numeric code meaningless without exchange | Customers, AI and smartphone demand, export controls, TWD, geopolitics |
| 005930 | Samsung Electronics | Equity | KRX (XKRX): 005930 | preferred share 005935, GDRs | "Samsung" refers to many group companies | Memory pricing, smartphones, KRW, export controls, competitors |
| 500124 | Dr. Reddy's Laboratories | Equity | BSE (XBOM): 500124 | NSE: DRREDDY; NYSE ADR: RDY | scrip code only meaningful on BSE | US generics pricing, FDA inspections, USD/INR, API supply |
| BHP | BHP Group | Equity | ASX (XASX): BHP | LSE, NYSE ADR, JSE (different code) | same ticker on several exchanges | Iron ore, copper, coal, China steel demand, AUD |

Exposure themes are hypotheses to curate with evidence. They are not facts until an `exposure` row exists with an evidence link.
