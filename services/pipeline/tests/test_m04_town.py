"""Milestone 4 on a hand-made town, in real test databases: T1, T2, T3, T6, T7 and T8.

The town is small enough to work out every number by hand. The street called A below runs
from west to east, so its numbers start in the east: houses on its north side are on the
right and get even numbers.
"""

from __future__ import annotations

import pytest

from addressing import job
from addressing.area import AddressingError, District
from addressing.naming import NamingError
from m04_tools import ADMIN, Town, bounds, fresh_databases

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


@pytest.fixture
def town(tmp_path) -> Town:
    if not ADMIN:
        for test in ("T1", "T2", "T7"):
            print(f"\nBLOCKED-TEST {test} needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL.")
        pytest.skip("no database")
    made = Town(fresh_databases(), tmp_path, DISTRICT)
    made.roads(ROADS, WALLS, ADDRESSES)
    made.build(**HOUSES)
    made.settings(0.3, 50)
    return made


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
    # under new way numbers, and street F goes on for 200 m to the north, past its old start.
    del roads[6], roads[3], roads[1]
    roads[61] = {"line": [(0, -400), (500, -400)]}
    roads[6] = {"line": [(500, -400), (1000, -400)]}
    roads[11] = {"line": [(0, 0), (200, 0)]}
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
    assert (1,) in ways and (3,) in ways  # a street whose road is gone stays, with its name and numbers
    assert town.number("f_new_left") == "1" and town.number("f_new_right") is None
    assert town.sql("select distance_m from place.address_number where property_id = %s",
                    town.property_of("f_new_left")) == [(-100.0,)]  # 100 m before the start, which stays where it was
    assert sorted(set(town.tasks()) - set(first_task)) == [
        ("number_before_first", "property"), ("street_without_road", "street")]
    assert summary.tasks == {"street_without_road": 2, "number_before_first": 1}
    assert summary.streets_new == 0  # nobody new lives on the redrawn street A, so it gets no second name
    assert town.run().tasks == {}


def test_T7_every_change_of_a_road_reaches_an_administrator(town):
    town.run()
    stored = town.stored()
    street = {tuple(ways): street_id for street_id, ways in town.sql("select id, osm_way_ids from place.street")}
    b, d, e, f = street[(2,)], street[(5,)], street[(6,)], street[(7,)]

    def task(kind: str, of) -> list[tuple]:
        return town.sql("select details, status, decision from place.review_task where kind = %s and street_id = %s", kind, of)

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
    assert run(roads) == {"street_named_in_openstreetmap": 1, "street_road_changed": 1}
    assert task("street_named_in_openstreetmap", b) == [({}, "open", None)]
    assert task("street_road_changed", d) == [({"name_lost": True}, "open", None)]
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
    assert task("street_road_changed", d) == [({"name_lost": True}, "done", "the sign is still there")]
    # A new road with one name makes E and F a single street. E has more of it, so F loses its road.
    roads[72] = {"line": [(-300, -400), (0, -400)]}
    roads |= {way: {"line": roads.get(way, {}).get("line"), "name": "Rue Longue"} for way in (6, 63, 72, 7)}
    assert run(roads) == {"street_named_in_openstreetmap": 1, "street_road_changed": 1}
    assert task("street_road_changed", f) == [({"road_taken_by_another_street": True}, "open", None)]
    assert len(task("street_named_in_openstreetmap", e)) == 1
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
    admin = "00000000-0000-4000-8000-000000000001"

    def call(function: str, *values) -> list[tuple]:
        marks = ", ".join(["%s"] * len(values))
        return town.sql(f"select place.{function}({marks}, 'administrator', %s, 'review of the block')",
                        *values, admin, role="platformApp")

    def activate(house: str, p_number: str) -> None:
        prop = town.property_of(house)
        unit = town.sql("insert into place.unit (property_id, kind) values (%s, 'residential') returning id",
                        prop, role="platformApp")[0][0]
        town.sql("update place.unit set state = 'active' where id = %s", unit, role="platformState")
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
    call("merge_properties", keep, gone)
    assert prop("a_n100") == keep and town.sql("select merged_into from place.property where id = %s", gone) == [(keep,)]
    assert town.sql("select number from place.address_number where property_id = %s and superseded_at is null", gone) == [(4,)]
    # Merge: 8 (nobody activated it) goes into 6. Number 8 is withdrawn and never given again.
    keep, gone = prop("a_n60"), prop("a_n20")
    call("merge_properties", keep, gone)
    assert town.sql("select number, superseded_at is not null from place.address_number where property_id = %s", gone) == [(8, True)]
    street = town.sql("select street_id from place.address_number where property_id = %s", gone)[0][0]
    with pytest.raises(Exception, match="address_number_never_shared"):
        town.sql("insert into place.address_number (street_id, property_id, source, number, side, distance_m)"
                 " values (%s, %s, 'platform', 8, 'right', 1)", street, prop("lonely"))
    for wrong in ((keep, keep), (prop("a_n140"), gone), (prop("lonely"), prop("a_s300"))):
        with pytest.raises(Exception, match="cannot be merged|keep the property that has the house number"):
            call("merge_properties", *wrong)

    # Split: one building of the walled compound 3 (activated) becomes a property of its own.
    old = prop("yard1")
    second = town.sql("select f.id from place.footprint f join place.provenance v on v.id = f.provenance_id"
                      " where v.source_ref like '%%:yard2:%%'")[0][0]
    new = call("split_property", old, [second])[0][0]
    assert prop("yard2") == new != old and town.number("yard1") == "3" and town.number("yard2") is None
    assert town.sql("select v.source, p.confidence from place.property p join place.provenance v"
                    " on v.id = p.provenance_id where p.id = %s", new) == [("administrator", 1)]
    for wrong in ([], [second], [town.sql("select id from place.footprint where property_id = %s", old)[0][0]]):
        with pytest.raises(Exception, match="name some, and not all"):
            call("split_property", old, wrong)
    # Correction: the house stands 8 m further south, and its entrance is known. The number stays.
    call("correct_property", prop("a_s40"), "SRID=4326;POINT(-1.4996 12.3998)", "SRID=4326;POINT(-1.4996 12.39985)")
    assert town.number("a_s40") == "5"
    # A wrong number is withdrawn, but never one that somebody activated.
    with pytest.raises(Exception, match="an activated address cannot be changed here"):
        call("withdraw_number", prop("a_s40"))
    call("withdraw_number", prop("a_s300"))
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
                      "update place.address_number set superseded_at = now()",
                      "update place.footprint set outline = outline"):
        with pytest.raises(Exception, match="permission denied"):
            town.sql(statement, role="platformApp")
    with pytest.raises(Exception, match="only through a recorded merge or split"):
        town.sql("update place.footprint set property_id = %s where property_id = %s", old, new, role="platformApp")


def test_a_run_needs_its_settings_and_the_right_building_file(town):
    town.sql("delete from ops.setting where key = 'compound_confidence'")
    with pytest.raises(AddressingError, match="compound_confidence has no value for BF"):
        town.run()
    assert town.sql("select count(*) from place.footprint") == [(0,)]  # nothing of a failed run is stored
