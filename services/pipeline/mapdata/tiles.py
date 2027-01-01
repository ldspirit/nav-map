"""Base map tiles in the OpenMapTiles schema, from OpenStreetMap only.

Planetiler normally also downloads Natural Earth and two other files. They are replaced by
empty files, so nothing but the extract can reach a tile. They only matter for oceans and
for zoom levels below 6, which are not built.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
import struct
import subprocess
import zipfile
from pathlib import Path

import pyarrow
import pyarrow.parquet

from .area import Area, MapDataError

MIN_ZOOM, MAX_ZOOM = 6, 14
POINT, LINE, POLYGON = 1, 3, 5
NATURAL_EARTH = {
    "10m_admin_0_boundary_lines_land": LINE, "10m_admin_0_countries": POLYGON,
    "10m_admin_1_states_provinces": POLYGON, "10m_admin_1_states_provinces_lines": LINE,
    "10m_populated_places": POINT, "10m_antarctic_ice_shelves_polys": POLYGON,
    "10m_geography_marine_polys": POLYGON, "10m_glaciated_areas": POLYGON, "10m_lakes": POLYGON,
    "10m_ocean": POLYGON, "50m_admin_0_boundary_lines_land": LINE, "50m_urban_areas": POLYGON,
    "50m_antarctic_ice_shelves_polys": POLYGON, "50m_glaciated_areas": POLYGON, "50m_lakes": POLYGON,
    "50m_ocean": POLYGON, "50m_rivers_lake_centerlines": LINE, "110m_admin_0_boundary_lines_land": LINE,
    "110m_glaciated_areas": POLYGON, "110m_lakes": POLYGON, "110m_ocean": POLYGON,
    "110m_rivers_lake_centerlines": LINE,
}


def planetiler_path() -> Path:
    path = os.environ.get("NAVMAP_PLANETILER")
    if not path or not Path(path).is_file():
        raise MapDataError("the tile builder is missing: run scripts/setup.sh and source scripts/env.sh")
    return Path(path)


def write_empty_sources(folder: Path) -> None:
    earth = folder / "natural_earth"
    earth.mkdir(parents=True)
    # A dBASE table with one text column and no rows.
    table = (struct.pack("<B3BIHH20x", 3, 126, 1, 1, 0, 65, 11) + b"name".ljust(11, b"\0") + b"C"
             + bytes(4) + bytes([10, 0]) + bytes(14) + b"\r\x1a")
    for name, shape in NATURAL_EARTH.items():
        header = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, 50) + struct.pack("<2i8d", 1000, shape, *[0.0] * 8)
        with zipfile.ZipFile(earth / f"ne_{name}.zip", "w") as archive:
            archive.writestr(f"ne_{name}.shp", header)
            archive.writestr(f"ne_{name}.shx", header)
            archive.writestr(f"ne_{name}.dbf", table)
    for name, kind in {"water_polygons": "Polygon", "lake_centerline": "LineString"}.items():
        geo = {"version": "1.1.0", "primary_column": "geometry",
               "columns": {"geometry": {"encoding": "WKB", "geometry_types": [kind]}}}
        schema = pyarrow.schema([("geometry", pyarrow.binary()), ("OSM_ID", pyarrow.int64())],
                                metadata={"geo": json.dumps(geo)})
        pyarrow.parquet.ParquetWriter(folder / f"{name}.parquet", schema).close()


def build_tiles(pbf: Path, work: Path, out: Path) -> None:
    sources = work / "no-other-sources"
    write_empty_sources(sources)
    log = work / "tiles.log"
    with log.open("wb") as output:
        result = subprocess.run(
            [planetiler_path(), "openmaptiles", f"--osm-path={pbf}", f"--output={out}", "--offline",
             "--boundary-osm-only", f"--minzoom={MIN_ZOOM}", f"--maxzoom={MAX_ZOOM}", "--languages=fr,en",
             f"--natural-earth-path={sources}/natural_earth",
             f"--water-polygons-path={sources}/water_polygons.parquet",
             f"--lake-centerlines-path={sources}/lake_centerline.parquet", f"--tmpdir={work}/tiles-tmp"],
            stdin=subprocess.DEVNULL, stdout=output, stderr=output)
    if result.returncode != 0:
        raise MapDataError(f"the tile build failed: {log.read_text(errors='replace')[-600:]}")


def tile_range(bounds: tuple[float, float, float, float], zoom: int) -> tuple[int, int, int, int]:
    """Columns and rows that touch the bounds, with rows counted from the south as in MBTiles."""
    west, south, east, north = bounds
    size = 2 ** zoom

    def column(lon: float) -> int:
        return int((lon + 180) / 360 * size)

    def row(lat: float) -> int:
        from_north = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size
        return size - 1 - int(from_north)

    return column(west), column(east), row(south), row(north)


def cut_tiles(country: Path, area: Area, out: Path) -> None:
    """Copies the tiles that touch the pack's bounds into their own file."""
    db = sqlite3.connect(out)
    db.executescript("""
        create table metadata (name text primary key, value text);
        create table tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob,
          primary key (zoom_level, tile_column, tile_row)) without rowid;
    """)
    db.execute("attach ? as country", (f"{country}",))
    db.execute("insert into metadata select name, value from country.metadata")
    for name, value in {"name": area.title, "bounds": ",".join(map(str, area.bounds)),
                        "center": f"{area.center[0]},{area.center[1]},12"}.items():
        db.execute("insert or replace into metadata values (?, ?)", (name, value))
    for zoom in range(MIN_ZOOM, MAX_ZOOM + 1):
        db.execute("""insert into tiles select zoom_level, tile_column, tile_row, tile_data
            from country.tiles where zoom_level = ? and tile_column between ? and ?
              and tile_row between ? and ?""", (zoom, *tile_range(area.bounds, zoom)))
    db.commit()
    db.execute("detach country")
    db.execute("vacuum")
    db.close()
