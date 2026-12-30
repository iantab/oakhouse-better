from pathlib import Path

import pytest

import amenities as am
import xross

PAGES = Path(__file__).parent / "pages"
DETAIL = (PAGES / "xross-house.html").read_text(encoding="utf-8")
ROOMS = (PAGES / "xross-rooms.html").read_text(encoding="utf-8")
PATH = "sharehouse/tokyo/city/taito/xross-12"


def parse(detail=DETAIL, rooms=ROOMS):
    return xross.parse_xross(detail, rooms, 12, PATH)


def test_building():
    p = parse()
    assert (p["id"], p["kind"], p["category"], p["name"]) == (100012, "house", "SHAREHOUSE", "04 Xross Example 1")
    assert (p["lat"], p["lng"]) == (35.708527, 139.77851)
    assert (p["postcode"], p["address"], p["address_ja"]) == ("110-0015", "1-20 Example, Taito-ku, Tokyo", "東京都台東区例1-20")
    assert p["area_path"] == ["tokyo", "ueno-asakusa-toyosu", "taito"]
    assert p["operator_stations"] == [{"station": "Ueno", "walk_min": 5}, {"station": "Inaricho", "walk_min": 9}]
    assert (am.structure(p), am.built_year(p, 2026)) == ("rc", 1977)
    assert p["building"]["Registration fee"] == "50,000 yen → 30,000 yen"  # the amount, not how to pay it
    assert p["building"]["Contract Period"] == "One-year fixed-term lease. You can move out early with one month's notice."


@pytest.mark.parametrize("graph", ["null", '["x"]', '[{"@type": "Accommodation", "address": "Tokyo"}]', "not json"])
def test_japanese_address_is_optional(graph):
    page = DETAIL[: DETAIL.index('"@graph":')] + f'"@graph": {graph}}}</script>'
    assert parse(page)["address_ja"] is None


def test_unfamiliar_price_line_leaves_rent_unknown():
    first = parse(rooms=ROOMS.replace("Rent 40,000 yen", "Rent 45,000 yen → 40,000 yen"))["rooms"][0]
    assert (first["rent"], first["maintenance"], first["monthly_total"]) == (None, None, 56500)


def test_early_application_is_not_a_discount():
    p = parse()
    assert p["discounts"] == ["No initial fee"]
    assert len(p["terms"]) == 3


def test_rooms():
    first, second = parse()["rooms"]
    assert (first["id"], first["number"], first["room_type"]) == ("90", "11", "Semi-private")
    assert (first["rent"], first["maintenance"], first["monthly_total"], first["contract_fee"]) == (40000, 16500, 56500, 30000)
    assert (first["status"], first["available_from"]) == ("soon", "2027-01-27")
    assert (first["size_m2"], first["max_occupancy"], first["attrs"]) == (8.4, 2, {"gender": "W"})
    assert [i["label"] for i in first["facilities"]["Storage"]] == ["Hanger rack", "Futon"]
    assert (second["room_type"], second["status"], second["available_from"]) == ("Private room", "full", None)
    assert second["attrs"] == {}
    assert second["size_m2"] == 8.4  # not in the room list, so from the overview


@pytest.mark.parametrize("day, status, available_from", [
    ("2027/01/05", "available", None),  # the earliest date Xross gives on 29 December
    ("2027/01/06", "soon", "2027-01-06"),
])
def test_rooms_that_are_empty_now(day, status, available_from):
    room = parse(rooms=ROOMS.replace("2027/01/27", day))["rooms"][0]
    assert (room["status"], room["available_from"]) == (status, available_from)


def test_floor_area_range_says_nothing_about_a_room():
    assert parse(DETAIL.replace("8.4㎡", "7.0～8.4㎡"))["rooms"][1]["size_m2"] is None


@pytest.mark.parametrize("prop_type, kind, women", [
    ("Share house", "house", False),
    ("Share house (Women only)", "house", True),
    ("Furnished apartment", "apartment", False),
    ("Furnished apartment (Women only)", "apartment", True),
])
def test_property_type(prop_type, kind, women):
    p = parse(DETAIL.replace("Share house  (Some are for women only)", prop_type))
    assert p["kind"] == kind
    assert ("gender" in p["rooms"][1]["attrs"]) == women


def test_amenities():
    p = parse()
    building, contract = am.xross_property_amenities(p)
    assert building == {"shared_washer", "elevator", "free_internet", "bike_parking"}
    assert contract == {"no_deposit", "no_key_money", "campaign", "short_term", "foreigners_ok", "utilities_included"}
    assert {"two_people", "women_only", "furnished"} <= am.xross_unit_amenities(p["rooms"][0], building, contract)


@pytest.mark.parametrize("internet", ["WiFi (free)", "Free Wi-Fi"])
def test_free_internet_of_an_apartment(internet):
    room = {**parse()["rooms"][0], "facilities": {"Internet": [{"label": internet}]}}
    assert "free_internet" in am.xross_unit_amenities(room, set(), set())


def test_utilities_that_are_not_all_included():
    assert "utilities_included" not in am.xross_property_amenities(parse(DETAIL.replace("<li>Gas</li>", "")))[1]


def test_unknown_layout_is_an_error():
    with pytest.raises(ValueError, match="layout"):
        parse('<h1 class="c-ttl03">04 Xross Example 1</h1>')


