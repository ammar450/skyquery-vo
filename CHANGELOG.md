# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] (proposed; not yet released)

First public version.

### Added
- Python package `skyquery_vo`: name resolution (CDS Sesame) and ICRS
  coordinate parsing; bounded ADQL cone queries; sync and async (UWS) TAP
  execution through PyVO with timeouts, retries and job clean-up; VOSI limit
  inspection; TAP_SCHEMA inspection and schema verification; RegTAP discovery.
- Curated Gaia DR3 catalogues on the ESA Gaia Archive and the GAVO Data
  Center, both schema-verified, with citations.
- Query-completeness validation with seven statuses, based on every
  `QUERY_STATUS` INFO, a probe row, VOSI hard limits and PyVO overflow
  warnings, plus data-quality checks.
- Provenance records (schema 1.0) and reproducibility bundles (VOTable, FITS,
  CSV, ADQL, provenance, validation report, `reproduce.py`, README, SHA256SUMS).
- `skyquery` command-line interface.
- FastAPI web API with bounded parameters, rate limiting, exports and bundle download.
- React explorer: Aladin Lite sky map, virtualised results table, five
  scientific plots, validation and provenance panels, guided examples, light and dark themes.
- Tests: pytest (offline and opt-in live), Vitest, Playwright end-to-end.
- Three executed tutorial notebooks; TOPCAT and Aladin guides; architecture
  docs and ADRs; benchmark script and evaluation.
- Docker and Docker Compose, GitHub Actions workflows, pre-commit.
