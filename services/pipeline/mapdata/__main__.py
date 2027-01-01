"""Commands:

    python -m mapdata refresh --area burkina-faso [--file extract.osm.pbf] [--without-database]
    python -m mapdata serve   --area burkina-faso [--port N]
    python -m mapdata serve   --pack <folder>     [--port N]
    python -m mapdata export  --area burkina-faso --out <empty folder>
    python -m mapdata verify  <pack folder>

Settings come from the environment: NAVMAP_ENV, NAVMAP_DATA (folder for versions) and
NAVMAP_OSM_IMPORT_URL (the OpenStreetMap database, never the proprietary one).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .area import MapDataError, load_area
from .pack import verify_pack


def setting(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise MapDataError(f"{name} is not set")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(prog="mapdata", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("refresh")
    build.add_argument("--area", required=True)
    build.add_argument("--file", type=Path)
    build.add_argument("--without-database", action="store_true")
    page = commands.add_parser("serve")
    source = page.add_mutually_exclusive_group(required=True)
    source.add_argument("--area")
    source.add_argument("--pack", type=Path)
    page.add_argument("--port", type=int, default=0, help="default: any free port")
    static = commands.add_parser("export")
    static.add_argument("--area", required=True)
    static.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("pack", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            manifest = verify_pack(args.pack)
            print(f"{manifest['title']} {manifest['version']}: complete, {manifest['bytes'] / 1e6:.1f} MB")
            return 0
        if args.command == "serve":
            from .serve import serve
            pack = args.pack or Path(setting("NAVMAP_DATA")) / args.area / "current" / "pack"
            return serve(pack, args.port)
        if args.command == "export":
            from .serve import export_page
            export_page(Path(setting("NAVMAP_DATA")) / args.area / "current" / "pack", args.out)
            return 0
        from .refresh import refresh
        environment = setting("NAVMAP_ENV")
        url = None if args.without_database else setting("NAVMAP_OSM_IMPORT_URL")
        refresh(load_area(args.area, environment), environment, Path(setting("NAVMAP_DATA")), url, args.file)
        return 0
    except (MapDataError, OSError, subprocess.SubprocessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
