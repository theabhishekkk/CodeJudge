PYTHON ?= python
CELERY_POOL ?=
WORKER_POOL ?= threads
WORKER_CONCURRENCY ?=
BENCH_ARGS ?=
METRICS_ARGS ?=
LOADTEST_ARGS ?=
WORKER_POOL_FLAG = $(if $(CELERY_POOL),$(CELERY_POOL),--pool=$(WORKER_POOL))
WORKER_CONCURRENCY_FLAG = $(if $(WORKER_CONCURRENCY),--concurrency=$(WORKER_CONCURRENCY),)

.PHONY: up down migrate seed images worker test test-docker lint bench metrics loadtest frontend smoke

up:
	@docker compose up -d --build --wait postgres rabbitmq redis api frontend

down:
	@docker compose down

migrate:
	@docker compose exec -T api alembic upgrade head

seed:
	@docker compose exec -T api python scripts/seed.py

images:
	@bash scripts/build_images.sh

worker:
	@set -a; \
	if [ -f .env ]; then . ./.env; fi; \
	set +a; \
	cd backend && celery -A codejudge.worker.celery_app worker --loglevel=info --queues=codejudge -B $(WORKER_POOL_FLAG) $(WORKER_CONCURRENCY_FLAG)

test:
	@cd backend && $(PYTHON) -m pytest

test-docker:
	@cd backend && $(PYTHON) -m pytest -m docker

lint:
	@cd backend && $(PYTHON) -m ruff check . ../scripts

bench:
	@$(PYTHON) scripts/benchmark.py $(BENCH_ARGS)

metrics:
	@$(PYTHON) scripts/metrics.py $(METRICS_ARGS)

smoke:
	@$(PYTHON) scripts/auto_test_all.py

loadtest:
	@$(PYTHON) scripts/load_test.py $(LOADTEST_ARGS)

frontend:
	@cd frontend && npm ci && npm run build
