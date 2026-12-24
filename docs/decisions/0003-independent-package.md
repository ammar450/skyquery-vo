# 0003: The Python package is independent of the API and frontend

**Context.** The project has a web explorer, but most research use happens in
scripts and notebooks.

**Decision.** `skyquery_vo` depends only on Astropy, PyVO, NumPy and Requests.
FastAPI, Pydantic and Uvicorn live in the optional `[api]` extra. The
frontend is a separate npm project. All scientific logic (validation,
provenance, export, ADQL) is in the package. The API is a thin, restricted
adapter around it.

**Consequences.**
- `pip install skyquery-vo` does not pull in a web framework.
- One completeness and provenance implementation serves the CLI, notebooks,
  `reproduce.py` and the web UI. A bundle downloaded from the browser
  reproduces in plain Python.
- The API adds only what an exposed service needs: caps, rate limiting, a
  result store and error envelopes. The browser cannot send arbitrary ADQL,
  although the package itself does accept custom column lists and catalogue
  specs.
