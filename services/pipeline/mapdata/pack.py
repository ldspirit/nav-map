"""The offline pack of a city: map tiles, routing data and place search, with a manifest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .area import Area, MapDataError

FORMAT = 1
MAP, ROUTING, SEARCH, MANIFEST = "map.mbtiles", "routing.tar", "search.sqlite", "manifest.json"
FILES = (MAP, ROUTING, SEARCH)
LICENCES = [
    {"part": "data", "licence": "ODbL 1.0", "attribution": "© OpenStreetMap contributors",
     "url": "https://www.openstreetmap.org/copyright"},
    {"part": "tile schema", "licence": "CC BY 4.0", "attribution": "© OpenMapTiles",
     "url": "https://openmaptiles.org"},
]


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_manifest(folder: Path, area: Area, version: str, data_timestamp: str, source_sha256: str) -> dict:
    files = [{"name": name, "bytes": (folder / name).stat().st_size, "sha256": sha256(folder / name)}
             for name in FILES]
    manifest = {
        "format": FORMAT, "area": area.name, "pack": area.pack_name, "title": area.title,
        "version": version, "data_timestamp": data_timestamp, "source_sha256": source_sha256,
        "instruction_language": area.instruction_language, "bounds": area.bounds,
        "center": area.center, "samples": area.samples, "licences": LICENCES, "bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


def verify_pack(folder: Path) -> dict:
    """Returns the manifest if every file is present, complete and unchanged."""
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        listed = {f["name"]: (f["bytes"], f["sha256"]) for f in manifest["files"]}
        version_ok = manifest["format"] == FORMAT
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise MapDataError(f"the pack has no readable manifest: {error}") from error
    if not version_ok:
        raise MapDataError(f"pack format {manifest['format']} is not supported")
    present = {path.name for path in folder.iterdir()} - {MANIFEST}
    if set(listed) != set(FILES) or present != set(FILES):
        raise MapDataError(f"the pack must hold exactly {', '.join(FILES)}; found {sorted(present)}")
    for name, (size, digest) in listed.items():
        path = folder / name
        if path.stat().st_size != size or sha256(path) != digest:
            raise MapDataError(f"the pack is damaged: {name} does not match its manifest")
    return manifest
