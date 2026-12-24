"""Minimal SkyQuery example (needs network access to CDS Sesame and the ESA Gaia Archive).

python examples/quickstart.py
"""

from pathlib import Path

import astropy.units as u

from skyquery_vo import SkyQuery

out = Path("examples/outputs")
out.mkdir(parents=True, exist_ok=True)

client = SkyQuery()
target = client.resolve_target("Pleiades")
results = client.cone_search(target=target, radius=0.1 * u.deg, catalogue="gaia_dr3")

print(results.summary())
print(results.validation_report)

results.export(out / "pleiades.vot", format="votable")
results.save_provenance(out / "provenance.json")
results.save_bundle(out / "pleiades_bundle.zip")
print("wrote", sorted(p.name for p in out.iterdir()))
