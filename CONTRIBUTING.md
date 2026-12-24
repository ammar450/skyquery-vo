# Contributing to SkyQuery VO

Thank you for considering a contribution. Bug reports, documentation fixes,
new curated catalogues and tests are all welcome.

## Ground rules

- **Scientific honesty first.** Never present synthetic data as real
  observations. Label synthetic fixtures clearly (see `tests/fixtures/README.md`).
  Never make the code fall back silently to cached or mock data when a service fails.
- **Be gentle with public services.** Tests that contact real services go in
  `tests/live/`, are opt-in (`SKYQUERY_LIVE_TESTS=1`), and use small cones and
  low row limits. Never write unbounded queries or `SELECT *`.
- **Claims need evidence.** If a PR says something works with a service or
  tool, describe how you verified it, and when.

## Development setup

```bash
git clone https://github.com/ammar450/skyquery-vo.git && cd skyquery-vo
python -m venv .venv && source .venv/bin/activate
pip install -e ".[api,dev,notebooks]"
pre-commit install
cd frontend && npm ci && npx playwright install chromium
```

## Checks to run before opening a PR

```bash
ruff check src api tests scripts benchmarks examples && ruff format --check src api tests scripts benchmarks examples
mypy
pytest                       # offline suite
cd frontend && npm run typecheck && npm run lint && npm test && npx playwright test
```

CI runs the same checks on Python 3.11 to 3.13.

## Code style

- Python: type hints everywhere (`mypy` with `disallow_untyped_defs`),
  NumPy-style docstrings for public functions, `ruff` formatting (line length 110).
- Raise SkyQuery exceptions (`skyquery_vo.exceptions`) rather than bare
  `ValueError` or `RuntimeError`. Mark transient failures with `transient=True`.
- Keep the package free of web-framework imports. API-only code belongs in `api/`.
- Frontend: TypeScript strict mode, accessible components (labels, roles,
  keyboard support), and Gaia `source_id` kept as a string.

## Adding a catalogue

1. Inspect the live schema (`client.describe_table(...)` or the service's
   `TAP_SCHEMA`), and confirm the column names and units.
2. Add a `CatalogueSpec` to `src/skyquery_vo/registry.py` with citations and
   the provider's acknowledgement text.
3. Set `schema_verified=True` only after `skyquery inspect <id>` reports no
   missing columns. Note the date in `notes`.
4. Add a live test in `tests/live/` and an offline test with a fixture.

## Commit messages

Use the imperative mood ("Add …", "Fix …"), with a short summary line and an
explanatory body when needed. Do not rewrite published history.

## Releasing (maintainers)

Update `CHANGELOG.md` and `src/skyquery_vo/_version.py`, tag `vX.Y.Z`, and
create a GitHub release from the changelog entry.
