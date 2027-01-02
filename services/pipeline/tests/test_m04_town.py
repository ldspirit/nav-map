"""Milestone 4 on a hand-made town, in real test databases: T1, T2, T3, T6, T7 and T8.

The town is small enough to work out every number by hand. The street called A below runs
from west to east, so its numbers start in the east: houses on its north side are on the
right and get even numbers.
"""

from __future__ import annotations

import os
import threading
from dataclasses import replace

import psycopg
import pytest

from addressing import job
from addressing.area import AddressingError, District
from addressing.job import run_district
from addressing.naming import NamingError
from mapdata.area import MapDataError
from m04_tools import ADMIN, Town, bounds, fresh_databases, lonlat
from road_changes import Number, World

pytestmark = pytest.mark.acceptance

ROADS = {
    1: {"line": [(0, 0), (200, 0), (400, 0)]},  # A
    2: {"line": [(0, 0), (0, 300)]},  # B
    3: {"line": [(200, 0), (200, -120)]},  # C, a dead end
    4: {"line": [(0, 300), (400, 300)], "name": "Rue 9.78"},  # G, which already has house numbers
    5: {"line": [(400, -200), (400, 0), (400, 300)], "name": "Avenue Kadiogo", "kind": "trunk"},  # D
    6: {"line": [(0, -400), (1000, -400)]},  # E
    7: {"line": [(-300, -400), (-300, -100)]},  # F
}
WALLS = {90: [(226, -34), (262, -34), (262, -18), (226, -18), (226, -34)]}
ADDRESSES = [("13", "9.78", 100, 310), ("21", "9.78", 200, 310)]
HOUSES = dict(
    # Street A: houses far enough from each other to be taken for compounds.
    a_n20=(20, 10), a_n60=(60, 10), a_n100=(100, 10), a_n140=(140, 10), a_s40=(40, -18), a_s300=(300, -18),
    yard1=(250, -30), yard2=(230, -30),  # two buildings 12 m apart inside one wall
    near1=(300, 10), near2=(313, 10),  # 5 m apart: one compound or two? Nobody can tell
    c_east=(210, -60), c_west=(182, -100), b_west=(-20, 100),
    **{f"row{i:02d}": (12 + 8.5 * i, 40, 8, 25) for i in range(12)},  # a row of roofs 100 m long
    g_house=(150, 280), d_east=(410, 100), lonely=(200, 150),
    e_r900=(898, -394, 4, 4), e_r800=(798, -394, 4, 4), e_r500=(498, -394, 4, 4),
    e_l700=(698, -410, 4, 4), e_l600=(598, -410, 4, 4),
    f_r150=(-312, -152, 4, 4), f_r200=(-312, -202, 4, 4), f_l350=(-292, -352, 4, 4),
)
FIRST = {"a_s300": "1", "a_n140": "2", "yard1": "3", "yard2": "3", "a_n100": "4", "a_s40": "5", "a_n60": "6",
         "a_n20": "8", "c_east": "1", "c_west": "2", "b_west": "2", "d_east": "1",
         "e_r900": "2", "e_r800": "4", "e_l700": "3", "e_l600": "5", "e_r500": "6",
         "f_r150": "2", "f_r200": "4", "f_l350": "3"}
DISTRICT = District("old-town", "Old town", bounds(-500, -600, 1300, 500), "arbres", "hand-made")
WIDE = District("wide", "Wide", bounds(-500, -1500, 13000, 1500), "arbres", "hand-made")
ADMINISTRATOR = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def make(tmp_path):
    """Makes a town of one's own: roads, houses and the rest."""
    if not ADMIN:
        for test in ("T1", "T2", "T7"):
            print(f"\nBLOCKED-TEST {test} needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL.")
        pytest.skip("no database")

    def made(roads, houses, walls=None, addresses=(), district=WIDE) -> Town:
        town = Town(fresh_databases(), tmp_path, district)
        town.roads(roads, walls, addresses)
        town.build(**houses)
        town.settings(0.3, 50)
        return town
    return made


@pytest.fixture
def town(make) -> Town:
    return make(ROADS, HOUSES, WALLS, ADDRESSES, DISTRICT)


def where(town: Town, house: str) -> tuple | None:
    """Number, side and distance from the stored start."""
    found = town.sql("select number || suffix, side, round(distance_m::numeric, 1)::float from place.address_number"
                     " where property_id = %s and superseded_at is null", town.property_of(house))
    return found[0] if found else None


def call(town: Town, function: str, *values, last: tuple = ()) -> list[tuple]:
    """A service calls one of the functions that write the audit event."""
    marks = ", ".join(["%s"] * len(values))
    more = "".join(", %s" for _ in last)
    return town.sql(f"select place.{function}({marks}, 'administrator', %s, 'review of the block'{more})",
                    *values, ADMINISTRATOR, *last, role="platformApp")


def register(town: Town, prop, state: str | None = None):
    """Somebody registers a unit at a property; the service for states puts it into a state."""
    unit = town.sql("insert into place.unit (property_id, kind) values (%s, 'residential') returning id",
                    prop, role="platformApp")[0][0]
    if state:
        town.sql("update place.unit set state = %s where id = %s", state, unit, role="platformState")
    return unit


def test_T1_T3_T8_first_run(town):
    summary = town.run()
    # T1: the compounds that can be told are found, and a doubtful candidate gets no number.
    assert town.numbers() == FIRST
    assert town.property_of("yard1") == town.property_of("yard2")  # the wall makes them one
    row = {town.property_of(f"row{i:02d}") for i in range(12)}
    assert len(row) == 1  # one candidate, far too large for a compound
    confidence = dict(town.sql("select id, confidence from place.property"))
    assert float(confidence[row.pop()]) == 0.02
    assert float(confidence[town.property_of("near1")]) == float(confidence[town.property_of("near2")]) == 0.11
    assert float(confidence[town.property_of("yard1")]) == 0.9 and float(confidence[town.property_of("a_n20")]) == 0.48
    assert town.property_of("near1") != town.property_of("near2")
    assert summary.held_for_review == 3 and summary.properties == 24 and summary.numbers == 19
    numbered = town.sql("select min(p.confidence) from place.address_number n join place.property p on p.id = n.property_id")
    assert float(numbered[0][0]) >= 0.3  # nothing below the threshold was numbered
    assert town.number("lonely") is None and summary.no_street_near == 1  # 150 m from any street

    # Streets: named in order from the north, typed, and started in the north or the east.
    streets = {tuple(ways): (source, name, kind, direction) for source, name, kind, direction, ways in town.sql(
        "select name_source, name, street_type, direction, osm_way_ids from place.street")}
    assert streets == {
        (2,): ("generated", "de l'Acacia", "street", "north_to_south"),
        (1,): ("generated", "de l'Anacardier", "street", "east_to_west"),
        (3,): ("generated", "de l'Arachide", "close", "north_to_south"),
        (7,): ("generated", "de l'Avocatier", "street", "north_to_south"),
        (6,): ("generated", "du Balanzan", "street", "east_to_west"),
        (5,): ("openstreetmap", None, None, "north_to_south"),  # its name stays in OpenStreetMap
    }
    assert town.address("a_n20")[4] == "right" and town.address("a_s40")[4] == "left"

    # T8: the street that already has house numbers is left alone and listed.
    assert town.number("g_house") is None and summary.on_street_with_numbers == 1
    assert town.tasks() == [("street_has_existing_numbers", "way")]
    assert town.sql("select details from place.review_task")[0][0] == {
        "numbers_in_openstreetmap": 2, "government_numbers": 0, "ways": 1}
    # No public view shows a reserved number. One appears when somebody's address is active.
    assert town.sql("select count(*) from place.public_house_number", role="platformApp") == [(0,)]
    unit = town.sql("insert into place.unit (property_id, kind) values (%s, 'residential') returning id",
                    town.property_of("a_n60"), role="platformApp")[0][0]
    assert town.sql("select count(*) from place.public_house_number") == [(0,)]  # a unit alone shows nothing
    town.sql("update place.unit set state = 'active' where id = %s", unit, role="platformState")
    assert town.sql("select number, suffix from place.public_house_number", role="platformApp") == [(6, "")]

    # T3: everything has a source, a licence and a date, and nothing comes from OpenStreetMap.
    sources = town.sql(
        "select 'footprint', v.source, v.licence, count(*), bool_and(v.obtained_on is not null) from place.footprint f"
        " join place.provenance v on v.id = f.provenance_id group by 1, 2, 3 union all"
        " select 'property', v.source, v.licence, count(*), bool_and(v.obtained_on is not null) from place.property p"
        " join place.provenance v on v.id = p.provenance_id group by 1, 2, 3 union all"
        " select 'street', v.source, v.licence, count(*), bool_and(v.obtained_on is not null) from place.street s"
        " join place.provenance v on v.id = s.provenance_id group by 1, 2, 3 order by 1")
    assert sources == [("footprint", "open_buildings", "CC-BY-4.0", 36, True),
                       ("property", "platform_processing", "Proprietary", 24, True),
                       ("street", "platform_processing", "Proprietary", 6, True)]
    assert town.sql("select count(*), count(distinct source_ref) from place.provenance where source = 'open_buildings'") \
        == [(36, 36)]
    with pytest.raises(Exception, match="provenance_source_check"):
        town.sql("insert into place.provenance (source, licence, obtained_on) values ('openstreetmap', 'ODbL', now())")
    run = town.sql("select actor_kind, action, after_value from ops.audit_event where entity = 'addressing_run'")
    assert run == [("system", "addressing.run", {"district": "old-town", "footprints": 36, "properties": 24,
                                                 "streets": 6, "numbers": 19, "tasks": 1})]


