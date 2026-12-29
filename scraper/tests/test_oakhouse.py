from pathlib import Path

import amenities as am
from parse import parse_listing

PAGES = Path(__file__).parent / "pages"


def parse(name, kind):
    return parse_listing((PAGES / name).read_text(encoding="utf-8"), kind, 9)


def house():
    return parse("oakhouse-house.html", "house")


def test_building():
    p = house()
    assert (p["name"], p["category"], p["url"]) == ("EXAMPLE NAKANO", "SHAREHOUSE", "https://www.oakhouse.jp/eng/house/9")
    assert p["area_path"] == ["tokyo", "shinjuku-takadanobaba-nakano-koenji", "nakano"]
    assert (p["prefecture"], p["region"], p["ward"]) == ("Tokyo", "Shinjuku - Nakano", "Nakano")
    assert (p["lat"], p["lng"], p["address"]) == (35.708, 139.683, "Tokyo-to Nakano-ku Examplecho")
    assert [(s["station"], s["walk_min"]) for s in p["operator_stations"]] == [("Higashi Nakano", 8), ("Higashi Nakano", 7)]
    assert (am.structure(p), am.built_year(p, 2026)) == ("wood", 1998)
    assert p["discounts"] == ["Smart Member"]
    assert p["_codes"] == {"direction": {"3": "South"}}


def test_rooms():
    soon, now, full = house()["rooms"]
    assert (soon["id"], soon["number"], soon["status"], soon["available_from"]) == ("106", "1", "soon", "2027-01-15")
    assert (soon["rent"], soon["maintenance"], soon["monthly_total"], soon["contract_fee"]) == (74000, 16000, 90000, 50000)
    assert (soon["size_m2"], soon["room_type"], soon["floor_plan"], soon["max_occupancy"]) == (9.9, "Single Room", "1R", 2)
    assert (now["status"], now["available_from"], now["monthly_total"]) == ("available", None, 88000)
    assert full["status"] == "full"


def test_amenities():
    p = house()
    building, contract = am.property_amenities(p)
    assert building == {"shared_bidet", "shared_washer"}
    assert contract == {"short_term", "no_deposit", "age_40_plus"}
    keys = am.unit_amenities(p, p["rooms"][0], building, contract)
    assert {"aircon", "corner", "balcony", "two_people", "floor2", "women_only", "foreigners_ok"} <= keys
    assert "private_bath" not in keys  # a share house's shower is the shared one


def test_brokered_apartment():
    p = parse("oakhouse-apartment.html", "apartment")
    assert (p["name_missing"], p["name"]) == (True, "Apartment near Shiki Station")  # oakhouse.jp leaves some unnamed
    (room,) = p["rooms"]
    assert (room["id"], room["status"], room["rent"], room["maintenance"], room["monthly_total"]) == ("1003", "available", 70000, 8000, 78000)
    assert (room["size_m2"], am.floor_number(room), room["type_key"]) == (16.5, 10, "card")
    keys = am.unit_amenities(p, room, set(), {"no_deposit"})
    assert {"private_bath", "balcony", "floor2", "no_key_money"} <= keys
    assert "no_deposit" not in keys  # the unit's own fees win over the building's terms
