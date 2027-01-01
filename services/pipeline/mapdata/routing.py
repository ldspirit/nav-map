"""Valhalla routing data for the whole extract, and the part of it that one pack needs."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import valhalla
from valhalla import get_config

from .area import Area, MapDataError

BIN = Path(valhalla.__file__).parent / "bin"


def run(command: list[str], log: Path) -> None:
    with log.open("ab") as output:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=output, stderr=output)
    if result.returncode != 0:
        tail = log.read_text(errors="replace")[-600:]
        raise MapDataError(f"{Path(command[0]).name} failed with code {result.returncode}: {tail}")


def build_routing(pbf: Path, area: Area, work: Path, country: Path, pack: Path) -> None:
    tiles = work / "routing"
    tiles.mkdir(parents=True)
    config = get_config(tile_dir=str(tiles), tile_extract="", verbose=False)
    log = work / "routing.log"

    def write_config(target: Path) -> str:
        config["mjolnir"]["tile_extract"] = str(target)
        path = work / "routing.json"
        path.write_text(json.dumps(config))
        return str(path)

    run([str(BIN / "valhalla_build_tiles"), "-c", write_config(country), str(pbf)], log)
    extract = [str(Path(sys.executable).parent / "valhalla_build_extract"), "-O", "-c"]
    run([*extract, write_config(country)], log)
    # Whole routing tiles around the city, so roads leading out of it stay complete.
    run([*extract, write_config(pack), "-b=" + ",".join(map(str, area.bounds))], log)


def service_config(routing_tar: Path, port: int, sockets: Path) -> dict:
    """Settings of the local routing service. It reads one archive and serves this machine only."""
    config = get_config(tile_extract=str(routing_tar), tile_dir="", verbose=False)
    config["mjolnir"].pop("tile_dir", None)
    config["httpd"]["service"].update(  # the default listens on every network interface
        listen=f"tcp://127.0.0.1:{port}", drain_seconds=1,
        loopback=f"ipc://{sockets}/loopback", interrupt=f"ipc://{sockets}/interrupt")
    for part in ("loki", "thor", "odin"):
        config[part]["service"]["proxy"] = f"ipc://{sockets}/{part}"
    config["loki"]["actions"] = ["route", "status"]
    return config
