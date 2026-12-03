# BSEMC Daily Intel: design notes

Obsidian-compatible vault. Open the `docs/` folder as a vault. Links are relative Markdown links so they also render on GitHub.

Status (2026-12-03): **implemented and running locally.** The club README's feature scope is covered; see [Alignment with the club repo](club-alignment.md) for what is left. Every ADR is `Proposed` until the club confirms it.

The numbered notes (00 to 10) were written as the design before the build. Where they differ from the code, the code and the top-level README describe what exists; [BUILD_LOG.md](../BUILD_LOG.md) records what changed and why.

## Map of content

Start here
- [00 Architecture assessment](00-assessment.md): repository state, the proposal in one page, risks, assumptions
- [Open questions](open-questions.md): decisions that need an owner before or during Phase 1
- [Alignment with the club repo](club-alignment.md): club scope vs what exists, remaining gaps, decisions needed

Design
- [01 Product requirements](01-product-requirements.md)
- [02 Architecture](02-architecture.md): system diagram, modules, runtime, repository layout
- [03 Data model](03-data-model.md): evidence chain, knowledge model, ER diagram
- [04 Research pipeline specification](04-research-pipeline.md): ingestion, normalization, entity resolution, events, clustering
- [05 Topic intelligence](05-topic-intelligence.md)
- [06 Scoring methodology](06-scoring.md)
- [07 Evidence verification](07-evidence-verification.md)
- [08 LLM provider strategy](08-llm-strategy.md)
- [09 Evaluation methodology](09-evaluation.md)
- [10 Implementation plan](10-implementation-plan.md)
- [Research methodology](research-methodology.md): attention allocation, quiet and busy days, digest editorial rules

Registries (curated, versioned data the system loads)
- [Source registry](registry/source-registry.md)
- [Topic taxonomy](registry/topic-taxonomy.md)
- [Event taxonomy](registry/event-taxonomy.md)
- [Seed securities](registry/seed-securities.md)

Decisions
- [Architecture decision records](decisions/README.md)

## Rules for this vault
- No API keys, passwords, tokens or connection strings, ever. Secrets live in environment variables or a secret manager.
- Decisions change only through a new ADR that supersedes the old one. Do not edit an accepted ADR's decision in place.
- Anything stated as a fact about a market, source or company is marked `to verify` until someone has checked it against the primary source.
