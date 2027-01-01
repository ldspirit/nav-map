"""The parts of the addressing job that need no database: area files, the building file, check lists."""

import csv
import gzip
import json
from dataclasses import replace

import pytest

from addressing import area as areas
from addressing import footprints
from addressing.__main__ import fetch
from addressing.area import AddressingError, load_area
from addressing.footprints import FootprintError
from addressing.preview import rates

AREA = load_area("burkina-faso")
ROWS = [(12.3, -1.5, 40.0, 0.9, "POLYGON((-1.5 12.3, -1.4999 12.3, -1.4999 12.3001, -1.5 12.3))", "A+1"),
        (12.31, -1.5, 30.0, 0.7, "POLYGON((-1.5 12.31, -1.4999 12.31, -1.4999 12.3101, -1.5 12.31))", "A+2"),
        (13.0, -1.5, 50.0, 0.9, "POLYGON((-1.5 13, -1.4999 13, -1.4999 13.0001, -1.5 13))", "B+1")]


def test_the_second_district_carries_its_mark():
    nioko = AREA.district("nioko-2")
    assert nioko.position == "from OpenStreetMap, to be confirmed by Luc"
    west, south, east, north = nioko.bounds
    assert ((west + east) / 2, (south + north) / 2) == pytest.approx((-1.4555, 12.428), abs=0.003)
    with pytest.raises(AddressingError, match="unknown district"):
        AREA.district("nioko")


def test_districts_that_share_roads_are_refused(tmp_path, monkeypatch):
    raw = json.loads((areas.AREAS / "burkina-faso.json").read_text())
    west, south, east, north = raw["districts"][0]["bounds"]
    raw["districts"][1]["bounds"] = [west, north + 0.03, east, north + 0.05]  # 3.3 km further north
    (tmp_path / "near.json").write_text(json.dumps(raw))
    raw["districts"][1]["bounds"] = [west, north + 0.04, east, north + 0.06]
    (tmp_path / "far.json").write_text(json.dumps(raw))
    monkeypatch.setattr(areas, "AREAS", tmp_path)
    with pytest.raises(AddressingError, match="too close"):
        load_area("near")
    assert len(load_area("far").districts) == 2
    for name in ("missing", "../far", ""):
        with pytest.raises(AddressingError, match="unknown area"):
            load_area(name)


def test_the_building_file_is_used_only_when_it_is_the_one_in_the_area_file(tmp_path):
    source = tmp_path / "source" / "tile.csv.gz"
    source.parent.mkdir()
    with gzip.open(source, "wt", newline="") as file:
        csv.writer(file).writerows(ROWS)
    right = replace(AREA, footprints=replace(AREA.footprints, url=source.as_uri(), bytes=source.stat().st_size,
                                             sha256=footprints.sha256(source), city_bounds=(-1.6, 12.2, -1.4, 12.4)))
    for wrong in (replace(right.footprints, sha256="0" * 64), replace(right.footprints, bytes=1)):
        with pytest.raises(AddressingError, match="is not the file named in the area file"):
            fetch(replace(right, footprints=wrong), tmp_path / "wrong")
        assert not list((tmp_path / "wrong").rglob("*.parquet"))
    out = fetch(right, tmp_path / "data")
    assert footprints.count(out) == 2 and footprints.origin(out)[0] == right.footprints.sha256
    found = footprints.read(out, (-1.6, 12.2, -1.4, 12.4), 0.75)
    assert [f.ref for f in found] == ["open-buildings-v3:A+1:12.3000000,-1.5000000"]
    source.unlink()  # a second time nothing is downloaded
    (out.parent / "tile.csv.gz").unlink()
    assert fetch(right, tmp_path / "data") == out
    other = tmp_path / "other.parquet"
    import pyarrow.parquet
    pyarrow.parquet.write_table(pyarrow.parquet.read_table(out).replace_schema_metadata(None), other)
    with pytest.raises(FootprintError, match="does not say where it comes from"):
        footprints.origin(other)


def test_the_error_rate_of_a_check_list(tmp_path):
    sheet = tmp_path / "check.csv"

    def fill(*answers: str) -> None:
        with sheet.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["place", "answer"])
            writer.writerows([f"#x/{i}", answer] for i, answer in enumerate(answers))

    fill(*["Yes"] * 40, *["no "] * 10)
    assert rates(sheet) == {"yes": 40, "no": 10, "unclear": 0, "not_answered": 0,
                            "error_rate": 0.2, "from": 0.112, "to": 0.33}
    fill("", "unclear", "yes")
    assert rates(sheet) == {"yes": 1, "no": 0, "unclear": 1, "not_answered": 1, "error_rate": 0.0, "from": 0.0, "to": 0.793}
    fill("", "")
    assert "error_rate" not in rates(sheet)
    fill("yes", "maybe")
    with pytest.raises(AddressingError, match="yes, no or unclear"):
        rates(sheet)
