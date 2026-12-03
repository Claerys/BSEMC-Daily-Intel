# ADR-0008 Celery and Redis for execution; Postgres for job state and idempotency
Status: Proposed (2026-11-29)

## Context
The brief specifies Celery and Redis, idempotent jobs and safe retries. Celery delivery is at-least-once, so tasks can run twice.

## Decision
Every task has a natural idempotency key recorded in `job_run` with a unique constraint, claimed in the same transaction as its writes where possible. All writes are upserts on natural keys. External side effects (email) record the provider message ID, and a retry checks for it before sending. Schedules live in Postgres. A single beat process runs a one-minute `tick` that enqueues due work, so schedules can be edited without redeploy. Redis is treated as disposable.

## Consequences
- Duplicate task execution is harmless. Losing Redis loses only queued messages, which `tick` regenerates from Postgres state.
- Only one beat process may run. A Postgres advisory lock enforces it.

## Alternatives
celery-beat static schedule: rejected (not editable from the admin). An external workflow engine (Temporal, Airflow): rejected for now (operational weight).
