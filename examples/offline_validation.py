"""Offline: classify the two SYNTHETIC fixture files and the recorded ESA overflow response.

python examples/offline_validation.py
"""

from pathlib import Path

from astropy.io.votable import parse

from skyquery_vo import get_catalogue
from skyquery_vo.queries import build_cone_query
from skyquery_vo.validation import validate_result

fixtures = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
spec = get_catalogue("gaia_dr3")
# (file, cone radius in degrees of the query that produced it)
cases = [
    ("synthetic_complete_5rows.vot", 0.1),
    ("synthetic_overflow_5rows.vot", 0.1),
    ("esa_pleiades_r0.05_maxrec20.vot", 0.05),
]
for name, radius in cases:
    query = build_cone_query(spec, 56.75, 24.1167, radius, limit=1000)
    vot = parse(str(fixtures / name))
    table = vot.get_first_table().to_table(use_names_over_ids=True)
    _, report = validate_result(table, query=query, spec=spec, votable=vot)
    print(f"{name:36s} rows={len(table):3d} -> {report.status.value}")