def test_cached_page_with_an_old_layout_is_refetched(tmp_path, monkeypatch):
    monkeypatch.setattr(xross, "DETAIL_CACHE", tmp_path)
    fetcher = xross.Fetcher(0, 7)
    page = DETAIL + '<meta name="csrf-token" content="t">'
    fetched = []

    class Response:
        status_code, text = 200, page

        def raise_for_status(self):
            pass

    monkeypatch.setattr(fetcher.client, "get", lambda url: fetched.append(url) or Response())
    xross._write_gz(xross._detail_path(12), '<h1 class="c-ttl03">old</h1>')
    assert fetcher.detail(12, PATH) == page
    assert fetcher.detail(12, PATH) == page  # now cached
    assert fetched == [f"https://x-house.co.jp/en/{PATH}/"]


def unit(xid, name, number, address="東京都台東区例1-20", age="49 year", lat="35.708527"):
    detail = (DETAIL.replace("Share house  (Some are for women only)", "Furnished apartment")
              .replace('04 Xross Example<span class="nb"> 1</span>', name).replace("東京都台東区例1-20", address)
              .replace("49 year", age).replace("35.708527", lat))
    rooms = ROOMS.split('<div class="tab-cont">')
    rooms = rooms[0] + '<div class="tab-cont">' + rooms[1].replace(">11<", f">{number}<").replace("room-90", f"room-{xid}")
    return xross.parse_xross(detail, rooms, xid, PATH)


def test_apartment_units_are_grouped_by_building():
    grouped = xross.group_apartments([unit(1, "AP22 Sunrise 101 (Ueno)", "101"), unit(2, "AP23 Sunrise 302 (Ueno)", "302"),
                                      unit(3, "AP24 Sunset 201 (Ueno)", "201")])
    assert [(p["name"], [r["id"] for r in p["rooms"]]) for p in grouped] == [("Sunrise", ["1", "2"]), ("Sunset", ["3"])]
    assert [am.floor_number(r) for r in grouped[0]["rooms"]] == [1, 3]
    assert (grouped[0]["id"], [r["listing"] for r in grouped[0]["rooms"]]) == (100001, [100001, 100002])


@pytest.mark.parametrize("name, number, building", [
    ("AP870, Yun Heights, Room 2", "2号室", "Yun Heights"),
    ("Sky Court Shinagawa 3rd, Room 305", "305", "Sky Court Shinagawa 3rd"),
    ("Junepalace Chiba No. 05 Room 201", "201", "Junepalace Chiba No. 05"),
    ("Lions Mansion Okachimachi 3rd, 402", "402", "Lions Mansion Okachimachi 3rd"),
    ("Forum Inn Tokyo 11: 05", "1105", "Forum Inn Tokyo"),
    ("Pair Palace Miyanosaka 204（Miyanosaka/Kyodo）", "204", "Pair Palace Miyanosaka"),
    ("\u200b\u200bTiara Ikejiri 201", "201", "Tiara Ikejiri"),
    ("La Résidence de Luxe 101 Women-Only Properties", "101", "La Résidence de Luxe"),
    ("Top Room Shinagawa 101", "101", "Top Room Shinagawa"),
    ("101", "101", "101"),
])
def test_building_name(name, number, building):
    assert xross.group_apartments([unit(1, name, number)])[0]["name"] == building


@pytest.mark.parametrize("other", [
    {"name": "Maison de Hervet 202", "address": "東京都台東区例1‐20-5"},  # the building's number, and another hyphen
    {"name": "Maison de Hervet 202", "address": "東京都台東区 例1-20", "lat": "35.7"},
    {"name": "Maison de Hervét 202 (Ueno)"},
    {"name": "Maison de Herbet 202"},  # another translation
])
def test_one_building_with_two_spellings(other):
    [building] = xross.group_apartments([unit(1, "Maison de Hervet 101", "101"), unit(2, number="202", **other)])
    assert len(building["rooms"]) == 2


@pytest.mark.parametrize("name, other", [
    ("Maison de Hervet", {"name": "Maison de Herbet", "age": "40 year"}),
    ("Maison de Hervet", {"name": "Maison de Herbet", "lat": "35.7"}),
    ("Maison de Hervet", {"name": "Maison de Hervet", "address": "東京都台東区例1-21"}),
    ("Excel Kono", {"name": "Prestige Villa"}),
    ("メゾン", {"name": "コーポ"}),
    ("Sky House Building A", {"name": "Sky House Building B"}),
    ("Garden Heim", {"name": "Garden Heim II"}),
    ("Estate City 5A", {"name": "Estate City 5B"}),
    ("Junepalace No. 22", {"name": "Junepalace No. 23"}),
    ("Librea Yoshizuka South Building", {"name": "Librea Yoshizuka North Building"}),
])
def test_buildings_that_only_look_alike(name, other):
    assert len(xross.group_apartments([unit(1, name, "101"), unit(2, number="202", **other)])) == 2


def test_building_goes_by_the_name_most_units_have():
    units = [unit(1, "Sixteen Coat 101", "101"), unit(2, "Sixteen Court 102", "102"), unit(3, "Sixteen Court 103", "103")]
    assert [p["name"] for p in xross.group_apartments(units)] == ["Sixteen Court"]


def test_room_without_an_id_gets_one_that_no_other_listing_has():
    first = parse(rooms=ROOMS.replace('id="room-90"', ""))["rooms"][0]
    assert first["id"] == f"12-0-{first['number']}"
