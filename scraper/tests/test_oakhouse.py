import re
from pathlib import Path

import pytest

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


def test_area_without_breadcrumb():
    """Listings in cities that Oakhouse has no area page for only name the city in the address."""
    html = (PAGES / "oakhouse-house.html").read_text(encoding="utf-8")
    html = re.sub(r"<li itemtype.*?</li>", "", html)
    html = re.sub(r"(<strong>Address</strong>).*?</li>", r"\1 5-chome, Examplecho, Yokosuka City, Kanagawa Prefecture</li>", html)
    p = parse_listing(html, "house", 9)
    assert (p["area_path"], p["prefecture"], p["region"], p["ward"]) == (["kanagawa", "yokosuka"], "Kanagawa", "Yokosuka", "Yokosuka")


def test_rooms():
    soon, now, full = house()["rooms"]
    assert (soon["id"], soon["number"], soon["status"], soon["available_from"]) == ("106", "1", "soon", "2027-01-15")
    assert (soon["rent"], soon["maintenance"], soon["monthly_total"], soon["contract_fee"]) == (74000, 16000, 90000, 50000)
    assert (soon["size_m2"], soon["room_type"], soon["floor_plan"], soon["max_occupancy"]) == (9.9, "Single Room", "1R", 2)
    assert (now["status"], now["available_from"], now["monthly_total"]) == ("available", None, 88000)
    assert full["status"] == "full"


def test_campaign():
    html = (PAGES / "oakhouse-house.html").read_text(encoding="utf-8")
    html = html.replace("<p><span>¥50,000</span></p>", '<p><del>¥50,000</del><br>¥<span class="ext-large">0</span></p>')
    html = html.replace("<p>¥<span>74,000</span></p>", "<p><del>¥74,000</del><br>¥<span>69,000</span></p>")
    html = html.replace("<span>¥90,000</span>", "<del>¥90,000</del><br><span>¥85,000</span>")
    html += '<a class="js-modal_open c-button ext-sub" data-url="/eng/house/show/campaign_modal/1"> ¥50、000 Off Contract Fee!! </a>'
    p = parse_listing(html, "house", 9)
    room = p["rooms"][0]
    assert room["contract_fee"] == 0
    assert (room["rent"], room["maintenance"], room["monthly_total"]) == (74000, 16000, 90000)  # the lower rent ends
    assert p["discounts"] == ["¥50,000 Off Contract Fee", "Smart Member"]


@pytest.mark.parametrize("date, status", [("2026/12/29", "available"), ("2026/11/21", "available"), ("2026/12/30", "soon")])
def test_move_in_date_that_has_passed(date, status):
    page = (PAGES / "oakhouse-house.html").read_text(encoding="utf-8")
    assert parse_listing(page.replace("2027/01/15", date), "house", 9)["rooms"][0]["status"] == status
    page = (PAGES / "oakhouse-apartment.html").read_text(encoding="utf-8")
    page = page.replace("Move-in date negotiable", f"Vacancy soon {date} ~")
    assert parse_listing(page, "apartment", 9)["rooms"][0]["status"] == status


@pytest.mark.parametrize("floor, label, number", [
    ("2", None, 2), ("-1", None, -1), ("0", None, None), (None, "3F", 3), (None, "0F", None), (None, None, None)])
def test_floor(floor, label, number):
    assert am.floor_number({"attrs": {"floor": floor} if floor else {}, "floor_label": label}) == number


@pytest.mark.parametrize("room, number", [
    ("302", 3), ("1204", 12), ("A-201", 2), ("108B", 1), ("03", None), ("B101", None), ("001", None), ("-", None)])
def test_floor_from_the_room_number(room, number):
    assert am.floor_number({"attrs": {"floor": "0"}, "number": room}) == number
    assert am.floor_number({"attrs": {"floor": "5"}, "number": room}) == 5


def test_amenities():
    p = house()
    building, contract = am.property_amenities(p)
    assert building == {"shared_bidet", "shared_washer", "free_internet"}
    assert contract == {"short_term", "no_deposit", "age_40_plus", "utilities_included"}
    keys = am.unit_amenities(p, p["rooms"][0], building, contract)
    assert {"aircon", "corner", "balcony", "two_people", "floor2", "women_only", "foreigners_ok"} <= keys
    assert "private_bath" not in keys  # a share house's shower is the shared one


def test_brokered_apartment():
    p = parse("oakhouse-apartment.html", "apartment")
    assert (p["name_missing"], p["name"]) == (True, "Apartment near Shiki Station (Niiza)")  # oakhouse.jp leaves some unnamed
    (room,) = p["rooms"]
    assert (room["id"], room["status"], room["rent"], room["maintenance"], room["monthly_total"]) == ("1003", "available", 70000, 8000, 78000)
    assert (room["size_m2"], am.floor_number(room), room["type_key"]) == (16.5, 10, "card")
    keys = am.unit_amenities(p, room, set(), {"no_deposit"})
    assert {"private_bath", "private_kitchen", "balcony", "floor2", "no_key_money"} <= keys
    assert "no_deposit" not in keys  # the unit's own fees win over the building's terms


def lease(plan="1K", fees=None, terms=(), **facilities):
    """Amenities of a room in a brokered apartment that lists these facilities."""
    label = lambda names: [{"label": n, "icon": None} for n in names]
    room = {"type_key": "card", "floor_plan": plan, "features": [], "requirements": [], "attrs": {}, "fees": fees or {},
            "facilities": {category: label(names) for category, names in facilities.items()}}
    p = {"kind": "apartment", "terms": label(terms), "room_types": [], "shared_facilities": {}, "rooms": [room]}
    return am.unit_amenities(p, room, *am.property_amenities(p))


@pytest.mark.parametrize("plan, kitchen", [("1R", True), ("1K", True), ("2SLDK", True), (None, False)])
def test_kitchen_of_a_brokered_apartment(plan, kitchen):
    assert ("private_kitchen" in lease(plan)) == kitchen


def test_brokered_apartment_that_lists_little():
    assert {"private_bath", "private_toilet"} <= lease(water=["Separated bath and toilet", "Separate basin"])
    keys = lease(water=["Washlet"])
    assert "private_toilet" in keys and "private_bath" not in keys
    assert {"internet", "free_internet"} <= lease(internet=["Internet available", "Internet usage fee: free"])
    assert not {"free_internet", "utilities_included"} & lease(internet=["Internet available"])


def test_guarantor_company():
    assert "no_guarantor" not in lease(terms=["No guarantor", "Guarantor Company Required"])
    assert "no_guarantor" in lease(terms=["No guarantor", "No guarantor company"])


def test_free_rent_is_a_campaign():
    assert "campaign" in lease(fees={"Free Rent": "1month"})
    assert "campaign" not in lease(fees={"Free Rent": "None"}) | lease()