def test_T6_a_second_run_and_a_fresh_start_give_the_same(town, tmp_path):
    town.run()
    stored, addresses = town.stored(), {house: town.address(house) for house in HOUSES}
    again = town.run()
    assert town.stored() == stored  # no duplicate property, and no number, name or direction changed
    assert (again.footprints_new, again.properties_new, again.streets_new, again.numbers_new) == (0, 0, 0, 0)
    assert again.streets_found_again == 6 and again.tasks == {}
    # The same building file under another name, and a building that is already stored under
    # another source: nothing is stored twice.
    town.sql("insert into place.provenance (source, licence, obtained_on) values ('field_survey', 'Proprietary', now())")
    town.sql("insert into place.footprint (outline, provenance_id) select st_translate(outline, 0.00001, 0),"
             " (select max(id) from place.provenance) from place.footprint f join place.provenance v"
             " on v.id = f.provenance_id where v.source_ref like '%%:lonely:%%'")
    town.sql("delete from place.footprint f using place.provenance v where v.id = f.provenance_id"
             " and v.source_ref like '%%:lonely:%%'")
    town.sql("delete from place.provenance where source_ref like '%%:lonely:%%'")
    third = town.run()
    assert (third.footprints_new, third.footprints_duplicate) == (0, 1)
    # A new database and the same inputs: every street has the same name, every house the same number.
    other = Town(fresh_databases(), tmp_path, DISTRICT)
    other.roads(ROADS, WALLS, ADDRESSES)
    other.build(**HOUSES)
    other.settings(0.3, 50)
    other.run()
    assert {house: other.address(house) for house in HOUSES} == addresses


def test_T8_a_street_with_government_numbers_is_left_to_an_administrator(town):
    town.run()
    stored = town.stored()
    street = town.sql("select street_id from place.address_number where property_id = %s", town.property_of("e_r500"))[0][0]
    town.sql("insert into place.address_number (street_id, property_id, source, number, side, distance_m)"
             " values (%s, %s, 'government', 101, 'right', 700)", street, town.property_of("lonely"))
    town.build(e_mid=(648, -410, 4, 4))  # without the government's number it would be 3A
    summary = town.run()
    assert town.number("e_mid") is None and summary.on_street_with_numbers == 2 and summary.numbers_new == 0
    assert town.sql("select details, street_id from place.review_task where kind = 'street_has_existing_numbers'"
                    " and street_id is not null") == [
        ({"numbers_in_openstreetmap": 0, "government_numbers": 1, "ways": 1}, street)]
    assert [row for row in town.stored() if row in stored] == stored


def test_T7_properties_that_arrive_later(town):
    town.run()
    stored = town.stored()
    # Street E has 2, 4 and 6 on the right at 98, 198 and 498 m, and 3 and 5 on the left at 298 and 398 m.
    town.build(e_first=(948, -410, 4, 4),  # left, before number 3: number 1 is free and is what the walk gives
               e_zero=(978, -394, 4, 4),  # right, before number 2: nothing lower exists
               e_last=(298, -410, 4, 4),  # left, past number 5, and past number 6 across the street
               e_mid=(648, -410, 4, 4))  # left, between 3 and 5
    summary = town.run()
    assert {h: town.number(h) for h in ("e_first", "e_zero", "e_last", "e_mid")} == \
        {"e_first": "1", "e_zero": None, "e_last": "7", "e_mid": "3A"}
    assert summary.tasks == {"number_before_first": 1} and summary.numbers_new == 3
    assert ("number_before_first", "property") in town.tasks()
    task = town.sql("select property_id, street_id is not null, status from place.review_task where kind = 'number_before_first'")
    assert task == [(town.property_of("e_zero"), True, "open")]
    # Between 3 and 3A: the next letter. Letters follow the order of arrival, not the position.
    town.build(e_between=(673, -410, 4, 4))
    town.run()
    assert town.number("e_between") == "3B"
    distances = dict(town.sql("select number || suffix, distance_m from place.address_number n join place.street s"
                              " on s.id = n.street_id where s.osm_way_ids = '{6}' and n.side = 'left'"))
    assert distances["3"] < distances["3B"] < distances["3A"] < distances["5"] < distances["7"]
    # Whatever arrived, nothing that was stored before has changed, and the task is not opened twice.
    assert [row for row in town.stored() if row in stored] == stored
    assert town.run().tasks == {} and len(town.tasks()) == 2
    assert {h: town.number(h) for h in FIRST} == FIRST


