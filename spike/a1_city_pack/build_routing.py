"""Spike test A1 (routing part): build a Valhalla routing tileset and time routes.

Throwaway spike code. It measures on the machine it runs on (a CI runner or a
laptop), not on a phone. Phone measurements are test A3 and A8.

Usage:
    python build_routing.py <clipped.osm.pbf> <out_dir> \
        --bbox MIN_LON,MIN_LAT,MAX_LON,MAX_LAT [--routes 30] [--seed 1]

Writes <out_dir>/routing_report.json and prints a Markdown summary.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import subprocess
import sys
import tarfile
import time
from pathlib import Path


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def build_tiles(pbf: Path, out: Path) -> tuple[Path, Path, float]:
    from valhalla import get_config

    tile_dir = out / "valhalla_tiles"
    tile_tar = out / "valhalla_tiles.tar"
    tile_dir.mkdir(parents=True, exist_ok=True)
    # Routes are read from the tile directory; the tar is only built to measure size.
    config = get_config(tile_extract="", tile_dir=str(tile_dir), verbose=False)
    config_path = out / "valhalla.json"
    config_path.write_text(json.dumps(config, indent=2))

    started = time.monotonic()
    # pyvalhalla 3.9.3 documents a --quiet option but rejects it, so the build
    # output goes to a log file instead.
    with open(out / "valhalla_build.log", "w") as log:
        subprocess.run(
            [sys.executable, "-m", "valhalla", "valhalla_build_tiles",
             "-c", str(config_path), str(pbf)],
            check=True, stdout=log, stderr=subprocess.STDOUT,
        )
    seconds = time.monotonic() - started

    # A plain tar of the tile directory, to measure what a phone would download.
    with tarfile.open(tile_tar, "w") as tar:
        for f in sorted(tile_dir.rglob("*.gph")):
            tar.add(f, arcname=str(f.relative_to(tile_dir)))
    return config_path, tile_tar, seconds


def time_routes(config_path: Path, bbox: tuple[float, float, float, float],
                count: int, seed: int, costing: str) -> dict:
    from valhalla import Actor

    actor = Actor(str(config_path))
    rng = random.Random(seed)
    min_lon, min_lat, max_lon, max_lat = bbox
    # Stay in the inner half of the box so most points fall in the built-up area.
    pad_lon, pad_lat = (max_lon - min_lon) / 4, (max_lat - min_lat) / 4

    def point():
        return {"lon": rng.uniform(min_lon + pad_lon, max_lon - pad_lon),
                "lat": rng.uniform(min_lat + pad_lat, max_lat - pad_lat)}

    times_ms, lengths_km, failures = [], [], 0
    reasons: dict[str, int] = {}
    for _ in range(count):
        request = {"locations": [point(), point()], "costing": costing,
                   "units": "kilometers", "directions_options": {"language": "fr-FR"}}
        started = time.perf_counter()
        try:
            result = actor.route(request)
        except Exception as error:  # no route, or a point too far from any road
            failures += 1
            reason = str(error)[:160]
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        times_ms.append((time.perf_counter() - started) * 1000)
        lengths_km.append(result["trip"]["summary"]["length"])

    report = {"costing": costing, "requested": count, "succeeded": len(times_ms),
              "failed": failures, "failure_reasons": reasons}
    if times_ms:
        ordered = sorted(times_ms)
        report.update({
            "median_ms": round(statistics.median(ordered), 2),
            "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 2),
            "max_ms": round(ordered[-1], 2),
            "median_route_km": round(statistics.median(lengths_km), 2),
            "longest_route_km": round(max(lengths_km), 2),
        })
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pbf", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bbox", required=True)
    parser.add_argument("--routes", type=int, default=30)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    bbox = tuple(float(v) for v in args.bbox.split(","))
    if len(bbox) != 4:
        parser.error("--bbox needs four comma-separated numbers")
    args.out.mkdir(parents=True, exist_ok=True)

    config_path, tile_tar, build_seconds = build_tiles(args.pbf, args.out)
    tile_dir = args.out / "valhalla_tiles"
    report = {
        "input_pbf_bytes": args.pbf.stat().st_size,
        "tile_build_seconds": round(build_seconds, 1),
        "tile_files": sum(1 for _ in tile_dir.rglob("*.gph")),
        "tile_dir_bytes": dir_size(tile_dir),
        "tile_tar_bytes": tile_tar.stat().st_size,
        "routes": [
            time_routes(config_path, bbox, args.routes, args.seed, "auto"),
            time_routes(config_path, bbox, args.routes, args.seed, "motorcycle"),
            time_routes(config_path, bbox, args.routes, args.seed, "motor_scooter"),
            time_routes(config_path, bbox, args.routes, args.seed, "pedestrian"),
        ],
    }
    (args.out / "routing_report.json").write_text(json.dumps(report, indent=2))

    mb = lambda b: f"{b / 1_048_576:.1f} MB"
    print("### Routing tileset (measured on this machine, not on a phone)\n")
    print("| Measure | Value |")
    print("| --- | --- |")
    print(f"| Clipped OpenStreetMap extract | {mb(report['input_pbf_bytes'])} |")
    print(f"| Tile build time | {report['tile_build_seconds']} s |")
    print(f"| Routing tile files | {report['tile_files']} |")
    print(f"| Routing tileset size (tar) | {mb(report['tile_tar_bytes'])} |")
    print("\n| Costing | Routes ok / asked | Median time | 95th percentile | Median length | Longest |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r in report["routes"]:
        if r["succeeded"]:
            print(f"| {r['costing']} | {r['succeeded']} / {r['requested']} | {r['median_ms']} ms | "
                  f"{r['p95_ms']} ms | {r['median_route_km']} km | {r['longest_route_km']} km |")
        else:
            print(f"| {r['costing']} | 0 / {r['requested']} | - | - | - | - |")
    failures = [(r["costing"], reason, n) for r in report["routes"]
                for reason, n in r["failure_reasons"].items()]
    if failures:
        print("\n| Costing | Failures | Reason reported by Valhalla |")
        print("| --- | --- | --- |")
        for costing, reason, n in failures:
            print(f"| {costing} | {n} | {reason} |")


if __name__ == "__main__":
    main()
