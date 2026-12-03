# 07 Evidence verification

## Chain
Source document → extracted claim → verified fact → analytical interpretation → portfolio implication. Each arrow is a foreign key ([03](03-data-model.md#the-evidence-chain)).

## Claim extraction
1. **Rule extractors first** for structured sources: XBRL facts, DART and EDGAR structured fields, central bank decision tables, statistics release tables. These claims are exact and carry their source cell as the quote.
2. **LLM extraction** for prose, run on the event's representative documents only (primary sources first, then the top independent reports; never syndicated copies). The output schema:

```json
{"claims": [{
  "subject": "string (as written)",
  "predicate": "reported_revenue | announced_dividend | appointed | resigned | cut_rate | ...",
  "object": "string or null",
  "value": "number or null", "unit": "string or null", "currency": "ISO 4217 or null",
  "period": "string or null", "as_of": "ISO date or null",
  "quote": "verbatim sentence from the document"
}]}
```

3. **Quote anchoring (mandatory).** Code searches for `quote` in the stored document text, using normalized whitespace and quotes, with a fuzzy fallback of at least 0.95 similarity for OCR text. No match means the claim is rejected and logged. On a match, `quote_start` and `quote_end` are stored.
4. **Value cross-check.** If `value` is set, the number (in any common format: 1,234.5 / 1.2345 bn / NT$ / ₩ / crore / lakh) must appear in the quote. Units and scale are normalized deterministically. This blocks the classic failure of a correct quote with a wrong number.
5. Subject resolution reuses entity resolution on the claim subject, constrained to the event's entities.

## From claims to facts
Claims about the same `(subject, predicate, period)` cluster into one fact candidate. Values agree within tolerance (rounding: 0.5% relative, or an exact match for counts and dates).

| Status | Rule |
|---|---|
| `primary_confirmed` | at least one supporting claim from a tier-1 source about its own subject (the company about itself, a central bank about its decision, a statistics agency about its release) |
| `well_sourced` | 2 or more supporting claims from independent origin publishers (not syndicated copies), with no contradicting tier-1 or tier-2 claim |
| `unverified` | a single source, or only syndicated copies |
| `disputed` | conflicting values from comparable-tier sources; both sides kept and shown |
| `retracted` | the source issued a correction or retraction, or a later version of the document removed the claim |

Document versioning matters here: when a re-fetched article's new version no longer contains a quote, its claims are flagged and the fact is re-evaluated.

## High-impact verification
A fact is high impact when its event's materiality ≥ 0.7, or when it is a figure that drives a headline item. High-impact facts get extra steps:
- **Primary-source hunt:** a targeted fetch of the subject's primary feeds for the 48h window (the exchange announcement page, regulator filings, the central bank site). If a primary document appears, it is attached and the fact upgraded.
- **Wording check:** an LLM compares the claim with the primary text from a fixed choice list (`consistent | inconsistent | not_addressed`). It is logged, and it never upgrades a fact on its own; it can only downgrade or flag.
- **Display rule:** high-impact facts that remain `unverified` appear only in the "Watching" section, labelled "Unverified: single source", never as a headline.

## What the digest may show
- **Links:** only `document.url` values from the database, resolved from fact IDs to claims to documents. The renderer has no field through which model text can supply a URL.
- **Dates:** only `published_at` or `as_of` values from documents or claims.
- **Figures:** only `fact.value` with its unit and period. The LLM writes prose around `{fact:123}` placeholders, and the renderer substitutes values. If the prose contains a number that is not a placeholder, validation fails and the text is regenerated once, then dropped to a template.
- **Labels:** each item carries one of: Confirmed (primary), Well-sourced, Unverified, Disputed. Interpretation is visually separated ("Why it may matter") from facts ("What happened").

## Uncertainty
Interpretations must state what would change the conclusion and what is unknown. An interpretation with no uncertainty field fails the schema.