def test_T6_T7_roads_that_change_or_disappear(town):
    town.run()
    stored, first_task = town.stored(), town.tasks()
    roads = dict(ROADS)
    # A later extract: street E is drawn as two ways, street C is gone, street A was drawn again
    # as two ways, and street F goes on for 200 m to the north, past its old start.
    del roads[6], roads[3]
    roads[61] = {"line": [(0, -400), (500, -400)]}
    roads[6] = {"line": [(500, -400), (1000, -400)]}
    roads[1] = {"line": [(0, 0), (200, 0)]}
    roads[12] = {"line": [(200, 0), (400, 0)]}
    roads[71] = {"line": [(-300, -100), (-300, 100)]}
    town.roads(roads, WALLS, ADDRESSES)
    town.build(f_new_left=(-292, -2, 4, 4),  # on the new part of F, before number 3: gets number 1
               f_new_right=(-312, 48, 4, 4))  # before number 2: for an administrator
    summary = town.run()
    assert town.stored()[:len(stored)] != [] and [row for row in town.stored() if row in stored] == stored
    assert {h: town.number(h) for h in FIRST} == FIRST  # every stored number is as it was
    ways = {tuple(w) for (w,) in town.sql("select osm_way_ids from place.street")}
    assert (6, 61) in ways and (71, 7) in ways  # found again, with the new ways
    assert (12, 1) in ways
    assert (3,) in ways  # a street whose road is gone stays, with its name and numbers
    assert town.number("f_new_left") == "1" and town.number("f_new_right") is None
    assert town.sql("select distance_m from place.address_number where property_id = %s",
                    town.property_of("f_new_left")) == [(-100.0,)]  # 100 m before the start, which stays where it was
    assert sorted(set(town.tasks()) - set(first_task)) == [
        ("number_before_first", "property"), ("street_without_road", "street")]
    assert summary.tasks == {"street_without_road": 1, "number_before_first": 1}
    assert summary.streets_new == 0
    town.build(a_later=(122, 10, 4, 4), c_later=(210, -90, 4, 4))  # between 2 and 4 of A; where street C was
    later = town.run()
    assert town.number("a_later") == "2A" and town.address("a_later")[1] == "de l'Anacardier"
    # Its nearest road is 52 m away, or its own one is not there: nobody gives it a number of another street.
    assert town.number("c_later") is None and later.on_changed_road + later.no_street_near >= 1
    # Every way number of A is new. The old street cannot be recognised by them, and waits.
    roads[13], roads[14] = roads.pop(1), roads.pop(12)
    town.roads(roads, WALLS, ADDRESSES)
    town.build(a_last=(82, 10, 4, 4))
    assert town.run().tasks == {"street_without_road": 1, "numbering_problem": 1}
    assert town.number("a_last") is None and [row for row in town.stored() if row in stored] == stored
    # An administrator says which road it is. The next run goes on there.
    town.sql("update place.street set osm_way_ids = '{13, 14}' where osm_way_ids @> '{1, 12}'", role="platformApp")
    town.run()
    assert town.address("a_last")[:2] == ("4A", "de l'Anacardier")


def test_T6_T7_later_houses_on_a_road_that_grew_lost_its_start_or_closed(make):
    # Numbered from y = -100 to the south: odd numbers in the east, even ones in the west.
    road = {1: {"line": [(0, -400), (0, -100)]}}
    houses = dict(w150=(-14, -152, 4, 4), w200=(-14, -202, 4, 4), e350=(10, -352, 4, 4))
    for grown in (250, 400):  # by less and by more than its own length
        town = make(road, houses)
        town.run()
        assert town.numbers() == {"w150": "2", "w200": "4", "e350": "3"}
        town.roads({**road, 2: {"line": [(0, -100), (0, -100 + grown)]}})
        # Before the old start: 1 is free in the east, nothing is free below 2 in the west.
        town.build(east=(10, 38, 4, 4), west=(-14, 98, 4, 4))
        assert town.run().tasks == {"number_before_first": 1}
        assert where(town, "east") == ("1", "left", -140.0) and where(town, "west") is None
        town.build(e_mid=(10, -302, 4, 4), w_mid=(-14, -177, 4, 4))
        assert town.run().tasks == {}
        assert where(town, "e_mid") == ("1A", "left", 200.0) and where(town, "w_mid") == ("2A", "right", 75.0)

    # It loses the half with its start. Number 13 is 650 m from the start, 15 is 750 m.
    halves = {1: {"line": [(0, -500), (0, 0)]}, 2: {"line": [(0, 0), (0, 500)]}}
    town = make(halves, {f"e{i}": (10, 448 - 100 * i, 4, 4) for i in range(10)})
    town.run()
    assert town.number("e6") == "13" and town.number("e7") == "15"
    town.roads({1: halves[1]})
    town.build(later=(10, -202, 4, 4))
    assert town.run().tasks == {"street_on_hold": 1, "numbering_problem": 1} and where(town, "later") is None
    # Half of its houses have no road any more. When it is back, the later house gets its number.
    town.roads(halves)
    assert town.run().tasks == {} and where(town, "later") == ("13A", "left", 700.0)
    # Without the last tenth only, the others say where it runs.
    town.roads({1: halves[1], 2: {"line": [(0, 0), (0, 420)]}})
    town.build(near_start=(10, 198, 4, 4))
    town.run()
    assert where(town, "near_start") == ("5A", "left", 300.0)

    # A street round a corner closes to a ring.
    town = make({1: {"line": [(0, 0), (200, 0), (200, -300)]}}, dict(
        a=(38, 10, 4, 4), b=(98, 10, 4, 4), c=(158, 10, 4, 4), d=(210, -62, 4, 4), i1=(68, -14, 4, 4), i2=(128, -14, 4, 4)))
    town.run()
    assert town.numbers() == {"a": "1", "i1": "2", "b": "3", "i2": "4", "c": "5", "d": "7"}
    town.roads({1: {"line": [(0, 0), (200, 0), (200, -300), (0, -300), (0, 0)]}})
    town.build(b_c=(128, 10, 4, 4), i1_i2=(98, -14, 4, 4), new=(98, -314, 4, 4))
    town.run()
    assert (where(town, "b_c"), where(town, "i1_i2"), where(town, "new")) == (
        ("3A", "left", 130.0), ("2A", "right", 100.0), ("9", "left", 600.0))


def test_T7_a_road_that_is_somewhere_else_now_waits_for_an_administrator(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10), c=(300, 10)))
    town.run()
    stored = town.stored()
    town.roads({1: {"line": [(0, 300), (0, 900)]}})  # the same way number, another road
    town.build(new=(10, 500), old=(150, 10))
    summary = town.run()
    assert summary.tasks == {"street_on_hold": 1, "numbering_problem": 1}
    assert summary.on_changed_road == 1 and summary.numbers_new == 0
    assert town.sql("select details from place.review_task where kind = 'street_on_hold'") == [({"reason": "houses_do_not_fit"},)]
    assert town.sql("select details, property_id from place.review_task where kind = 'numbering_problem'") == [
        ({"road_changed": True}, town.property_of("new"))]
    assert town.run().tasks == {} and [row for row in town.stored() if row in stored] == stored
    # Only the end of a street lies elsewhere: one house waits, the others are numbered.
    row = {f"h{i:02d}": (50 * i + 23, 10, 4, 4) for i in range(20)}
    town = make({1: {"line": [(0, 0), (1000, 0)]}}, row)
    town.run()
    town.roads({1: {"line": [(0, 0), (80, 0), (80, -60), (120, -60), (120, 0), (1000, 0)]}})
    town.build(before=(48, 10, 4, 4), behind=(648, 10, 4, 4))
    summary = town.run()
    assert where(town, "behind") == (town.number("h13") + "A", "right", 350.0)
    assert where(town, "before") is None and summary.tasks == {"numbering_problem": 1} and summary.on_changed_road == 1


def test_T1_a_group_that_becomes_too_large_later_is_not_numbered(make):
    roof = {f"row{i:02d}": (28.5 + 8.5 * i, 70, 8, 25) for i in range(20)}  # touching roofs, 170 m long
    roads = {1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(0, 110), (400, 110)]}}
    town = make({1: roads[1]}, dict(alone=(20, 70)))
    assert town.run().no_street_near == 1
    town.build(**roof)
    town.roads(roads)
    summary = town.run()
    assert summary.numbers_new == 0 and summary.footprints_joined == 0 and town.numbers() == {}
    # As if everything had been there from the start. And a neighbour that comes close makes it doubtful.
    assert make(roads, dict(alone=(20, 70)) | roof).run().numbers_new == 0
    town = make({1: roads[1]}, dict(alone=(20, 70)))
    town.run()
    town.build(neighbour=(33, 70))
    town.roads(roads)
    assert town.run().held_for_review == 2 and town.numbers() == {}


