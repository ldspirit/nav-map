"""The offline pack of a city: map tiles, routing data and place search, with a manifest."""

from __future__ import annotations

import hashlib
import json
import re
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


# The attribution becomes a link in the page, and the manifest is not signed (ADR 0012).
PLAIN_TEXT = re.compile(r"[^<>&\"']{1,100}")
WEB_ADDRESS = re.compile(r"https://[A-Za-z0-9._/-]{1,200}")


def check_facts(manifest: dict) -> None:
    """The fields that the page and the commands read are all there and of the right kind."""
    def numbers(value: object, count: int) -> bool:
        return (isinstance(value, list) and len(value) == count
                and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in value))

    try:
        texts = [manifest[key] for key in ("title", "version", "data_timestamp", "instruction_language")]
        bounds, center, licences = manifest["bounds"], manifest["center"], manifest["licences"]
        complete = (
            all(isinstance(text, str) and text for text in texts)
            and numbers(bounds, 4) and bounds[0] < bounds[2] and bounds[1] < bounds[3]
            and numbers(center, 2) and bounds[0] <= center[0] <= bounds[2] and bounds[1] <= center[1] <= bounds[3]
            and numbers([manifest["bytes"]], 1)
            and isinstance(manifest["samples"], list) and all(isinstance(s, str) for s in manifest["samples"])
            and isinstance(licences, list) and len(licences) > 0
            and all(PLAIN_TEXT.fullmatch(one["attribution"]) and WEB_ADDRESS.fullmatch(one["url"]) for one in licences))
    except (KeyError, TypeError):
        complete = False
    if not complete:
        raise MapDataError("the pack's manifest is not complete")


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
    check_facts(manifest)
    present = {path.name for path in folder.iterdir()} - {MANIFEST}
    if set(listed) != set(FILES) or present != set(FILES):
        raise MapDataError(f"the pack must hold exactly {', '.join(FILES)}; found {sorted(present)}")
    for name, (size, digest) in listed.items():
        path = folder / name
        if path.stat().st_size != size or sha256(path) != digest:
            raise MapDataError(f"the pack is damaged: {name} does not match its manifest")
    return manifest
