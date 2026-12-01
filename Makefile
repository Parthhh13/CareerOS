# ============================================================
# CareerOS — development entry point
# Only the DB runs in Docker; API + web run natively with live
# reload so code changes appear immediately on localhost.
# ============================================================

.PHONY: dev db api web test lint install migrate stop clean

install:
	uv sync
	cd apps/web && npm install

db:
	docker compose up -d db
	@echo "Waiting for db..."; until docker compose exec -T db pg_isready -U careeros -d careeros >/dev/null 2>&1; do sleep 1; done; echo "db ready"

api:
	cd apps/api && uv run --project ../.. uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web:
	cd apps/web && npm run dev

dev: db
	@mkdir -p logs
	@echo "Starting API (:8000) and web (:5173) in background with live reload..."
	cd apps/api && nohup uv run --project ../.. uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 > ../../logs/api.log 2>&1 & echo $$! > logs/api.pid
	cd apps/web && nohup npm run dev > ../../logs/web.log 2>&1 & echo $$! > logs/web.pid
	@sleep 3
	@echo "API   -> http://localhost:8000/docs"
	@echo "Web   -> http://localhost:5173"
	@echo "Logs  -> logs/api.log, logs/web.log   (make stop to halt)"

test:
	uv run pytest -q

lint:
	uv run ruff check apps/api tests

migrate:
	uv run alembic -c apps/api/alembic.ini upgrade head

stop:
	@for f in logs/api.pid logs/web.pid; do if [ -f $$f ]; then kill $$(cat $$f) 2>/dev/null; rm -f $$f; fi; done
	@pkill -f "uvicorn app.main:app" 2>/dev/null; pkill -f "apps/web/node_modules/.bin/vite" 2>/dev/null; exit 0