def test_T1_walls_and_entrances_count_for_later_buildings(town):
    town.run()
    town.build(yard3=(240, -29), yard4=(252, -21, 8, 2.6), outside=(252, -17.7, 8, 4))  # 0.7 m apart, the wall between
    town.run()
    yard = town.property_of("yard1")
    assert town.property_of("yard3") == town.property_of("yard4") == yard != town.property_of("outside")
    # A house between two streets, without a number so far: its entrance decides.
    lonely = town.property_of("lonely")
    call(town, "correct_property", lonely, None, "SRID=4326;POINT(%.8f %.8f)" % lonlat(207, 100))
    roads = ROADS | {8: {"line": [(180, 20), (180, 280)]}, 9: {"line": [(230, 20), (230, 280)]}}
    town.roads(roads, WALLS, ADDRESSES)
    town.run()
    ways = town.sql("select s.osm_way_ids from place.address_number n join place.street s on s.id = n.street_id"
                    " where n.property_id = %s", lonely)
    assert ways == [([9],)]  # the entrance is 23 m from street 9 and 27 m from street 8; the house is nearer to 8


def test_T9_names_are_compared_from_end_to_end_with_every_street_around(make):
    # Two roads 12 km long in all: their middles are 6.2 km apart, their ends 200 m.
    town = make({1: {"line": [(0, 0), (6000, 0)]}, 2: {"line": [(6200, 0), (12200, 0)]},
                 3: {"line": [(3000, 1400), (3300, 1400)], "name": "Avenue de l'Acacia"}},
                dict(a=(100, 10), b=(12000, 10)))
    town.run()
    names = town.sql("select name from place.street where name is not null order by 1")
    assert names == [("de l'Anacardier",), ("de l'Arachide",)]  # the first name of the list is in OpenStreetMap
    # A street of a later run does not get a name of an earlier one, also when that one lost its road.
    town.roads({2: {"line": [(6200, 0), (12200, 0)]}, 4: {"line": [(0, -300), (900, -300)]}})
    town.build(later=(100, -290))
    town.run()
    assert town.address("later")[1] == "de l'Acacia"  # free now
    town.roads({2: {"line": [(6200, 0), (12200, 0)]}, 4: {"line": [(0, -300), (900, -300)]}, 5: {"line": [(0, 600), (900, 600)]}})
    town.build(last=(100, 610))
    town.run()
    # Not Acacia (street 4) and not Anacardier (street 1, whose road is gone); street 2 is 5.3 km away.
    assert town.address("last")[1] == "de l'Arachide"


def test_T8_a_withdrawn_government_number_stops_nobody(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(300, 10), b=(200, 10), c=(100, 10), other=(300, 60)))
    town.run()
    street = town.sql("select id from place.street")[0][0]
    town.sql("insert into place.address_number (street_id, property_id, source, number, side, distance_m, superseded_at)"
             " values (%s, %s, 'government', 1, 'right', 50, now())", street, town.property_of("other"))
    town.build(south=(296, -18))
    town.run()
    assert town.number("south") == "3"  # number 1 was the government's, on the other side


def test_T7_every_change_of_a_road_reaches_an_administrator(town):
    town.run()
    stored = town.stored()
    street = {tuple(ways): street_id for street_id, ways in town.sql("select id, osm_way_ids from place.street")}
    b, d, e, f = street[(2,)], street[(5,)], street[(6,)], street[(7,)]

    def task(kind: str, of) -> list[tuple]:
        return town.sql("select details - 'name_hash', status, decision from place.review_task where kind = %s and street_id = %s",
                        kind, of)

    def close(of, decision: str) -> None:
        town.sql("update place.review_task set status = 'done', decision = %s, decided_at = now() where street_id = %s",
                 decision, of, role="platformApp")

    def run(roads: dict) -> dict:
        town.roads(roads, WALLS, ADDRESSES)
        tasks = town.run().tasks
        assert town.run().tasks == {}  # the same extract again opens nothing
        assert town.stored() == stored  # no name, start, direction or number ever changes
        return tasks

    # Street B gets a name in OpenStreetMap, D loses its name, and E is drawn as two roads.
    roads = ROADS | {2: ROADS[2] | {"name": "Rue des Écoles"}, 5: {"line": ROADS[5]["line"], "kind": "trunk"},
                     6: {"line": [(500, -400), (1000, -400)]}, 61: {"line": [(0, -400), (500, -400)]}}
    assert run(roads) == {"street_named_in_openstreetmap": 1, "street_renamed_in_openstreetmap": 1}
    assert task("street_named_in_openstreetmap", b) == [({}, "open", None)]
    assert task("street_renamed_in_openstreetmap", d) == [({"has_a_name": False}, "open", None)]
    close(d, "the sign is still there")
    # One road of E is replaced, and after an administrator looked at it, replaced again.
    roads[62] = roads.pop(61)
    assert run(roads) == {"street_road_changed": 1}
    assert task("street_road_changed", e) == [({"ways_lost": [61], "ways_new": [62]}, "open", None)]
    close(e, "only drawn again")
    roads[63] = roads.pop(62)
    assert run(roads) == {"street_road_changed": 1}
    assert task("street_road_changed", e) == [
        ({"ways_lost": [62], "ways_new": [63], "earlier_decision": "only drawn again"}, "open", None)]
    assert task("street_renamed_in_openstreetmap", d) == [({"has_a_name": False}, "done", "the sign is still there")]
    # Its name comes back, and is lost again: that is a new situation, and the decision was for the old one.
    roads[5] = ROADS[5]
    assert run(roads) == {}
    roads[5] = ROADS[5] | {"name": "Avenue Nouvelle"}
    assert run(roads) == {"street_renamed_in_openstreetmap": 1}
    assert task("street_renamed_in_openstreetmap", d) == [
        ({"has_a_name": True, "earlier_decision": "the sign is still there"}, "open", None)]
    # Another new name, after the decision about that one, is for an administrator as well.
    close(d, "the old name stays")
    roads[5] = ROADS[5] | {"name": "Avenue Plus Nouvelle"}
    assert run(roads) == {"street_renamed_in_openstreetmap": 1}
    assert task("street_renamed_in_openstreetmap", d)[0][0]["earlier_decision"] == "the old name stays"
    # A new road with one name makes E and F a single street. Each has numbers on it: both wait.
    roads[72] = {"line": [(-300, -400), (0, -400)]}
    roads |= {way: {"line": roads.get(way, {}).get("line"), "name": "Rue Longue"} for way in (6, 63, 72, 7)}
    assert run(roads) == {"street_on_hold": 2}
    for of in (e, f):
        assert task("street_on_hold", of) == [({"reason": "two_streets_on_one_road"}, "open", None)]
    assert {h: town.number(h) for h in FIRST} == FIRST


def test_T7_a_street_without_a_free_name_waits_for_an_administrator(town, monkeypatch):
    def none_left(*_):
        raise NamingError("every name is in use")

    with monkeypatch.context() as patched:
        patched.setattr(job, "next_name", none_left)
        summary = town.run()
    assert summary.tasks == {"street_has_existing_numbers": 1, "no_name_left": 5}
    assert town.numbers() == {"d_east": "1"}  # the street that has a name in OpenStreetMap
    town.run()
    assert town.numbers() == FIRST  # nothing was lost by waiting


