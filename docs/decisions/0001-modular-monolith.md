# ADR-0001 Modular monolith with enforced module boundaries
Status: Proposed (2026-11-29)

## Context
The brief asks for a research backend with clearly separated domains and no premature microservices. The pipeline stages share most of their data (documents, entities, events), and volume is modest (thousands of documents a day).

## Decision
One Python codebase (`bsemc`) with domain packages, deployed as `api`, `worker` and `beat` processes from the same image. Modules call each other only through `service.py` interfaces. An import-linter contract in CI fails on violations. Each module owns its tables, and no module writes another module's tables.

## Consequences
- One deploy, one database transaction scope where needed, simple local development.
- Boundaries stay real, so ingestion (the most likely to need independent scaling) can be extracted later behind the same interface.
- Requires discipline: cross-module reads go through services, even when a direct join would be easier.

## Alternatives
Microservices per stage: rejected (network failure modes, distributed transactions, more operations, no scaling need). An unstructured monolith: rejected (domain coupling would block the independent research capabilities the brief asks for).
