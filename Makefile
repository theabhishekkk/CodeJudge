PYTHON ?= $(shell command -v python || command -v python3)
CELERY_POOL ?=
WORKER_POOL ?= threads
WORKER_CONCURRENCY ?=
BENCH_ARGS ?=
METRICS_ARGS ?=
LOADTEST_ARGS ?=
WORKER_POOL_FLAG = $(if $(CELERY_POOL),$(CELERY_POOL),--pool=$(WORKER_POOL))
WORKER_CONCURRENCY_FLAG = $(if $(WORKER_CONCURRENCY),--concurrency=$(WORKER_CONCURRENCY),)

.PHONY: start up down migrate seed images worker test test-docker lint bench metrics loadtest frontend smoke benchmarks

# Everything needed to grade submissions, using Docker only. Safe to rerun.
start:
	@test -f .env || cp .env.example .env
	@$(MAKE) --no-print-directory images
	@$(MAKE) --no-print-directory up
	@$(MAKE) --no-print-directory migrate
	@$(MAKE) --no-print-directory seed
	@docker compose --profile worker up -d --build worker beat
	@echo "CodeJudge is ready at http://localhost:5173"

up:
	@docker compose up -d --build --wait postgres rabbitmq redis api frontend

down:
	@docker compose --profile worker --profile ai down

migrate:
	@docker compose exec -T api alembic upgrade head

seed:
	@docker compose exec -T api python scripts/seed.py

# Import HumanEval and MBPP so model output can be graded on them.
benchmarks:
	@docker compose exec -T api python scripts/import_benchmarks.py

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
	@set -a; if [ -f .env ]; then . ./.env; fi; set +a; \
	$(PYTHON) scripts/auto_test_all.py

loadtest:
	@$(PYTHON) scripts/load_test.py $(LOADTEST_ARGS)

frontend:
	@cd frontend && npm ci && npm run build
