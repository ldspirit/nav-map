"""Spike: find real Ouagadougou landmarks in OpenStreetMap and route between them.

Throwaway spike code. Uses the tiles built by build_routing.py.

Usage:
    python -I landmark_routes.py <extract.osm.pbf> <valhalla.json> <out_dir>

Writes <out_dir>/landmark_routes.json and prints a Markdown summary.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import time
import unicodedata
from pathlib import Path

import osmium

BOX = (-1.72, 12.22, -1.33, 12.52)  # the spike A1 box
BOBO = {"lon": -4.2979, "lat": 11.1771}  # centre of Bobo-Dioulasso

# Search words for public landmarks. Every word must appear in the name.
LANDMARKS = {
    "Joseph Ki-Zerbo University": ["universite", "ki", "zerbo"],
    "Yalgado Ouedraogo hospital": ["yalgado"],
    "Stade du 4 Aout": ["stade", "4", "aout"],
    "Central market": ["grand", "marche"],
    "Cathedral": ["cathedrale"],
    "National museum": ["musee", "national"],
    "Thomas Sankara memorial": ["memorial", "sankara"],
    "National heroes monument, Ouaga 2000": ["heros", "nationaux"],
    "Gounghin market": ["marche", "gounghin"],
    "Nioko 2 market": ["marche", "nioko", "2"],
    "United Nations roundabout": ["rond", "point", "nations"],
    "SIAO": ["siao"],
}
AIRPORT = "International airport"  # matched on its terminal, not its name: the name is on the perimeter


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", plain(text)))


def in_box(lon: float, lat: float) -> bool:
    return BOX[0] <= lon <= BOX[2] and BOX[1] <= lat <= BOX[3]


def find_landmarks(pbf: Path) -> dict[str, dict]:
    """First choice: a named area (way). Otherwise a node. Shortest name wins."""
    best: dict[str, tuple] = {}
    for obj in osmium.FileProcessor(str(pbf)).with_locations():
        name = obj.tags.get("name", "")
        terminal = obj.tags.get("aeroway") == "terminal"
        if not (name or terminal) or "highway" in obj.tags or obj.is_relation():
            continue
        if obj.is_node():
            lon, lat, rank = obj.lon, obj.lat, 1
        else:
            points = [n.location for n in obj.nodes if n.location.valid()]
            if not points:
                continue
            lon = sum(p.lon for p in points) / len(points)
            lat = sum(p.lat for p in points) / len(points)
            rank = 0
        if not in_box(lon, lat):
            continue
        have = words(name)
        matches = [label for label, needed in LANDMARKS.items() if all(w in have for w in needed)]
        for label in matches + [AIRPORT] * terminal:
            key = (rank, len(name), obj.id)
            if label not in best or key < best[label][0]:
                best[label] = (key, {"name": name, "lon": lon, "lat": lat})
    return {label: value for label, (_, value) in best.items()}


def crow_km(a: dict, b: dict) -> float:
    lat = math.radians((a["lat"] + b["lat"]) / 2)
    dx = math.radians(b["lon"] - a["lon"]) * math.cos(lat)
    dy = math.radians(b["lat"] - a["lat"])
    return 6371.0 * math.hypot(dx, dy)


def decode(shape: str) -> list[tuple[float, float]]:
    """Valhalla encoded polyline, six decimals, as (lon, lat)."""
    points, lat, lon, i = [], 0, 0, 0
    while i < len(shape):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(shape[i]) - 63
                i += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lon / 1e6, lat / 1e6))
    return points


def route(actor, label: str, a: dict, b: dict) -> dict:
    request = {"locations": [{"lon": p["lon"], "lat": p["lat"]} for p in (a, b)],
               "costing": "auto", "units": "kilometers",
               "directions_options": {"language": "fr-FR"}}
    started = time.perf_counter()
    try:
        trip = actor.route(request)["trip"]
    except Exception as error:
        return {"route": label, "found": False, "reason": str(error)[:160]}
    ms = (time.perf_counter() - started) * 1000
    leg = trip["legs"][0]
    shape = decode(leg["shape"])
    ends = [{"lon": p[0], "lat": p[1]} for p in (shape[0], shape[-1])]
    gaps = [crow_km({"lon": p[0], "lat": p[1]}, {"lon": q[0], "lat": q[1]}) * 1000
            for p, q in zip(shape, shape[1:])]
    drawn = sum(gaps) / 1000
    km = trip["summary"]["length"]
    return {
        "route": label, "found": True, "km": round(km, 2),
        "minutes": round(trip["summary"]["time"] / 60, 1),
        "detour_ratio": round(km / max(crow_km(a, b), 0.001), 2),
        "ms": round(ms, 1),
        "start_off_road_m": round(crow_km(a, ends[0]) * 1000),
        "end_off_road_m": round(crow_km(b, ends[1]) * 1000),
        "drawn_minus_stated_percent": round(100 * (drawn - km) / km, 2) if km else None,
        "instructions": [m["instruction"] for m in leg["maneuvers"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pbf", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    from valhalla import Actor

    found = find_landmarks(args.pbf)
    labels = [name for name in [AIRPORT, *LANDMARKS] if name in found]
    actor = Actor(str(args.config))
    results = [route(actor, f"{a} - {b}", found[a], found[b])
               for i, a in enumerate(labels) for b in labels[i + 1:]]
    bobo = route(actor, f"{labels[0]} - Bobo-Dioulasso", found[labels[0]], BOBO)
    report = {"landmarks": found, "missing": [n for n in [AIRPORT, *LANDMARKS] if n not in found],
              "routes": results, "bobo": bobo}
    (args.out / "landmark_routes.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")

    ok = [r for r in results if r["found"]]
    print(f"Landmarks found: {len(found)} of {len(LANDMARKS) + 1}; missing: {report['missing']}")
    for label in labels:
        place = found[label]
        print(f"- {label}: {place['name']} ({place['lon']:.4f}, {place['lat']:.4f})")
    print(f"Routes found: {len(ok)} of {len(results)}")
    for key in ("km", "detour_ratio", "ms", "start_off_road_m", "end_off_road_m",
                "drawn_minus_stated_percent"):
        values = sorted(r[key] for r in ok)
        print(f"- {key}: median {statistics.median(values)}, lowest {values[0]}, highest {values[-1]}")
    speeds = [r["km"] / (r["minutes"] / 60) for r in ok if r["minutes"]]
    print(f"- average speed km/h: median {statistics.median(speeds):.0f}")
    print("Bobo:", {k: v for k, v in bobo.items() if k != "instructions"})
    print("Largest detours:", [(r["route"], r["detour_ratio"])
                               for r in sorted(ok, key=lambda r: -r["detour_ratio"])[:4]])


if __name__ == "__main__":
    main()
