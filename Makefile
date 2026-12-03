.PHONY: up down infra dev worker test lint migrate logs
B = cd backend &&

up:        ## whole stack in Docker
	docker compose up -d --build --wait
down:
	docker compose down
infra:     ## only Postgres, Redis, SearXNG (run the app on the host)
	docker compose up -d --wait postgres redis searxng
migrate:
	$(B) uv run alembic upgrade head
dev: infra migrate
	$(B) uv run uvicorn bsemc.api.main:app --reload --port 8000
worker:
	$(B) uv run celery -A bsemc.worker worker -B -Q ingest,process,llm,deliver --loglevel INFO
test:
	$(B) uv run pytest -q
lint:
	$(B) uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports
logs:
	docker compose logs -f api worker beat
ollama-model:  ## local LLM with an 8K context (free); embeddings: bge-m3
	printf 'FROM qwen3:8b\nPARAMETER num_ctx 8192\nPARAMETER temperature 0\n' > /tmp/bsemc.Modelfile && ollama create bsemc-qwen3-8b -f /tmp/bsemc.Modelfile && ollama pull bge-m3
