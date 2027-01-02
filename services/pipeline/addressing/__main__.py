"""Commands:

    python -m addressing fetch   --area burkina-faso
    python -m addressing run     --area burkina-faso [--district gounghin]
    python -m addressing preview --area burkina-faso --out <empty folder>
    python -m addressing rates <filled-in check list>...

Settings come from the environment: NAVMAP_ENV, NAVMAP_BUILDINGS (folder for the building
files), NAVMAP_PLATFORM_URL (the proprietary database) and NAVMAP_OSM_URL (the
OpenStreetMap database, which is only read).

What these commands print is counts. Names and numbers are never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

import psycopg

from . import footprints
from .area import AddressingError, Area, load_area
from .footprints import FootprintError

AGENT = {"User-Agent": "map-data-client"}


def setting(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise AddressingError(f"{name} is not set")
    return value


def building_file(area: Area, folder: Path) -> Path:
    return folder / area.name / "buildings.parquet"


def fetch(area: Area, folder: Path) -> Path:
    """Downloads the building file named in the area file, checks it, and cuts out the city.
    Nothing is downloaded when the cut-out of exactly that download is already there."""
    source, out = area.footprints, building_file(area, folder)
    try:
        if out.is_file() and footprints.origin(out)[0] == source.sha256:
            return out
    except FootprintError:
        pass  # a cut-out that does not say where it comes from is made again
    download = out.with_name(source.url.rsplit("/", 1)[1])
    if not download.is_file():
        download.parent.mkdir(parents=True, exist_ok=True)
        partial = download.with_name(download.name + ".part")
        with urllib.request.urlopen(urllib.request.Request(source.url, headers=AGENT), timeout=60) as answer, \
                partial.open("wb") as file:
            while block := answer.read(1 << 20):
                file.write(block)
        partial.replace(download)
    if download.stat().st_size != source.bytes or footprints.sha256(download) != source.sha256:
        raise AddressingError(f"{download.name} is not the file named in the area file. Nothing was loaded.")
    footprints.extract(download, source.city_bounds, out)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(prog="addressing", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("fetch", "run", "preview"):
        command = commands.add_parser(name)
        command.add_argument("--area", required=True)
        if name == "run":
            command.add_argument("--district")
        if name == "preview":
            command.add_argument("--out", type=Path, required=True)
    commands.add_parser("rates").add_argument("sheets", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if args.command == "rates":
            from .preview import rates
            for sheet in args.sheets:
                print(f"{sheet.name}: {json.dumps(rates(sheet))}")
            return 0
        area = load_area(args.area)
        if args.command == "fetch":
            out = fetch(area, Path(setting("NAVMAP_BUILDINGS")))
            print(json.dumps({"buildings": footprints.count(out)}))
            return 0
        environment = setting("NAVMAP_ENV")
        platform, osm = setting("NAVMAP_PLATFORM_URL"), setting("NAVMAP_OSM_URL")
        if args.command == "preview":
            from .preview import export_preview
            print(json.dumps(export_preview(platform, osm, environment, area, args.out)))
            return 0
        from .job import run_district
        extracted = building_file(area, Path(setting("NAVMAP_BUILDINGS")))
        for district in ([area.district(args.district)] if args.district else area.districts):
            print(json.dumps(run_district(platform, osm, environment, area, district, extracted).as_dict()))
        return 0
    except psycopg.Error as error:
        # The rest of such a message can show the row, with a name or a number.
        print(f"ERROR: {error.diag.message_primary or str(error).splitlines()[0]}", file=sys.stderr)
        return 1
    except (AddressingError, FootprintError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
