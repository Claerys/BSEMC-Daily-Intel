# Event taxonomy (draft v0)

Codes are stable identifiers. `M` = default materiality prior, `U` = default urgency, `V` = verification level (1 = single primary enough, 2 = high impact: primary required or 2 independent sources).

## Company (`co.*`)
| Code | Description | M | U | V |
|---|---|---|---|---|
| co.earnings.release | Periodic results | 0.6 | 0.7 | 1 |
| co.earnings.guidance_change | Guidance raised, cut or withdrawn | 0.8 | 0.8 | 2 |
| co.earnings.preannouncement | Profit warning / trading update | 0.8 | 0.8 | 2 |
| co.operating.monthly_metrics | Monthly revenue, traffic, production | 0.4 | 0.5 | 1 |
| co.mgmt.change | CEO, CFO or chair appointment or departure | 0.7 | 0.6 | 2 |
| co.capital.dividend | Dividend declared or changed | 0.4 | 0.4 | 1 |
| co.capital.issuance_buyback | Equity or debt issuance, buyback | 0.5 | 0.5 | 1 |
| co.corp.mna | Acquisition, disposal, merger, stake change | 0.8 | 0.7 | 2 |
| co.contract.major | Major contract won or lost | 0.6 | 0.5 | 2 |
| co.ops.disruption | Plant outage, accident, strike, cyber incident | 0.7 | 0.8 | 2 |
| co.legal.litigation | Lawsuit filed, ruling | 0.5 | 0.4 | 2 |
| co.reg.action | Regulator action, inspection outcome, fine, licence | 0.7 | 0.6 | 2 |
| co.rating.change | Credit rating change | 0.5 | 0.5 | 1 |
| co.market.trading_halt | Suspension or halt | 0.9 | 1.0 | 1 |
| co.admin.routine | AGM notices, routine filings | 0.1 | 0.1 | 1 |

## Industry and thematic (`ind.*`)
| Code | Description | M | U | V |
|---|---|---|---|---|
| ind.supply.change | Supply chain disruption or capacity change | 0.6 | 0.6 | 2 |
| ind.demand.shift | Demand data or trend shift | 0.5 | 0.4 | 2 |
| ind.price.move | Significant product or commodity price move | 0.5 | 0.6 | 1 |
| ind.tech.development | Technology breakthrough or adoption milestone | 0.4 | 0.3 | 2 |
| ind.competition.move | Competitor capacity, pricing, entry or exit | 0.5 | 0.4 | 2 |
| ind.policy.sector | Sector-specific policy or regulation | 0.6 | 0.5 | 2 |

## Macro and geopolitical (`mac.*`)
| Code | Description | M | U | V |
|---|---|---|---|---|
| mac.cb.rate_decision | Central bank rate decision | 0.7 | 0.9 | 1 |
| mac.cb.guidance | Forward guidance, minutes, intervention | 0.5 | 0.6 | 1 |
| mac.data.release | Major economic indicator release | 0.4 | 0.6 | 1 |
| mac.fx.move | Significant currency move, capital controls | 0.6 | 0.7 | 1 |
| mac.commodity.move | Significant commodity market move | 0.5 | 0.6 | 1 |
| mac.trade.restriction | Tariff, export control, quota | 0.8 | 0.8 | 2 |
| mac.sanctions | Sanctions designation or relief | 0.8 | 0.9 | 2 |
| mac.geo.conflict | Conflict, unrest, major political event | 0.7 | 0.9 | 2 |
| mac.sovereign.rating | Sovereign rating or outlook change | 0.6 | 0.6 | 1 |
| mac.fiscal.policy | Budget, tax change | 0.5 | 0.4 | 1 |

Priors are starting guesses, to be calibrated against the gold set and BSEMC's own materiality definition ([Q11](../open-questions.md)).