def test_T2_merge_split_and_correction_keep_activated_addresses(town):
    town.run()
    admin = ADMINISTRATOR

    def activate(house: str, p_number: str) -> None:
        prop = town.property_of(house)
        unit = register(town, prop, "active")
        town.sql("insert into place.p_number (property_id, value, unit_id, state) values (%s, %s, %s, 'active')",
                 prop, p_number, unit, role="platformState")

    def activated() -> list[tuple]:
        """Every address that somebody activated, as it resolves."""
        return town.sql(
            "select n.street_id, n.number, n.suffix, u.id, u.state, p.value, p.state from place.p_number p"
            " join place.unit u on u.id = p.unit_id join place.address_number n on n.property_id = p.property_id"
            " where n.superseded_at is null order by p.value")

    for house, p_number in (("a_n100", "P4821375"), ("yard1", "P1302961"), ("a_s40", "P7730415")):
        activate(house, p_number)
    before, numbers = activated(), town.sql("select id, street_id, property_id, number, suffix from place.address_number order by id")
    assert len(before) == 3
    prop = town.property_of

    # Merge: 4 (activated) goes into 2. Its address still resolves, and 2 keeps its number.
    keep, gone = prop("a_n140"), prop("a_n100")
    call(town, "merge_properties", keep, gone)
    assert prop("a_n100") == keep and town.sql("select merged_into from place.property where id = %s", gone) == [(keep,)]
    assert town.sql("select number from place.address_number where property_id = %s and superseded_at is null", gone) == [(4,)]
    # Merge: 8 (nobody activated it) goes into 6. Number 8 is withdrawn and never given again.
    keep, gone = prop("a_n60"), prop("a_n20")
    call(town, "merge_properties", keep, gone)
    assert town.sql("select number, superseded_at is not null from place.address_number where property_id = %s", gone) == [(8, True)]
    street = town.sql("select street_id from place.address_number where property_id = %s", gone)[0][0]
    with pytest.raises(Exception, match="address_number_never_shared"):
        town.sql("insert into place.address_number (street_id, property_id, source, number, side, distance_m)"
                 " values (%s, %s, 'platform', 8, 'right', 1)", street, prop("lonely"))
    for wrong in ((keep, keep), (prop("a_n140"), gone), (prop("lonely"), prop("a_s300"))):
        with pytest.raises(Exception, match="cannot be merged|keep the property that has the house number"):
            call(town, "merge_properties", *wrong)

    # Split: one building of the walled compound 3 (activated) becomes a property of its own.
    old = prop("yard1")
    second = town.sql("select f.id from place.footprint f join place.provenance v on v.id = f.provenance_id"
                      " where v.source_ref like '%%:yard2:%%'")[0][0]
    new = call(town, "split_property", old, [second])[0][0]
    assert prop("yard2") == new != old and town.number("yard1") == "3" and town.number("yard2") is None
    assert town.sql("select v.source, p.confidence from place.property p join place.provenance v"
                    " on v.id = p.provenance_id where p.id = %s", new) == [("administrator", 1)]
    for wrong in ([], [second], [town.sql("select id from place.footprint where property_id = %s", old)[0][0]]):
        with pytest.raises(Exception, match="name some, and not all"):
            call(town, "split_property", old, wrong)
    # Correction: the house stands 8 m further south, and its entrance is known. The number stays.
    call(town, "correct_property", prop("a_s40"), "SRID=4326;POINT(-1.4996 12.3998)", "SRID=4326;POINT(-1.4996 12.39985)")
    assert town.number("a_s40") == "5"
    # A wrong number is withdrawn, but never one that somebody activated.
    with pytest.raises(Exception, match="the number of an address with a unit cannot be withdrawn here"):
        call(town, "withdraw_number", prop("a_s40"))
    call(town, "withdraw_number", prop("a_s300"))
    assert town.number("a_s300") is None

    # The next run numbers what the review left without a number, as properties that arrived later.
    town.run()
    assert town.number("yard2") == "3A"  # "subdivided properties receive suffixes"
    assert town.number("a_s300") == "1A"  # number 1 is used up for ever, also for the property that had it
    assert activated() == before  # every activated address resolves exactly as before
    kept = town.sql("select id, street_id, property_id, number, suffix from place.address_number order by id")
    assert [row for row in kept if row in numbers] == numbers  # no number moved to another property
    events = town.sql("select action, entity, actor_kind, actor_ref::text, reason, before_value, after_value"
                      " from ops.audit_event where action <> 'addressing.run' and entity <> 'setting' order by id")
    assert [(e[0], e[1]) for e in events] == [
        ("property.merge", "property"), ("property.merge_into_another", "property"),
        ("property.merge", "property"), ("property.merge_into_another", "property"),
        ("address_number.withdraw", "address_number"),
        ("property.split", "property"), ("property.create_by_split", "property"),
        ("property.correct", "property"), ("address_number.withdraw", "address_number")]
    assert all(e[2:5] == ("administrator", admin, "review of the block") for e in events)
    assert events[4][5] == {"number": 8, "suffix": "", "side": "right"}
    assert events[5][5:] == ({"footprints": 2}, {"footprints": 1})
    assert events[7][6]["entrance"] is True and 7 < events[7][6]["moved_m"] < 9
    # The services cannot do any of this without the function that writes the event.
    for statement in ("update place.property set merged_into = null", "delete from place.address_number",
                      "update place.street set numbering_start = label_point", "update place.street set country = 'ML'",
                      "insert into place.property (country, location, merged_into, provenance_id)"
                      " select country, location, id, provenance_id from place.property limit 1",
                      "insert into place.address_number (street_id, property_id, source, number, side, distance_m, superseded_at)"
                      " select street_id, property_id, source, 99, 'left', 1, now() from place.address_number limit 1",
                      "update place.address_number set superseded_at = now()",
                      "update place.footprint set outline = outline"):
        with pytest.raises(Exception, match="permission denied"):
            town.sql(statement, role="platformApp")
    with pytest.raises(Exception, match="only through a recorded merge or split"):
        town.sql("update place.footprint set property_id = %s where property_id = %s", old, new, role="platformApp")


def test_T2_a_merged_property_with_a_unit_keeps_its_number(make):
    states = (None, "reserved", "active", "grace", "inactive", "suspended", "retired")
    row = {f"h{i:02d}": (50 * i + 23, 10, 4, 4) for i in range(2 * len(states))}
    town = make({1: {"line": [(0, 0), (1000, 0)]}}, row)
    town.run()
    for i, state in enumerate(states):
        keep, gone = town.property_of(f"h{2 * i:02d}"), town.property_of(f"h{2 * i + 1:02d}")
        register(town, gone, state)
        call(town, "merge_properties", keep, gone)
        live = town.sql("select count(*) from place.address_number where property_id = %s and superseded_at is null", gone)
        assert live == [(0 if state == "retired" else 1,)], state
        with pytest.raises(Exception, match="merged into another one"):
            register(town, gone)
    for state in ("reserved", "grace", "inactive", "suspended"):
        prop = town.property_of(f"h{2 * states.index(state):02d}")
        register(town, prop, state)
        with pytest.raises(Exception, match="an address with a unit cannot be withdrawn"):
            call(town, "withdraw_number", prop)


def test_T2_what_a_number_was_measured_from_is_permanent(town):
    """Not even the owner of the tables changes it by mistake: later houses depend on it."""
    town.run()
    for change in ("measured_at = st_translate(measured_at, 0.001, 0)", "measured_at = null", "distance_m = distance_m + 1",
                   "side = case side when 'left' then 'right' else 'left' end"):
        with pytest.raises(psycopg.errors.CheckViolation):
            town.sql(f"update place.address_number set {change}")
    town.sql("update place.address_number set superseded_at = now() where number = 1")
    with pytest.raises(psycopg.errors.CheckViolation, match="never changed"):
        town.sql("update place.address_number set superseded_at = null where number = 1")


def test_T2_somebody_activates_an_address_while_it_is_being_merged(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10), c=(300, 10)))
    town.run()
    keep, gone, third = (town.property_of(house) for house in "abc")
    unit, done = register(town, gone, "reserved"), []
    merge = "select place.merge_properties(%s, %s, 'administrator', %s, 'review')"

    def activate() -> None:
        town.sql("update place.unit set state = 'active' where id = %s", unit, role="platformState")
        done.append("active")

    def register_late() -> None:
        try:
            register(town, third)
        except psycopg.errors.CheckViolation:
            done.append("refused")

    with psycopg.connect(town.urls["platformApp"]) as db:
        db.execute(merge, (keep, gone, ADMINISTRATOR))
        db.execute(merge, (keep, third, ADMINISTRATOR))
        others = [threading.Thread(target=activate), threading.Thread(target=register_late)]
        for other in others:
            other.start()
        others[0].join(1)
        assert done == []  # both wait for the merge
    for other in others:
        other.join(20)
    assert sorted(done) == ["active", "refused"]
    assert town.sql("select state from place.unit where id = %s", unit) == [("active",)]
    assert town.sql("select count(*) from place.address_number where property_id = %s and superseded_at is null", gone) == [(1,)]


