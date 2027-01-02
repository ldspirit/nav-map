"""Makes the private preview from databases that exist only meanwhile (scripts/address-preview.sh).

    python tests/make_preview.py <extract.osm.pbf> <buildings.parquet> <empty folder>

Nothing of it is kept but the export: no number is stored anywhere for real use.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from addressing.area import load_area
from addressing.preview import export_preview
from m04_tools import TEST_ATTACH_M, TEST_CONFIDENCE, change_settings, fresh_databases, load_extract, run_districts

pbf, buildings, out = map(Path, sys.argv[1:])
urls = fresh_databases()
with tempfile.TemporaryDirectory(dir=out.parent) as work:
    load_extract(urls, pbf, Path(work))
change_settings(urls, TEST_CONFIDENCE, TEST_ATTACH_M, "labelled test data for the private preview")
for key, summary in run_districts(urls, buildings).items():
    print(key, json.dumps(summary.as_dict()))
print(json.dumps(export_preview(urls["platformApp"], urls["app"], "testing", load_area("burkina-faso"), out)))
