# Benchmarks

`run_benchmarks.py` runs four small experiments and writes JSON to `results/`:

| id | file | kind | what |
|---|---|---|---|
| E1 | `live_radius.json` | live | wall-clock time and rows for 1–8′ cones (ESA), 2 repeats |
| E2 | `validation.json` | synthetic | completeness classification accuracy, compared with a naive row-count rule (300 cases) |
| E3 | `export_formats.json` | local, on live data | size, write/read time and metadata kept per export format |
| E4 | `cross_service.json` | live | the same cone on ESA and GAVO: identical sources and values? |

```bash
python benchmarks/run_benchmarks.py --offline     # E2 only
python benchmarks/run_benchmarks.py               # all (13 small live queries)
python benchmarks/run_benchmarks.py --only cross_service
```

Interpretation and limitations are in [docs/evaluation.md](../docs/evaluation.md).
Live timings are client wall-clock times and include the network. Please keep
live runs rare.