def test_T2_a_wrong_merge_is_undone_and_corrections_stay(make):
    point = "SRID=4326;POINT(%.8f %.8f)"
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10), c=(40, 70)))
    town.run()
    a, b, c = (town.property_of(house) for house in "abc")
    numbers = town.numbers()
    assert sorted(numbers) == ["a", "b"]  # c stands 70 m from the street
    at = lambda prop: town.sql("select st_astext(location), st_astext(entrance) from place.property where id = %s", prop)[0]
    call(town, "correct_property", a, point % lonlat(104, 30), None)
    call(town, "correct_property", b, None, point % lonlat(204, 9))
    register(town, b, "active")
    corrected, entrance = at(a)[0], at(b)[1]
    call(town, "merge_properties", a, b)
    assert at(a) == (corrected, entrance)  # the corrected location stays, and the entrance is not lost
    call(town, "correct_property", b, point % lonlat(204, 12), None)  # its address is still in use
    with pytest.raises(Exception, match="was not merged into this one"):
        call(town, "split_property", a, [town.footprint("b")], last=(c,))
    assert call(town, "split_property", a, [town.footprint("b")], last=(b,)) == [(b,)]
    assert town.property_of("b") == b and town.numbers() == numbers
    assert at(a) == (corrected, None) and at(b)[1] == entrance
    assert town.sql("select merged_into from place.property where id = %s", b) == [(None,)]
    assert town.sql("select action from ops.audit_event where entity_ref = %s order by id desc limit 1", b) == [("property.undo_merge",)]
    # A location that a person moved to the street decides where an unnumbered property goes.
    call(town, "correct_property", c, point % lonlat(44, 20), None)
    town.run()
    assert where(town, "c") == ("6", "right", 356.0)


def test_a_run_needs_its_settings_and_the_right_building_file(town):
    town.sql("delete from ops.setting where key = 'compound_confidence'")
    with pytest.raises(AddressingError, match="compound_confidence has no value for BF"):
        town.run()
    assert town.sql("select count(*) from place.footprint") == [(0,)]  # nothing of a failed run is stored


def test_a_run_refuses_a_wrong_database_and_a_file_of_another_download(town):
    own, osm = town.urls["platformApp"], town.urls["app"]
    for platform, environment in ((osm, "testing"), (own, "production")):
        with pytest.raises((AddressingError, MapDataError), match="wrong database"):
            run_district(platform, osm, environment, town.area, town.district, town.file)
    with psycopg.connect(own) as db, pytest.raises(AddressingError, match="wrong database"):
        job.assert_platform_database(db, "production")
    town.area = replace(town.area, footprints=replace(town.area.footprints, sha256="1" * 64))
    with pytest.raises(AddressingError, match="does not come from the download"):
        town.run()
    assert town.sql("select count(*) from place.footprint") == [(0,)]


def test_T2_a_merge_waits_for_a_numbering_run_and_a_run_for_a_merge(make, monkeypatch):
    """Otherwise a run would give a number to a property that somebody has just merged."""
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10)))
    town.run()
    town.build(new=(20, 10))
    keep, gone, number, seen = town.property_of("a"), town.property_of("b"), job.Run.number, []

    def merge() -> None:
        call(town, "merge_properties", keep, gone)
        seen.append("merged")

    other = threading.Thread(target=merge)

    def while_it_runs(self, osm, attached):
        other.start()
        other.join(1)
        assert other.is_alive()
        return number(self, osm, attached)

    monkeypatch.setattr(job.Run, "number", while_it_runs)
    assert town.run().numbers_new == 1
    other.join(20)
    assert seen == ["merged"]
    monkeypatch.undo()
    # And the other way round: the run begins when the merge is finished.
    town.build(newest=(150, 10))
    done = []
    with psycopg.connect(town.urls["platformApp"]) as db:
        db.execute("select place.merge_properties(%s, %s, 'administrator', %s, 'review')",
                   (keep, town.property_of("new"), ADMINISTRATOR))
        other = threading.Thread(target=lambda: done.append(town.run()))
        other.start()
        other.join(3)
        assert other.is_alive() and not done
    other.join(30)
    assert done[0].numbers_new == 1 and town.number("newest")


def test_T2_a_merged_property_gets_no_number_and_no_building(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10), far=(300, 90)))
    town.run()
    keep, gone = town.property_of("a"), town.property_of("b")
    call(town, "merge_properties", keep, gone)
    street = town.sql("select id from place.street")[0][0]
    for statement in ("insert into place.address_number (street_id, property_id, source, number, side, distance_m)"
                      f" values ('{street}', %s, 'platform', 77, 'left', 5)",
                      "insert into place.footprint (property_id, outline, provenance_id)"
                      " select %s, outline, provenance_id from place.footprint limit 1"):
        with pytest.raises(psycopg.errors.CheckViolation, match="merged into another one"):
            town.sql(statement, gone, role="platformApp")


def test_T2_properties_of_two_countries_are_not_merged_and_corrections_stay_near(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(200, 10)))
    town.run()
    a, b = town.property_of("a"), town.property_of("b")
    before = town.sql("select st_astext(location) from place.property where id = %s", a)
    for wrong in ("POINT EMPTY", "POINT(100 50)", "POINT(%.6f %.6f)" % lonlat(1200, 10), "LINESTRING(-1.5 12.4, -1.5 12.4001)"):
        for values in ((f"SRID=4326;{wrong}", None), (None, f"SRID=4326;{wrong}")):
            with pytest.raises(psycopg.Error, match="not a place within 1 km|Geometry type"):
                call(town, "correct_property", a, *values)
    assert town.sql("select st_astext(location) from place.property where id = %s", a) == before
    call(town, "correct_property", a, "SRID=4326;POINT(%.6f %.6f)" % lonlat(900, 10), None)
    town.sql("update place.property set country = 'ML' where id = %s", b)
    with pytest.raises(Exception, match="cannot be merged"):
        call(town, "merge_properties", a, b)


def test_T8_the_public_view_shows_only_numbers_that_are_in_use(make):
    states = ("reserved", "active", "grace", "inactive", "suspended", "retired")
    town = make({1: {"line": [(0, 0), (1000, 0)]}}, {f"h{i}": (100 * i + 50, 10) for i in range(8)})
    town.run()
    for i, state in enumerate(states):
        register(town, town.property_of(f"h{i}"), state)
    public = lambda: {row[0] for row in town.sql("select property_id from place.public_house_number", role="platformApp")}
    assert public() == {town.property_of(f"h{states.index(state)}") for state in ("active", "grace")}
    town.sql("update place.address_number set superseded_at = now() where property_id = %s", town.property_of("h1"))
    assert public() == {town.property_of("h2")}  # a withdrawn number is not public, whoever lives there


def test_only_the_service_that_needs_it_may_change_addresses(town):
    town.run()
    may = lambda role: {row[0] for row in town.sql(
        "select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace"
        " where n.nspname = 'place' and has_function_privilege(%s, p.oid, 'execute')", role)}
    changes = {"merge_properties", "split_property", "correct_property", "withdraw_number"}
    assert may("public") == set() and changes <= may("navmap_platform_app") and not changes & may("navmap_platform_state")
    a, b = town.property_of("a_n140"), town.property_of("a_n100")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        town.sql("select place.merge_properties(%s, %s, 'administrator', %s, 'review')", a, b, ADMINISTRATOR, role="platformState")
    # What a task is about cannot be changed: only its decision.
    for column, value in (("subject", "'way:1'"), ("kind", "'no_name_left'"), ("property_id", "null"), ("location", "null")):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            town.sql(f"update place.review_task set {column} = {value}", role="platformApp")


