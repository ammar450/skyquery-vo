"""Regenerate the SYNTHETIC VOTable fixtures used by the overflow regression test.

The two files contain the *same* five synthetic rows.  They differ only in
the QUERY_STATUS INFO element: one reports OK, the other OVERFLOW (placed
after the TABLE, as services emit it when truncation is detected while
streaming).  Counting rows cannot tell them apart.

    python scripts/make_synthetic_fixtures.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from synthetic import synthetic_table, votable_bytes

out = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
table = synthetic_table(5, seed=7)
(out / "synthetic_complete_5rows.vot").write_bytes(votable_bytes(table, status="OK"))
(out / "synthetic_overflow_5rows.vot").write_bytes(
    votable_bytes(table, status="OK", trailing_status="OVERFLOW")
)
print("wrote", out / "synthetic_complete_5rows.vot", out / "synthetic_overflow_5rows.vot")
