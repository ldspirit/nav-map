"""Builds a new version of an area and switches to it only when every check has passed."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import pack as packs
from .area import Area, MapDataError
from .database import assert_osm_database, import_extract
from .osmread import Counts, data_timestamp, read_extract
from .routing import BIN, build_routing, service_config
from .search import build_search, distance_m
from .tiles import build_tiles, cut_tiles

COUNTRY_MAP, COUNTRY_ROUTING = "map.mbtiles", "routing.tar"
# A new extract may not lose more than this share of any kind of object.
LARGEST_LOSS = 0.10
# Places that the new routing data is tried with. One may be on a closed road; most may not.
ROUTES_TRIED, ROUTES_NEEDED = 5, 3
TIMEOUT_S = 60


def log(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


def md5(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "md5").hexdigest()


def published_md5(text: str) -> str:
    """The checksum in a published .md5 file: 32 hexadecimal digits, then the file's name."""
    found = re.match(r"\s*([0-9a-fA-F]{32})(\s|$)", text)
    if not found:
        raise MapDataError("the published checksum cannot be read")
    return found[1].lower()


def check_md5(path: Path, published: str) -> None:
    if md5(path) != published_md5(published):
        raise MapDataError(f"{path.name} does not match its published checksum")


def download(url: str, folder: Path) -> Path:
    """Downloads the extract, unless the file already here is the published one."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / url.rsplit("/", 1)[1]
    with urllib.request.urlopen(f"{url}.md5", timeout=TIMEOUT_S) as response:
        published = response.read(200).decode("ascii", "replace")
    if target.is_file() and md5(target) == published_md5(published):
        return target
    part = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response, part.open("wb") as file:
        shutil.copyfileobj(response, file, 1 << 20)
    try:
        check_md5(part, published)
    except MapDataError:
        part.unlink()
        raise
    part.replace(target)
    return target


@contextmanager
def only_one(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise MapDataError("another refresh of this area is running") from error
        yield


def current_release(folder: Path) -> Path | None:
    link = folder / "current"
    return link.resolve(strict=True) if link.is_symlink() else None


def check_against_current(current: Path | None, counts: Counts, timestamp: str) -> None:
    if current is None:
        return
    before = json.loads((current / "release.json").read_text(encoding="utf-8"))
    if timestamp < before["data_timestamp"]:
        raise MapDataError(f"the extract is older ({timestamp}) than the current one")
    for name, count in counts.as_dict().items():
        if count < before["counts"][name] * (1 - LARGEST_LOSS):
            raise MapDataError(f"the extract lost too many {name}: {before['counts'][name]} before, {count} now")


def ask_route(routing_tar: Path, work: Path, points: list[tuple[float, float]]) -> float:
    """Length in kilometres of a route computed from one routing archive."""
    config = work / "check.json"
    config.write_text(json.dumps(service_config(routing_tar, 1, work)))
    request = {"locations": [{"lon": lon, "lat": lat} for lon, lat in points], "costing": "auto"}
    result = subprocess.run([BIN / "valhalla_service", config, "route", json.dumps(request)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    try:
        answer = next(line for line in result.stdout.splitlines() if line.startswith('{"trip"'))
        return json.loads(answer)["trip"]["summary"]["length"]
    except (StopIteration, ValueError, KeyError) as error:
        raise MapDataError(f"the new routing data gives no route: {result.stdout[-300:]}") from error


def check_routes(routing: Path, work: Path, start: tuple[float, float], ends: list[tuple[float, float]]) -> None:
    problems = []
    for end in ends:
        try:
            ask_route(routing, work, [start, end])
        except MapDataError as error:
            problems.append(error)
    if len(ends) - len(problems) < ROUTES_NEEDED:
        raise MapDataError(f"{len(problems)} of {len(ends)} routes failed in {routing.name}: {problems[0]}")


def check_result(folder: Path, pack: Path, area: Area, work: Path) -> None:
    """Uses the new files the way a phone would, before anybody depends on them."""
    packs.verify_pack(pack)
    for name in (folder / COUNTRY_MAP, pack / packs.MAP):
        tiles = sqlite3.connect(f"file:{name}?mode=ro", uri=True)
        if "OpenStreetMap" not in tiles.execute(
                "select value from metadata where name = 'attribution'").fetchone()[0]:
            raise MapDataError("the map tiles carry no OpenStreetMap attribution")
        tiles.close()
    places = sqlite3.connect(f"file:{pack / packs.SEARCH}?mode=ro", uri=True).execute(
        "select lon, lat from item where kind = 'place' order by weight desc, id").fetchall()
    far = [at for at in places if 2000 < distance_m(at, area.center) < 10_000][:ROUTES_TRIED]
    if len(far) < ROUTES_TRIED:
        raise MapDataError("the place search is almost empty")
    for routing in (folder / COUNTRY_ROUTING, pack / packs.ROUTING):
        check_routes(routing, work, area.center, far)


def refresh(area: Area, environment: str, data: Path, database_url: str | None,
            file: Path | None = None) -> Path:
    """Returns the folder of the new current version. Any error leaves the current one in use."""
    home = (data / area.name).resolve()
    with only_one(home):
        current = current_release(home)
        # Only one refresh runs at a time, so a build folder found here was left by one that was killed.
        for left in home.glob(".build-*"):
            shutil.rmtree(left, ignore_errors=True)
        pbf = (file or download(area.source_url, home / "source")).resolve()
        published = pbf.with_name(pbf.name + ".md5")
        if file and published.is_file():
            check_md5(pbf, published.read_text())
        if database_url:
            import psycopg
            with psycopg.connect(database_url) as db:
                assert_osm_database(db, environment)
        version = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
        build = home / f".build-{version}"
        try:
            release = build_release(build, area, environment, pbf, version, current, database_url)
            final = home / "releases" / version
            final.parent.mkdir(exist_ok=True)
            build.rename(final)
        except BaseException:
            shutil.rmtree(build, ignore_errors=True)
            raise
        link = home / ".current-new"
        link.unlink(missing_ok=True)
        link.symlink_to(Path("releases") / version)
        os.replace(link, home / "current")  # one step: readers see the old version or the new one
        keep = {final, current}
        for old in (home / "releases").iterdir():
            if old not in keep:
                shutil.rmtree(old)
        log(f"{area.name} {version} is current, pack {release['pack_bytes'] / 1e6:.1f} MB")
        return final


def build_release(build: Path, area: Area, environment: str, pbf: Path, version: str,
                  current: Path | None, database_url: str | None) -> dict:
    work, pack = build / "work", build / "pack"
    for folder in (work, pack):
        folder.mkdir(parents=True)
    seconds: dict[str, float] = {}

    @contextmanager
    def step(name: str):
        log(name)
        started = time.monotonic()
        yield
        seconds[name] = round(time.monotonic() - started, 1)

    with step("read"):
        timestamp = data_timestamp(pbf)
        counts = read_extract(pbf, work / "extract.sqlite")
        check_against_current(current, counts, timestamp)
    digest = packs.sha256(pbf)
    with step("routing"):
        build_routing(pbf, area, work, build / COUNTRY_ROUTING, pack / packs.ROUTING)
    with step("tiles"):
        build_tiles(pbf, work, build / COUNTRY_MAP)
        cut_tiles(build / COUNTRY_MAP, area, pack / packs.MAP)
    with step("search"):
        items = build_search(work / "extract.sqlite", area, pack / packs.SEARCH)
    manifest = packs.write_manifest(pack, area, version, timestamp, digest)
    with step("check"):
        check_result(build, pack, area, work)
    if database_url:
        # Last, so that the database only changes when everything else is ready.
        with step("database"):
            import_extract(database_url, environment, area.name, area.source_url, digest, timestamp,
                           work / "extract.sqlite")
    shutil.rmtree(work)
    release = {"area": area.name, "version": version, "data_timestamp": timestamp, "source_sha256": digest,
               "counts": counts.as_dict(), "search_items": items, "pack_bytes": manifest["bytes"],
               "imported_to_database": bool(database_url), "seconds": seconds}
    (build / "release.json").write_text(json.dumps(release, indent=1), encoding="utf-8")
    return release