def test_T9_names_are_compared_with_roads_far_outside_the_district_and_with_government_names(make):
    town = make({1: {"line": [(12800, 0), (22000, 0)]},  # it leaves the district and goes on for 9 km
                 2: {"line": [(22300, 300), (22600, 300)], "name": "Avenue de l'Acacia"}}, dict(a=(12900, 10)))
    town.run()
    assert town.address("a")[1] == "de l'Anacardier"
    town.sql("insert into place.street (country, name_source, name, numbering_start, direction, label_point, provenance_id)"
             " select country, 'government', 'Rue de l''Acacia', numbering_start, direction, label_point, provenance_id"
             " from place.street limit 1")
    town.roads({1: {"line": [(12800, 0), (22000, 0)]}, 3: {"line": [(12000, 300), (12600, 300)]}})
    town.build(b=(12300, 310))
    town.run()
    assert town.address("b")[1] == "de l'Arachide"  # not Acacia (the government's) and not Anacardier (street 1)


def test_T5_two_roads_with_one_name_do_not_give_the_same_address_twice(make):
    """OpenStreetMap has Rue Neuve twice, 400 m apart, once without "Rue". "1 Rue Neuve" must be one place."""
    line = {1: {"line": [(0, 0), (600, 0)], "name": "Rue Neuve"}, 2: {"line": [(1000, 0), (1300, 0)], "name": "Neuve"},
            3: {"line": [(8000, 0), (8300, 0)], "name": "Rue Neuve"}}
    houses = dict(a=(100, 10), b=(300, 10), c=(1100, 10), far=(8100, 10))
    town = make(line, houses)
    summary = town.run()
    assert sorted(town.numbers()) == ["a", "b", "far"]  # the one with more houses, and the one 6.7 km away
    assert summary.tasks == {"street_name_twice": 1} and summary.on_repeated_name == 1
    assert town.sql("select subject from place.review_task") == [("way:2",)]
    # It stays so when the other one has more houses later, and while the first one has lost its road.
    town.build(c2=(1150, 10), c3=(1200, 10), c4=(1250, 10), a2=(200, 10))
    town.run()
    assert sorted(town.numbers()) == ["a", "a2", "b", "far"]
    town.roads({2: line[2], 3: line[3]})
    assert town.run().on_repeated_name == 4 and len(town.numbers()) == 4
    # A road with another name is numbered, and when it gets the same name its new houses wait.
    town.roads(line | {2: {"line": line[2]["line"], "name": "Rue Vieille"}})
    town.run()
    assert len(town.numbers()) == 8
    town.roads(line)
    town.build(c5=(1020, 10), a3=(400, 10))
    summary = town.run()
    assert summary.tasks == {"street_renamed_in_openstreetmap": 1, "street_name_twice": 2}
    assert town.number("c5") is None and town.number("a3") is None and len(town.numbers()) == 8


def test_T5_a_road_that_gets_the_name_of_a_generated_one_later(make):
    """A mapper writes the name that the platform has given to a street nearby."""
    first, other = {"line": [(0, 0), (600, 0)]}, [(1000, 0), (1600, 0)]
    town = make({1: first}, dict(a=(100, 10), b=(300, 10)))
    town.run()
    (name,), = town.sql("select name from place.street")
    town.roads({1: first, 2: {"line": other, "name": f"Avenue {name}"}})
    town.build(c=(1100, 10), d=(1300, 10), a2=(200, 10))
    summary = town.run()
    assert summary.tasks == {"street_name_twice": 1} and summary.on_repeated_name == 2
    assert sorted(town.numbers()) == ["a", "a2", "b"]  # the street that has numbers goes on
    # The other one was numbered under another name before: now no new house on either gets a number.
    town.roads({1: first, 2: {"line": other, "name": "Rue Vieille"}})
    town.run()
    assert sorted(town.numbers()) == ["a", "a2", "b", "c", "d"]
    town.roads({1: first, 2: {"line": other, "name": f"Rue {name}"}})
    town.build(a3=(400, 10), c2=(1200, 10))
    assert town.run().tasks["street_name_twice"] == 2 and len(town.numbers()) == 5


def test_T9_a_generated_name_is_not_that_of_a_street_whose_road_is_missing(make):
    line, far = [(0, 0), (600, 0)], [(1000, 0), (1600, 0)]
    town = make({1: {"line": line}}, dict(a=(100, 10), b=(300, 10)))
    town.run()
    (name,), = town.sql("select name from place.street")
    other = make({1: {"line": line, "name": f"Avenue {name}"}}, dict(a=(100, 10), b=(300, 10)))
    other.run()
    other.roads({2: {"line": far}})
    other.build(c=(1100, 10), d=(1300, 10))
    other.run()
    (new,), = other.sql("select name from place.street where name_source = 'generated'")
    assert new != name and len(other.numbers()) == 4


def test_T8_a_building_with_a_number_in_openstreetmap_gets_no_second_one(make):
    """The number of its sign belongs to the street behind it. Nobody gives it another one here."""
    town = make({1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(0, 60), (400, 60)], "name": "Rue 9.78"}},
                dict(a=(100, 10), b=(200, 10), c=(300, 10)), addresses=[("13", "9.78", 206, 24), ("15", "9.78", 300, 66)])
    summary = town.run()
    assert sorted(town.numbers()) == ["a", "c"] and summary.with_existing_number == 1
    assert town.sql("select property_id, details from place.review_task where kind = 'numbering_problem'") == [
        (town.property_of("b"), {"number_in_openstreetmap": True})]


def test_T7_a_task_opens_again_when_its_situation_comes_back(make):
    town = make({1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(0, 300), (400, 300)]}}, dict(a=(100, 10), b=(300, 10), x=(200, 310)))
    town.run()
    both, one = {1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(0, 300), (400, 300)]}}, {2: {"line": [(0, 300), (400, 300)]}}

    def run(roads) -> dict:
        town.roads(roads)
        return town.run().tasks

    def close(decision: str) -> None:
        town.sql("update place.review_task set status = 'done', decision = %s, decided_at = now() where status = 'open'",
                 decision, role="platformApp")

    assert run(one) == {"street_without_road": 1}
    close("the mapper is asked")
    assert run(one) == {} and run(both) == {} and run(one) == {"street_without_road": 1}
    assert town.sql("select status, details ->> 'earlier_decision', current from place.review_task") == [
        ("open", "the mapper is asked", True)]
    # A house that waits for the same reason has a task of its own, and it closes no other.
    town.build(new=(200, -18))
    assert town.run().tasks == {}  # its only road is missing: no street near, and nothing to decide yet
    assert run(both) == {} and town.number("new") is not None


def test_T7_a_street_that_loses_the_same_road_twice_and_one_that_loses_its_name(make):
    whole = {1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(-300, 0), (0, 0)]}, 3: {"line": [(0, 300), (400, 300)], "name": "Rue Longue"}}
    part = {1: whole[1], 3: whole[3]}
    town = make(whole, dict(a=(100, 10), b=(300, 10), c=(200, -18), x=(200, 310), y=(300, 310)))
    town.run()
    for decision in ("it is a path now", "again a path"):
        town.roads(part)
        assert town.run().tasks == {"street_road_changed": 1}
        town.sql("update place.review_task set status = 'done', decision = %s, decided_at = now()", decision, role="platformApp")
        town.roads(whole)
        assert town.run().tasks == {}
    # An address without a street name is not one: later houses wait until it has a name again.
    town.roads(whole | {3: {"line": [(0, 300), (400, 300)]}})
    town.build(z=(100, 310))
    assert town.run().tasks == {"street_renamed_in_openstreetmap": 1, "numbering_problem": 1} and town.number("z") is None
    town.roads(whole)
    assert town.run().tasks == {} and town.number("z") is not None


