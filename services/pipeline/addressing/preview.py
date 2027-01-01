"""The private preview: what an addressing run produced, as plain files for one machine.

Reserved numbers and generated names are not public. The files go into a folder that git
ignores, each file of ours carries the test-data label, and services/address-preview shows
them on this machine only.

What the platform generated and what comes from OpenStreetMap stay in separate files. The
page draws them together by way number (ADR 0008).
"""

from __future__ import annotations

import csv
import datetime
import json
import math
import random
from pathlib import Path

import psycopg

from mapdata.database import assert_osm_database

from .area import AddressingError, Area, District
from .job import BOX, assert_platform_database, setting
from .naming import language

LABEL = "DONNÉES DE TEST"  # services/address-preview/src/data.ts refuses files without it
CHECKED = 50  # properties per district that a person looks at (roadmap, M4 T10)
QUESTIONS = {
    "compounds": "Do the buildings with this number form exactly one compound? yes / no / unclear",
    "entrances": "Does the entrance face the street named here? yes / no / unclear",
}


def export_preview(platform_url: str, osm_url: str, environment: str, area: Area, out: Path) -> dict:
    """Writes the preview of every district into an empty folder. Returns counts only."""
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise AddressingError(f"{out} is not empty")
    districts, counts = [], {}
    with psycopg.connect(platform_url) as platform, psycopg.connect(osm_url) as osm:
        for db in (platform, osm):
            db.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            db.read_only = True
        assert_platform_database(platform, environment)
        assert_osm_database(osm, environment)
        threshold = setting(platform, "compound_confidence", area.country)
        for district in area.districts:
            own = own_data(platform, area, district, threshold)
            roads = road_data(osm, area, sorted({way for street in own["streets"] for way in street["ways"]}))
            write(out / f"own-{district.key}.json", own)
            write(out / f"osm-{district.key}.json", roads)
            write_checks(out, district, own, roads)
            counts[district.key] = {"streets": len(own["streets"]), "properties": len(own["properties"]),
                                    "numbers": sum(p["number"] is not None for p in own["properties"])}
            west, south, east, north = district.bounds
            districts.append({"key": district.key, "name": district.name, "bounds": district.bounds,
                              "center": [(west + east) / 2, (south + north) / 2], "position": district.position,
                              **counts[district.key]})
    write(out / "preview.json", {
        "label": LABEL, "country": area.country, "districts": districts, "compound_confidence": threshold,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "licences": [{"attribution": "Bâtiments : Google Open Buildings v3, CC BY 4.0",
                      "url": "https://sites.research.google/open-buildings/"}]})
    return counts


def write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def own_data(db: psycopg.Connection, area: Area, district: District, threshold: float) -> dict:
    """Streets, properties and buildings of the platform. A street whose name belongs to
    OpenStreetMap has none here. The order does not depend on row ids, which are random: the
    lists for a person must still fit when the preview is made again."""
    lang = language(area.language)
    buildings: dict = {}
    for prop, shape in db.execute(
            f"select property_id, st_asgeojson(outline, 7)::json -> 'coordinates' from place.footprint"
            f" where property_id is not null and st_intersects(outline, {BOX})"
            " order by st_xmin(outline), st_ymin(outline), st_area(outline)",
            district.bounds):
        buildings.setdefault(prop, []).append(shape)
    rows = db.execute(
        "select p.id, st_x(p.location), st_y(p.location), p.confidence, n.number || n.suffix, n.side, n.street_id"
        " from place.property p left join place.address_number n on n.property_id = p.id and n.superseded_at is null"
        " left join place.street s on s.id = n.street_id where p.id = any(%s) and p.merged_into is null"
        " order by s.osm_way_ids nulls last, n.distance_m, n.number, n.suffix, st_x(p.location), st_y(p.location)",
        (list(buildings),)).fetchall()
    streets, at = [], {}
    for street_id, source, name, kind, ways in db.execute(
            "select id, name_source, name, street_type, osm_way_ids from place.street where id = any(%s)"
            " order by osm_way_ids, st_x(numbering_start), st_y(numbering_start)",
            (list({row[6] for row in rows if row[6]}),)):
        at[street_id] = len(streets)
        streets.append({"name": lang.display(kind, name) if source == "generated" else None, "ways": ways})
    return {
        "label": LABEL, "district": district.key, "licence": "Proprietary, with building outlines from Open Buildings",
        "streets": streets,
        "properties": [{"at": [round(lon, 7), round(lat, 7)], "number": number, "side": side,
                        "street": at.get(street), "confidence": float(confidence),
                        "state": "reserved" if number else "review" if confidence < threshold else "no_number",
                        "buildings": buildings[prop]}
                       for prop, lon, lat, confidence, number, side, street in rows]}


def road_data(db: psycopg.Connection, area: Area, ways: list[int]) -> dict:
    """The roads that the platform's streets refer to, from OpenStreetMap."""
    found = db.execute(
        "select r.way_id, r.name, st_asgeojson(r.line, 7)::json -> 'coordinates' from osm.road r"
        " join osm.extract e on e.id = r.extract_id where e.area = %s and e.is_current and r.way_id = any(%s)"
        " order by r.way_id", (area.osm_area, ways))
    return {"licence": "ODbL 1.0, © OpenStreetMap contributors",
            "ways": {str(way): {"name": name, "line": line} for way, name, line in found}}


def write_checks(out: Path, district: District, own: dict, roads: dict) -> None:
    """Two lists for the check by a person (T10). The same properties in every export of the same data."""
    draw = random.Random(f"check:{district.key}")
    everywhere = list(range(len(own["properties"])))
    numbered = [i for i in everywhere if own["properties"][i]["number"] is not None]
    for subject, chosen in (("compounds", everywhere), ("entrances", numbered)):
        with (out / f"check-{subject}-{district.key}.csv").open("w", encoding="utf-8", newline="") as file:
            sheet = csv.writer(file)
            sheet.writerow(["place", "longitude", "latitude", "address", "question", "answer", "remark"])
            for i in sorted(draw.sample(chosen, min(CHECKED, len(chosen)))):
                prop = own["properties"][i]
                sheet.writerow([f"#{district.key}/{i}", *prop["at"], address(own, roads, prop), QUESTIONS[subject], "", ""])


def address(own: dict, roads: dict, prop: dict) -> str:
    if prop["number"] is None:
        return ""
    street = own["streets"][prop["street"]]
    name = street["name"] or next((roads["ways"][str(way)]["name"] for way in street["ways"]
                                   if roads["ways"].get(str(way), {}).get("name")), "?")
    return f"{prop['number']} {name}"


def rates(sheet: Path) -> dict:
    """The error rate of a list that a person filled in, with its 95 % interval (Wilson)."""
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        answers = [row["answer"].strip().lower() for row in csv.DictReader(file)]
    wrong = sorted({a for a in answers} - {"yes", "no", "unclear", ""})
    if wrong:
        raise AddressingError(f"{sheet.name}: answers must be yes, no or unclear")
    yes, no = answers.count("yes"), answers.count("no")
    result = {"yes": yes, "no": no, "unclear": answers.count("unclear"), "not_answered": answers.count("")}
    if yes + no:
        n, share, z = yes + no, no / (yes + no), 1.96
        middle = (share + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(share * (1 - share) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        result |= {"error_rate": round(share, 3), "from": round(max(0.0, middle - half), 3),
                   "to": round(min(1.0, middle + half), 3)}
    return result
