"""Where addresses are generated: one JSON file per country in areas/."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

AREAS = Path(__file__).parent / "areas"
Bounds = tuple[float, float, float, float]  # west, south, east, north

ROAD_REACH_M = 2000.0  # roads this far round a district are read, so that its streets are whole
NAME_REACH_M = 8000.0  # street names are read further: one must be unique within 5 km of a street


class AddressingError(Exception):
    """The run cannot go on. Nothing of it is stored."""


@dataclass(frozen=True)
class District:
    key: str
    name: str
    bounds: Bounds
    theme: str
    position: str  # where the outline comes from, shown with the test data


@dataclass(frozen=True)
class FootprintSource:
    dataset: str
    licence: str
    url: str
    sha256: str
    bytes: int
    least_confidence: float
    city_bounds: Bounds


@dataclass(frozen=True)
class Area:
    name: str
    country: str
    language: str
    osm_area: str
    projection: str
    footprints: FootprintSource
    districts: tuple[District, ...]

    def district(self, key: str) -> District:
        for district in self.districts:
            if district.key == key:
                return district
        raise AddressingError(f"unknown district: {key}")


def widened(bounds: Bounds, metres: float) -> Bounds:
    west, south, east, north = bounds
    d_lat = metres / 111_320
    d_lon = metres / (111_320 * math.cos(math.radians((south + north) / 2)))
    return west - d_lon, south - d_lat, east + d_lon, north + d_lat


def overlap(one: Bounds, other: Bounds) -> bool:
    return one[0] <= other[2] and other[0] <= one[2] and one[1] <= other[3] and other[1] <= one[3]


def load_area(name: str) -> Area:
    path = AREAS / f"{name}.json"
    if not re.fullmatch(r"[a-z][a-z-]*", name) or not path.is_file():
        raise AddressingError(f"unknown area: {name}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    source = raw["footprints"]
    districts = tuple(District(d["key"], d["name"], tuple(d["bounds"]), d["theme"], d["position"])
                      for d in raw["districts"])
    for district in districts:
        west, south, east, north = district.bounds
        if not (re.fullmatch(r"[a-z][a-z0-9-]*", district.key) and west < east and south < north):
            raise AddressingError(f"district {district.key}: the key or the bounds are wrong")
        for other in districts:
            # Two runs that each see another part of one road would measure it differently (ADR 0013).
            if other is not district and overlap(widened(district.bounds, ROAD_REACH_M),
                                                 widened(other.bounds, ROAD_REACH_M)):
                raise AddressingError(f"{district.key} and {other.key} are too close to be numbered apart")
    return Area(name, raw["country"], raw["language"], raw["osm_area"], raw["projection"],
                FootprintSource(source["dataset"], source["licence"], source["url"], source["sha256"],
                                source["bytes"], source["least_confidence"], tuple(source["city_bounds"])),
                districts)