def test_T7_a_task_opens_again_when_another_reason_takes_its_place(make):
    sign = {"addresses": [("13", "9.78", 206, 24)]}
    roads = {1: {"line": [(0, 0), (400, 0)]}, 2: {"line": [(0, 60), (400, 60)], "name": "Rue 9.78"}}
    town = make(roads, dict(a=(100, 10), b=(200, 10), c=(300, 10)), **sign)
    assert town.run().tasks["numbering_problem"] == 1
    town.sql("update place.review_task set status = 'done', decision = 'it is the number of the other street', decided_at = now()",
             role="platformApp")
    assert town.run().tasks == {}
    # The sign is gone from the map, and the road is drawn through the middle of the building.
    town.roads({1: {"line": [(0, 0), (150, 0), (204, 14), (250, 0), (400, 0)]}, 2: roads[2]})
    assert town.run().tasks == {"numbering_problem": 1} and town.number("b") is None
    assert town.sql("select details from place.review_task where kind = 'numbering_problem'") == [
        ({"earlier_decision": "it is the number of the other street"},)]


def test_T7_a_part_that_was_cut_off_waits_until_somebody_decides(make):
    """Not only in the first run after the change."""
    town = make({1: {"line": [(500, 0), (900, 0)]}, 2: {"line": [(0, 0), (500, 0)]}}, dict(a=(800, 10), b=(700, -18), c=(600, 10)))
    town.run()
    cut = {1: {"line": [(500, 0), (900, 0)]}, 2: {"line": [(0, 0), (500, 0)], "kind": "tertiary"}}
    town.roads(cut)
    assert town.run().tasks == {"street_on_hold": 1}
    for name, x in (("d", 300), ("e", 200), ("f", 100)):
        town.build(**{name: (x, 10)})
        assert town.run().on_changed_road == "def".index(name) + 1 and town.number(name) is None
    assert town.sql("select details, current, status from place.review_task where kind = 'street_on_hold'") == [
        ({"reason": "cut"}, True, "open")]
    # The part that goes on is numbered as before, and the whole street when it is one road again.
    town.build(g=(750, 10))
    town.run()
    assert town.number("g") is not None and town.number("d") is None
    town.roads({1: cut[1], 2: {"line": [(0, 0), (500, 0)]}})
    town.run()
    assert all(town.number(name) for name in "defg") and len(town.sql("select id from place.street")) == 1


def test_T7_no_new_street_begins_on_a_road_where_a_house_waits(make):
    """A road is missing, and a new one is drawn beside it and farther on."""
    town = make({1: {"line": [(0, 0), (400, 0)]}, 9: {"line": [(0, -900), (400, -900)]}}, dict(a=(50, 10), b=(200, 10), c=(350, 10), z=(100, -890)))
    town.run()
    town.roads({5: {"line": [(200, 120), (1500, 120)]}, 9: {"line": [(0, -900), (400, -900)]}})
    town.build(near=(300, 90), far1=(1000, 130), far2=(1300, 130))
    for tasks in ({"street_without_road": 1, "numbering_problem": 3}, {}, {}):
        summary = town.run()
        assert summary.tasks == tasks and summary.on_changed_road == 3 and summary.streets_new == 0
    assert sorted(town.numbers()) == ["a", "b", "c", "z"]


def test_T2_two_far_properties_in_one_are_numbered_by_nobody_but_an_administrator(make):
    """The one that is kept has no street near. The building of the other one stands at street 1, 190 m away."""
    town = make({1: {"line": [(0, 0), (400, 0)]}}, dict(a=(100, 10), b=(300, 10), kept=(200, 200)))
    town.run()
    town.build(other=(200, 10))
    town.settings(0.99, 50)  # the new building becomes a property without a number
    town.run()
    town.sql("select place.merge_properties(%s, %s, 'administrator', %s, 'one compound')",
             town.property_of("kept"), town.property_of("other"), ADMINISTRATOR, role="platformApp")
    town.settings(0.05, 50)
    assert town.run().tasks == {"numbering_problem": 1} and sorted(town.numbers()) == ["a", "b"]
    assert town.sql("select details from place.review_task") == [({"far_from_its_street": True},)]
    assert town.run().tasks == {}


class NumberedWorld(World):
    """A random town whose numbers come from the whole run and the database."""

    def __post_init__(self) -> None:
        super().__post_init__()
        self.town, self.street_numbers, self.problems = None, {}, []

    def run(self) -> dict[int, Number]:
        ways = {way.id: {"line": way.line, "kind": way.kind, **({"name": way.name} if way.name else {})} for way in self.ways()}
        self.town.roads(ways)
        self.town.build(**{f"h{i}": (at.x - 4, at.y - 4) for i, (*_, at) in enumerate(self.houses)})
        before = self.town.stored()
        self.town.run()
        stored = self.town.stored()
        if set(before) - set(stored):
            self.problems.append("something stored has changed")
        again = self.town.run()
        if again.tasks or self.town.stored() != stored:
            self.problems.append("a second run on the same map did something")
        if self.draw.random() < 0.3:
            self.town.sql("update place.review_task set status = 'done', decision = 'seen', decided_at = now()"
                          " where status = 'open'", role="platformApp")
        road_of, new = {piece.id: piece.road for piece in self.pieces}, {}
        for ref, street, ways_of_it, number, suffix, side, distance in self.town.sql(
                "select split_part(v.source_ref, ':', 2), s.id, s.osm_way_ids, n.number, n.suffix, n.side, n.distance_m"
                " from place.footprint f join place.provenance v on v.id = f.provenance_id"
                " join place.address_number n on n.property_id = f.property_id join place.street s on s.id = n.street_id"):
            house = int(ref[1:])
            if house not in self.numbers:
                road, place, true_side, _ = self.houses[house]
                drawn = [piece for piece in self.pieces if piece.id in ways_of_it]
                new[house] = Number(
                    road, place, true_side, self.street_numbers.setdefault(street, len(self.street_numbers)),
                    (number, suffix), side, distance, {road_of[way] for way in ways_of_it if way in road_of} == {road},
                    not any(piece.road == road and piece.first < place < piece.last for piece in drawn))
        return new


def test_T6_T7_random_changes_of_roads_through_the_whole_run(make):
    """Roads are cut, joined, renamed, lost and found in any order, and houses arrive in between. No
    later house gets a number of the wrong street or place, nothing stored changes, and a second run
    on the same map does nothing. NAVMAP_ROAD_CHANGES_STORED says how many towns, and from which on."""
    first, count = map(int, os.environ.get("NAVMAP_ROAD_CHANGES_STORED", "0,25").split(","))
    numbers = 0
    for seed in range(first, first + count):
        world = NumberedWorld(seed)
        if len({piece.id for piece in world.pieces}) < len(world.pieces):
            continue
        world.town = make({}, {})
        world.town.settings(0.05, 50)
        world.numbers |= world.run()
        for _ in range(world.draw.randrange(1, 6)):
            for _ in range(world.draw.choice([1, 1, 2, 3])):
                world.change()
            if len({piece.id for piece in world.pieces}) < len(world.pieces):
                break
            world.add_houses(world.draw.choice([0, 2, 5]))
            new = world.run()
            assert not world.problems + world.wrong(world.numbers, new), (seed, world.log)
            world.numbers |= new
        numbers += len(world.numbers)
    assert numbers > 5 * count
