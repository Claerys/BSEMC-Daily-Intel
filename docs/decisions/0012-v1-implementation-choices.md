# ADR-0012 First implementation: where the code differs from the design, and why
Status: Accepted (2026-11-29)

| Design said | v1 does | Why |
|---|---|---|
| Separate `relationship` and `exposure` tables | One `exposure` table with a `channel` (customer, competitor, ownership, revenue, ...) | One edge type keeps propagation and provenance uniform; split later if needed |
| Recursive CTE for propagation | Python BFS over as-of edges loaded from Postgres | Graph is about 80 edges; simpler to test. Revisit past a few thousand edges (ADR-0002) |
| `event_type` table | Taxonomy YAML loaded in memory; events store the code | Taxonomy changes with a file edit; event types are re-derived at scoring time |
| Supervised event classifier | Ordered regex rules (data/registry/event_types.yaml) | No labelled data yet; rules are auditable. Train once ~50 labels per type exist |
| Topic burst detection feeds momentum | Momentum is 0 (weight 0.03); same-theme events are grouped into "story threads" in the digest | Thread grouping fixed the visible problem (five export-control items) without the statistics |
| MinIO blob store | Local content-addressed directory behind the same interface | One fewer service; swap when deployed |
| Hosted embeddings or local model (Q5) | bge-m3 on local Ollama (1024 dims); HashEmbedder in tests | Free and multilingual: English and Chinese TSMC headlines score 0.73 |
| First LLM provider (Q8) | Local Qwen3 8B via Ollama with reasoning off; Anthropic and OpenAI-compatible adapters exist | Free. Reasoning off cut a JSON reply from 120 to 6 tokens |
| `relationship` evidence links required | Seed exposures are `curated_seed` hypotheses without evidence URLs | Bootstrapping; each needs a human check against the annual report |
