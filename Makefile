# Common development tasks. On Windows use Git Bash, or run the commands directly.
PY ?= python
NPM ?= npm

.PHONY: install install-frontend lint typecheck test test-live coverage frontend-test e2e \
        api web build docker benchmarks notebooks docs fixtures clean

install:            ## editable install with API and dev extras
	$(PY) -m pip install -e ".[api,dev,notebooks,docs]"
	pre-commit install

install-frontend:
	cd frontend && $(NPM) ci

lint:
	ruff check src api tests scripts benchmarks examples
	ruff format --check src api tests scripts benchmarks examples

typecheck:
	mypy

test:               ## offline test suite (no network)
	$(PY) -m pytest

test-live:          ## small bounded queries against real public services (opt-in)
	SKYQUERY_LIVE_TESTS=1 $(PY) -m pytest tests/live -v -rs

coverage:
	$(PY) -m pytest --cov=skyquery_vo --cov=api --cov-report=term-missing --cov-report=html

frontend-test:
	cd frontend && $(NPM) run typecheck && $(NPM) run lint && $(NPM) test

e2e:                ## Playwright, full stack with a synthetic TAP service
	cd frontend && npx playwright test

api:
	uvicorn api.main:app --reload --port 8000

web:
	cd frontend && $(NPM) run dev

build:
	cd frontend && $(NPM) run build

docker:
	docker compose up --build

benchmarks:         ## sends a few small live queries; see benchmarks/README.md
	$(PY) benchmarks/run_benchmarks.py

notebooks:
	jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

docs:
	mkdocs build --strict

fixtures:
	$(PY) scripts/make_synthetic_fixtures.py

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage site frontend/dist
