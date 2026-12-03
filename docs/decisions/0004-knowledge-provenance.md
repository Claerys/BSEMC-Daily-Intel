# ADR-0004 Knowledge edges require provenance; LLM edges are proposals
Status: Proposed (2026-11-29)

## Context
The macro-to-company link depends on relationship and exposure edges. An LLM can suggest plausible-sounding but wrong edges ("X supplies Y").

## Decision
Every relationship or exposure row carries `method`, `confidence`, an evidence reference (document or claim), valid-time and recorded-time ranges. Rows with `method=llm_proposed` are created with `status=proposed` and are ignored by scoring until an admin approves them or a supporting claim from a tier 1 or 2 source is linked.

## Consequences
- The graph grows more slowly but stays trustworthy, and every explanation path can show its evidence.
- Curation effort is needed for the seed set (about 5 to 10 edges per company).

## Alternatives
Auto-accepting LLM edges above a confidence threshold: rejected (model confidence is not calibrated evidence).
