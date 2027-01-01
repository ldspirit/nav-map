"""The area to build is a setting: one JSON file per area in areas/."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

AREAS = Path(__file__).parent / "areas"


class MapDataError(Exception):
    """Something is wrong with the input or the result. The current version stays in use."""


@dataclass(frozen=True)
class Area:
    name: str
    environments: tuple[str, ...]
    source_url: str
    instruction_language: str
    pack_name: str
    title: str
    bounds: tuple[float, float, float, float]  # west, south, east, north
    center: tuple[float, float]
    samples: tuple[str, ...]  # searches whose first result gets a sample route on the static page

    def contains(self, lon: float, lat: float) -> bool:
        west, south, east, north = self.bounds
        return west <= lon <= east and south <= lat <= north


def load_area(name: str, environment: str) -> Area:
    path = AREAS / f"{name}.json"
    if not re.fullmatch(r"[a-z][a-z-]*", name) or not path.is_file():
        raise MapDataError(f"unknown area: {name}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    pack = raw["pack"]
    area = Area(name, tuple(raw["environments"]), raw["source_url"], raw["instruction_language"],
                pack["name"], pack["title"], tuple(pack["bounds"]), tuple(pack["center"]),
                tuple(pack["samples"]))
    if environment not in area.environments:
        raise MapDataError(f"area {name} is not allowed in the {environment} environment")
    if not area.contains(*area.center):
        raise MapDataError(f"area {name}: the centre is outside the bounds")
    return area
