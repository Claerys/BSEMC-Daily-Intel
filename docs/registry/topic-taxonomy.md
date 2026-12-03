# Topic taxonomy (draft v0)

Topics describe *what a document is about*; events describe *what happened*. A topic has a slug, a parent, multilingual terms and optional regexes. The machine-readable form will live in `data/registry/topics.yaml`.

```
macro/
  monetary-policy, inflation, growth, fx-and-capital-flows, sovereign-credit, fiscal
commodities/
  copper, iron-ore, coal-thermal, coal-metallurgical, oil-and-jet-fuel, gold-silver, lng
trade-and-geopolitics/
  export-controls, tariffs, sanctions, us-china, regional-security, elections
sectors/
  semiconductors (foundry, memory, equipment, ai-accelerators)
  pharma-generics (us-pricing, fda-inspections, api-supply)
  aviation (traffic, fleet, fuel, airports)
  mining (production, capex, safety, royalties)
  consumer-electronics
countries/
  peru, vietnam, south-africa, taiwan, south-korea, india, australia, china, united-states
themes/
  ai-infrastructure, energy-transition-metals, supply-chain-relocation (china-plus-one), power-shortages
```

Example term entry (illustrative format, not loaded data):

```yaml
- slug: commodities/copper
  terms:
    en: [copper, "Cu price", "LME copper", "copper cathode"]
    es: [cobre]
    zh: [銅]
  regex: ['\bLME\b.{0,20}\bcopper\b']
```

Emerging topics discovered by clustering arrive as `proposed` and join this taxonomy only after admin approval ([05](../05-topic-intelligence.md#emerging-topic-discovery)).
