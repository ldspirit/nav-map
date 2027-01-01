"""Helpers for the acceptance tests of milestone 2. Only the standard library, so that the
offline test can use them too."""

from __future__ import annotations

import contextlib
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "ouagadougou.json").read_text(encoding="utf-8"))
LANDMARKS = FIXTURE["landmarks"]
#: Twenty routes: from each landmark to the next one, and from the last to the first.
ROUTES = list(zip(LANDMARKS, LANDMARKS[1:] + LANDMARKS[:1]))
#: How the French instructions of Valhalla 3.9 begin.
FRENCH = re.compile(
    r"^(Conduisez|Marchez|Tournez|Prenez|Continuez|Entrez|Quittez|Serrez|Restez|Faites|Empruntez|"
    r"Rejoignez|Sortez|Poursuivez|Gardez|Insérez-vous|Vous êtes arrivé|Votre destination|"
    r"Traversez|Montez|Descendez|Obliquez|Virez)\b")


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def post(url: str, body: dict) -> dict:
    with urllib.request.urlopen(url, json.dumps(body).encode(), timeout=120) as response:
        return json.load(response)


@contextlib.contextmanager
def page(pack: Path):
    """The phone page and its routing service, working from one pack."""
    program = subprocess.Popen([sys.executable, "-m", "mapdata", "serve", "--pack", str(pack)], cwd=PIPELINE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        first = program.stdout.readline()
        if not first.startswith("map page: "):
            program.wait(10)
            raise RuntimeError(f"the page did not start: {first}{program.stderr.read()}")
        url = first.split()[-1]
        for _ in range(100):  # the routing service starts next to it
            with contextlib.suppress(urllib.error.HTTPError):
                ask_route(url, LANDMARKS[0], LANDMARKS[1])
                break
            time.sleep(0.1)
        yield url
    finally:
        program.send_signal(signal.SIGTERM)
        program.wait(20)


def find(url: str, text: str) -> list[dict]:
    return get(f"{url}/search?{urllib.parse.urlencode({'q': text})}")["results"]


def ask_route(url: str, a: dict, b: dict) -> dict:
    points = {"from": ",".join(map(str, a["at"])), "to": ",".join(map(str, b["at"]))}
    return get(f"{url}/route?{urllib.parse.urlencode(points)}")


def metres(a, b) -> float:
    from mapdata.search import distance_m
    return distance_m(tuple(a), tuple(b))


def plain(text: str) -> str:
    """Mappers change accents, hyphens and capitals from one extract to the next."""
    letters = unicodedata.normalize("NFKD", text.lower())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in letters if not unicodedata.combining(c))))


def check_landmark(results: list[dict], landmark: dict) -> None:
    assert results, f"nothing found for {landmark['query']}"
    first = results[0]
    assert plain(first["name"]).startswith(plain(landmark["name"])), (landmark["query"], first)
    assert metres((first["lon"], first["lat"]), landmark["at"]) < 600, (landmark["query"], first)


def check_connected(line: list, distance: float, a, b) -> None:
    """The line starts and ends at the two places and is as long as the route says."""
    drawn = sum(metres(p, q) for p, q in zip(line, line[1:]))
    assert abs(drawn - distance) <= max(30, 0.02 * distance), (drawn, distance)
    assert metres(line[0], a) < 500 and metres(line[-1], b) < 500, (line[0], a, line[-1], b)


def cut_between_blocks(source: Path, target: Path, share: float) -> None:
    """A truncated extract in which every remaining block is intact."""
    end = position = 0
    with source.open("rb") as file:
        size = source.stat().st_size
        while position < size * share:
            end = position
            file.seek(position)
            header_length = struct.unpack(">I", file.read(4))[0]
            header, at, body = file.read(header_length), 0, 0
            while at < len(header):  # protobuf: field 1 type, 2 index data, 3 size of the block
                key, at = varint(header, at)
                value, at = varint(header, at)
                if key & 7 == 2:
                    at += value
                elif key >> 3 == 3:
                    body = value
            position += 4 + header_length + body
        file.seek(0)
        target.write_bytes(file.read(end))


def varint(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        shift += 7
        if byte < 128:
            return value, at


def decode_line(shape: str) -> list[tuple[float, float]]:
    """Valhalla's compact line: differences between points, six decimals, latitude first."""
    values, value, shift = [], 0, 0
    for character in shape:
        byte = ord(character) - 63
        value |= (byte & 31) << shift
        shift += 5
        if byte < 32:
            values.append(~(value >> 1) if value & 1 else value >> 1)
            value = shift = 0
    line, lat, lon = [], 0, 0
    for d_lat, d_lon in zip(values[::2], values[1::2]):
        lat, lon = lat + d_lat, lon + d_lon
        line.append((lon / 1e6, lat / 1e6))
    return line


def tile_layers(tile: bytes) -> dict[str, int]:
    """Names of the layers in a vector tile, with their number of objects."""
    def fields(data: bytes):
        at = 0
        while at < len(data):
            key, at = varint(data, at)
            value, at = varint(data, at)
            if key & 7 == 2:
                yield key >> 3, data[at:at + value]
                at += value

    layers = {}
    for number, layer in fields(tile):
        if number == 3:
            parts = list(fields(layer))
            layers[next(v for n, v in parts if n == 1).decode()] = sum(1 for n, _ in parts if n == 2)
    return layers


def environment(**more: str) -> dict[str, str]:
    return {**os.environ, "NAVMAP_ENV": "testing", **more}
