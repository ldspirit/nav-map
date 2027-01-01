"""Building outlines from Google Open Buildings, version 3 (CC BY 4.0).

The dataset comes as large files of one row per building. `extract` copies the rows of one
area into a small file; everything else reads that file.
"""

from __future__ import annotations

import datetime
import hashlib
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv
import pyarrow.parquet

SOURCE = "open_buildings"
LICENCE = "CC-BY-4.0"
DATASET = "open-buildings-v3"
#: The columns of the files without a header row.
COLUMNS = {"latitude": pa.float64(), "longitude": pa.float64(), "area_in_meters": pa.float64(),
           "confidence": pa.float64(), "geometry": pa.string(), "full_plus_code": pa.string()}

Bounds = tuple[float, float, float, float]  # west, south, east, north


class FootprintError(Exception):
    """The building file is not what was expected."""


@dataclass(frozen=True)
class Footprint:
    ref: str  # the building's identifier in the dataset
    lon: float
    lat: float
    area_m2: float
    confidence: float
    wkt: str


def inside(table: pa.Table | pa.RecordBatch, bounds: Bounds):
    west, south, east, north = bounds
    lon, lat = table["longitude"], table["latitude"]
    return pc.and_(pc.and_(pc.greater_equal(lon, west), pc.less_equal(lon, east)),
                   pc.and_(pc.greater_equal(lat, south), pc.less_equal(lat, north)))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def extract(source: Path, bounds: Bounds, out: Path) -> int:
    """Copies the buildings whose centre is inside the bounds. Returns how many.

    The small file remembers which download it came from and on which day that was obtained.
    """
    options = pyarrow.csv.ReadOptions(column_names=list(COLUMNS), block_size=64 << 20)
    try:
        reader = pyarrow.csv.open_csv(source, read_options=options,
                                      convert_options=pyarrow.csv.ConvertOptions(column_types=COLUMNS))
        kept = [batch.filter(inside(batch, bounds)) for batch in reader]
    except (pa.ArrowInvalid, OSError) as error:
        raise FootprintError(f"{source.name} cannot be read: {error}") from error
    table = pa.Table.from_batches(kept, schema=pa.schema(list(COLUMNS.items())))
    table = table.sort_by([("full_plus_code", "ascending"), ("longitude", "ascending"), ("latitude", "ascending")])
    obtained = datetime.datetime.fromtimestamp(source.stat().st_mtime, datetime.timezone.utc).date()
    table = table.replace_schema_metadata({"source_sha256": sha256(source), "obtained_on": obtained.isoformat()})
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.name + ".part")
    pyarrow.parquet.write_table(table, partial)
    partial.replace(out)
    return table.num_rows


def origin(extracted: Path) -> tuple[str, datetime.date]:
    """The checksum of the download an extracted file came from, and the day it was obtained."""
    metadata = pyarrow.parquet.read_schema(extracted).metadata or {}
    try:
        return metadata[b"source_sha256"].decode(), datetime.date.fromisoformat(metadata[b"obtained_on"].decode())
    except (KeyError, ValueError) as error:
        raise FootprintError(f"{extracted.name} does not say where it comes from") from error


def count(extracted: Path) -> int:
    return pyarrow.parquet.read_metadata(extracted).num_rows


def read(extracted: Path, bounds: Bounds, least_confidence: float = 0.0) -> list[Footprint]:
    """The buildings of an extracted file inside the bounds, in a fixed order.

    The dataset identifies a building by the code of its centre. A few centres share a code,
    so the position is part of the identifier.
    """
    table = pyarrow.parquet.read_table(extracted)
    table = table.filter(pc.and_(inside(table, bounds), pc.greater_equal(table["confidence"], least_confidence)))
    return [Footprint(f"{DATASET}:{row['full_plus_code']}:{row['latitude']:.7f},{row['longitude']:.7f}",
                      row["longitude"], row["latitude"], row["area_in_meters"], row["confidence"], row["geometry"])
            for row in table.to_pylist()]
