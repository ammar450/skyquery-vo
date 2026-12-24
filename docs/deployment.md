# Deployment

Nothing has been deployed publicly. These are tested local procedures, plus
guidance for a small hosted deployment.

## Local: Docker Compose (verified 2026-12-24)

```bash
cp .env.example .env            # optional; defaults are safe
docker compose up --build       # http://localhost:8080
SKYQUERY_WEB_PORT=8090 docker compose up --build   # if port 8080 is in use
```

Two containers:

| service | image | role |
|---|---|---|
| `api` | `Dockerfile` (python:3.12-slim, non-root user) | FastAPI with uvicorn on port 8000, internal only, with a health check on `/health` |
| `web` | `frontend/Dockerfile` (Node build, then nginx:alpine) | serves the built frontend; proxies `/api/*` and `/health` to `api` |

Verified: both images build. `api` reports healthy, `/health` and the SPA
load through nginx, a live cone search runs through the proxy, and a request
carrying an `adql` field is rejected with HTTP 422.

## Local: native

```bash
pip install -e ".[api]"
uvicorn api.main:app --host 127.0.0.1 --port 8000
cd frontend && npm ci && npm run build && npx vite preview --port 5173
```

In development, `npm run dev` proxies `/api` to `SKYQUERY_API_URL` (default
`http://127.0.0.1:8000`).

## Configuration

All settings come from environment variables. See `.env.example`. For a
public instance, the important ones are:

- `SKYQUERY_MAX_ROWS`, `SKYQUERY_MAX_RADIUS_ARCMIN`: keep these small to protect the upstream services.
- `SKYQUERY_RATE_LIMIT_PER_MINUTE`: the per-client query rate.
- `SKYQUERY_TRUST_PROXY=1`: set only behind your own reverse proxy (as in Compose).
- `SKYQUERY_CORS_ORIGINS`: needed only if the frontend is served from another origin.

## Small hosted deployment (not performed)

The API keeps state in memory (the result store and rate limiter), so run
**one** API process per instance. Options that fit this design:

1. **One small VM or container host running Docker Compose.** This is the
   simplest: the same setup as locally, with HTTPS from a reverse proxy
   (Caddy or nginx with Let's Encrypt) in front of port 8080.
2. **A container platform for the API plus a static host for the frontend.**
   Deploy `Dockerfile` as a web service with one instance, health check
   `/health`. Deploy `frontend/dist` on a static host. Either configure a
   rewrite of `/api/*` and `/health` to the API URL, which keeps the browser
   on one origin, or set `SKYQUERY_CORS_ORIGINS` to the frontend's origin.

Check before going public:

- Outbound HTTPS to `gea.esac.esa.int`, `dc.g-vo.org` and `cds.unistra.fr`
  is allowed (Sesame is reached through astropy).
- Request timeouts at the platform's proxy exceed the API's service timeout
  (default 60 s). ESA queries took up to 47 s in our tests.
- The Gaia credit and acknowledgement appear in the interface. They are
  included in every export and provenance record.

## Documentation site

`mkdocs.yml` configures MkDocs Material. `.github/workflows/docs.yml` builds
the site and publishes it to GitHub Pages once Pages is enabled for the
repository (*Settings → Pages → Source: GitHub Actions*).

```bash
pip install -e ".[docs]" && mkdocs serve
```
