"""Normalise Oakhouse's free-text facilities into a fixed set of filterable amenity keys.

Matching uses the facility icon name first (stable: /svg/icn-<name>.svg) and falls
back to label text. Each unit gets a set of keys drawn from three levels:
room (its own facilities + its room type's + data-* attributes), building
(shared facilities) and contract (terms + move-in requirements).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

# key, label shown in the UI, group, icons, label regex
AMENITIES: list[tuple[str, str, str, set[str], str | None]] = [
    # Room
    ("private_toilet", "Private toilet", "room", {"toilet"}, r"^Toilet$"),
    ("private_bath", "Private bath/shower", "room", {"bathroom", "shower"}, r"^(Bathroom|Shower)$"),
    ("bath_toilet_separate", "Separate bath & toilet", "room", {"bath_toilet_separated"}, r"Separated bath and toilet"),
    ("washlet", "Bidet toilet (Washlet) in room", "room", {"washlet"}, r"Washlet"),
    ("private_kitchen", "Private kitchen", "room", {"kitchen"}, r"^Kitchen$"),
    ("private_sink", "Sink / basin in room", "room", {"sink", "separate_sink", "wetarea"}, r"basin"),
    ("washer_in_room", "Washing machine in room", "room", {"laundry"}, r"^Washing machine"),
    ("aircon", "Air conditioner", "room", {"air_conditioner"}, r"Air conditioner"),
    ("fridge", "Refrigerator", "room", {"refrigerator"}, r"Refrigerator"),
    ("microwave", "Microwave", "room", {"microwave_oven"}, r"Microwave"),
    ("desk", "Desk & chair", "room", {"desk_chair"}, r"Desk and chair"),
    ("furnished", "Furnished", "room", {"furnished"}, r"[Ff]urnished"),
    ("balcony", "Balcony / veranda", "room", {"balcony", "veranda"}, r"Balcony|Veranda"),
    ("internet", "Internet in room", "room", {"wifi", "internet_cable", "internet_compatible"}, r"Wireless|Wired|Internet"),
    ("corner", "Corner room", "room", {"pos_corner"}, r"Corner room"),
    ("near_toilet", "Close to a toilet", "room", {"pos_toilet"}, r"Close to a toilet"),
    ("tatami", "Japanese-style (tatami)", "room", {"style_japanese"}, r"Interior: Japanese"),
    ("two_people", "2 people OK", "room", {"2people_stay"}, None),
    ("loft", "Loft", "room", set(), None),  # Xross only
    ("video_intercom", "Intercom with monitor", "room", set(), None),  # Xross only
    # Building (shared)
    ("shared_bidet", "Shared bidet toilet", "building", set(), r"bidet"),
    ("bathtub", "Bathtub (shared)", "building", {"bathroom", "bigbath", "bathtub"}, r"^(Bathroom|Large bath|Bath tub)$"),
    ("shared_washer", "Shared washing machine", "building", {"washing_machine"}, r"Washing machine"),
    ("dryer", "Clothes dryer", "building", {"dryer_machine"}, r"^Dryer$"),
    ("lounge", "Shared lounge", "building", {"shared_lounge", "large_lounge"}, r"lounge"),
    ("women_toilet", "Women-only toilet", "building", {"only_womens_restroom"}, r"Toilet Female only"),
    ("autolock", "Entrance auto-lock", "building", {"automatic_lock"}, r"auto-lock"),
    ("elevator", "Elevator", "building", {"elevator"}, r"Elevator"),
    ("delivery_box", "Delivery box", "building", {"deliverylocker"}, r"Delivery box"),
    ("bike_parking", "Bicycle parking", "building", {"parkingcycle"}, r"Bicycle parking"),
    ("moto_parking", "Scooter/motorbike parking", "building", {"motorbikes_parking"}, r"(?i)motorcycle parking"),
    ("car_parking", "Car parking", "building", {"parkingcar"}, r"^Car parking$"),  # also listed per room
    ("security_camera", "Security camera", "building", {"security_camera"}, r"(?i)surveillance camera"),
    ("gym", "Gym", "building", {"gym"}, r"gym"),
    ("coworking", "Coworking space", "building", {"coworking_space"}, r"Coworking"),
    ("free_internet", "Free internet", "building", {"internet_free_wifi"}, r"Free Internet|usage fee: free"),
    ("barrier_free", "Barrier-free", "building", set(), r"(?i)barrier[- ]free"),
    ("pool", "Swimming pool", "building", set(), r"(?i)swimming pool"),
    # Contract
    ("foreigners_ok", "Foreigners welcome", "contract", {"worldwide"}, r"Foreign Residents Allowed"),
    ("short_term", "Short-term OK", "contract", {"monthly"}, r"Short-Term Rental|Monthly available"),
    ("no_deposit", "No security deposit", "contract", set(), r"^No security deposit$"),
    ("no_key_money", "No key money", "contract", set(), r"^No Key Money$"),
    ("utilities_included", "Utilities included", "contract", set(), None),
    ("no_guarantor", "No guarantor needed", "contract", set(), r"^No guarantor company$"),  # and so no guarantor
    ("no_brokerage", "No brokerage fee", "contract", set(), r"^No brokerage Fee$"),
    ("guests_ok", "Overnight guests OK", "contract", {"overnight_guest_ok"}, r"Accommodation for friends"),
    ("non_smoking", "Non-smoking building", "contract", {"nosmoking"}, r"Non-Smoking"),
    ("pets_ok", "Pets allowed", "contract", set(), r"(?i)^pet[- ]friendly$|^pets? (ok|allowed)$"),  # not "Pets are negotiable"
    ("age_40_plus", "Ages 40+ accepted", "contract", set(), None),
    ("women_only", "Women only", "contract", set(), None),
    ("men_only", "Men only", "contract", set(), None),
    ("campaign", "Campaign / discount", "contract", set(), None),
    ("floor2", "2nd floor or higher", "room", set(), None),
]
GROUPS = {"room": "Room", "building": "Building", "contract": "Contract"}
_COMPILED = [(k, g, icons, re.compile(rx) if rx else None) for k, _, g, icons, rx in AMENITIES]

# Keys that also match outside their display group (brokered apartments list everything per room)
ANY_GROUP = {"car_parking", "free_internet"}

unmatched: Counter[tuple[str, str, str | None]] = Counter()


# Facilities that exist almost everywhere or aren't worth filtering on; don't report them as unmapped.
IGNORED_ICONS = {
    "light", "tv_antenna", "curtain", "individual_mailbox", "mailboxes", "style_western", "sunlight",
    "daylight_window", "window", "storage", "outdoor_clothes_airer", "indoor_closeths_airer", "flooring",
    "table", "sofa", "rice_cooker", "toaster", "oven", "frying_pan", "plates", "pot", "utencils",
    "pos_stairs", "pos_lounge", "pos_smoking", "cable_tv", "single", "semi_double", "double", "queen_bed",
    # shared equipment most houses have (room-level uses of these icons still match above)
    "microwave_oven", "kitchen", "sharedkitchen", "shower", "cleaner", "iron", "dryer", "dry_space", "food_stocker",
    "unisex_restroom", "unisex_washroom", "only_mens_restroom", "powder_room", "smokingroom",
    # internet type, not whether it's free
    "internet_fiber_line", "internet_cable", "internet_nuro", "internet_pocket_wifi", "internet_no_internet",
    # rare extras
    "terrace", "garden", "field", "theater", "rooftop", "library", "soundproof_room", "rental_bicycles",
    "shared_pc", "office", "basketball_court",
}
IGNORED_LABELS = re.compile(r"^(Man / Woman|Woman Only|Man Only|Close to |Kitchen stove|Long-term lease|"
                            r".*Required$|Invitation of friends|Overnight stays|"
                            # women_only comes from each room's gender attribute instead
                            r"No guarantor$|No Guarantor Deposit$|No furnitures and appliances$|Women only$|Women-only rooms|"
                            r"AU$|Netflix$|"
                            # brokered-apartment move-in notes with no filter
                            r"Pets are negotiable$|Instruments are negotiable$|Students welcome$)")


def _match(items: Iterable[dict[str, Any]], *groups: str) -> set[str]:
    keys = set()
    for item in items:
        icon, label = item.get("icon"), item.get("label", "")
        hit = False
        for key, g, icons, rx in _COMPILED:
            if g not in groups and key not in ANY_GROUP:
                continue
            if (icon and icon in icons) or (rx and rx.search(label)):
                keys.add(key)
                hit = True
        if not hit and icon not in IGNORED_ICONS and not IGNORED_LABELS.match(label):
            unmatched[("/".join(groups), label[:60], icon)] += 1
    return keys


def _flatten(cats: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    return [i for items in cats.values() for i in items]


def property_amenities(prop: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Building-level and property-wide contract amenities."""
    building = _match(_flatten(prop["shared_facilities"]), "building")
    contract = _match(prop["terms"], "contract", "room")
    # Oakhouse listings never state an age limit (Xross ones always do; see xross_property_amenities)
    if not any(re.search(r"\bage\b|years old", t["label"], re.I) for t in prop["terms"]):
        contract.add("age_40_plus")
    # Oakhouse's own buildings: electricity, gas and water are in the maintenance fee and internet is free
    # (oakhouse.jp/eng/apartment/qa/16, oakhouse.jp/eng/sharehouse). Brokered ones, with a card per unit, are plain leases.
    if not any(r.get("type_key") == "card" for r in prop["rooms"]):
        building.add("free_internet")
        contract.add("utilities_included")
    return building, contract


def _is_none_fee(value: str | None) -> bool:
    return value is not None and bool(re.fullmatch(r"\s*(None|なし|-|0|0 ?months?|¥0)\s*", value, re.I))


def unit_amenities(prop: dict[str, Any], room: dict[str, Any], building: set[str], contract: set[str]) -> set[str]:
    room_type = next((t for t in prop["room_types"] if t["key"] == room.get("type_key")), None)
    room_items = (
        _flatten(room_type["facilities"]) if room_type else []
    ) + _flatten(room.get("facilities", {})) + room.get("specific_facilities", []) + room["features"]
    keys = _match(room_items, "room") | building | _match(room["requirements"], "contract", "room")

    # Brokered apartments state their own deposit/key money per unit; trust that over the
    # property-wide terms box.
    fees = room.get("fees", {})
    unit_contract = set(contract)
    if "Security deposit" in fees:
        unit_contract.discard("no_deposit")
        if _is_none_fee(fees["Security deposit"]):
            unit_contract.add("no_deposit")
    if "Key money" in fees:
        unit_contract.discard("no_key_money")
        if _is_none_fee(fees["Key money"]):
            unit_contract.add("no_key_money")
    if "Free Rent" in fees and not _is_none_fee(fees["Free Rent"]):
        unit_contract.add("campaign")
    keys |= unit_contract

    if room.get("type_key") == "card":
        # Some only list "Separated bath and toilet" or "Washlet"
        if "bath_toilet_separate" in keys:
            keys |= {"private_bath", "private_toilet"}
        if "washlet" in keys:
            keys.add("private_toilet")
        # None list their kitchen, but a floor plan names it (1K, 2LDK), and a 1R is one room with the kitchen in it
        if re.search(r"K|1R", room.get("floor_plan") or ""):
            keys.add("private_kitchen")

    a = room["attrs"]
    yes = lambda name: a.get(name) == "0"  # Oakhouse uses ○/× → "0" yes, "X" no
    if yes("bathroom"):
        keys.add("private_bath")
    if yes("laundry"):
        keys.add("washer_in_room")
    if yes("veranda") or yes("balcony"):
        keys.add("balcony")
    if yes("deskchair"):
        keys.add("desk")
    if yes("pos-corner"):
        keys.add("corner")
    if yes("pos-toilet"):
        keys.add("near_toilet")
    if yes("wetarea"):
        keys.add("private_sink")
    if a.get("gender") == "W":
        keys.add("women_only")
    elif a.get("gender") == "M":
        keys.add("men_only")
    if a.get("campaign") == "1":
        keys.add("campaign")
    if a.get("style") == "japanese":
        keys.add("tatami")
    if (room.get("max_occupancy") or 0) >= 2:
        keys.add("two_people")
    floor = floor_number(room)
    if floor is not None and floor >= 2:
        keys.add("floor2")
    # In share houses "Bathroom"/"Shower" listed for the room type is the shared one;
    # only apartments (cards / apartment room types) really have a private bath.
    if prop["kind"] == "house" and room.get("type_key") != "card" and (room.get("room_type") or "") != "Apartments":
        if not yes("bathroom"):
            keys.discard("private_bath")
            keys.discard("private_toilet")
    return keys


# Xross House: matched against "Category: item" lines from the room-equipment table and shared-facilities
# list ("Wash basin: 3-piece unit Bathroom", "Entrance key type: Auto lock (PIN code)") and the
# room-feature icon labels. Same keys as above, different vocabulary.
XROSS_ROOM: list[tuple[str, str]] = [
    # Apartments' "Bath and toilet" / "Bathroom and toilet" / "Bath · Toilet" rows mean the unit has both
    ("private_bath", r"(?i)unit bath|^(bath|bathroom|shower)\b(?!.*:\s*Toilet$)"),  # not "Bath · Toilet: Toilet"
    ("private_toilet", r"(?i)unit bath|^toilet\b|^bath(room)?\s*(and|·)\s*toilet"),
    ("bath_toilet_separate", r"(?i)separate.*(bath|toilet)|(bath|toilet).*separate"),
    ("washlet", r"(?i)washlet|bidet"),
    ("private_kitchen", r"(?i)^(kitchen|indoor kitchen|in-room kitchen)\b"),
    # A 3-piece (bath + toilet + basin) or 2-piece (bath + basin) unit bath includes the sink
    ("private_sink", r"(?i)^wash ?basin|unit bath"),
    ("washer_in_room", r"^Washing machine\b(?!: Coin laundry)"),
    ("aircon", r"(?i)air conditioner|: air conditioning$"),  # not "Air conditioning equipment: Heater"
    ("fridge", r"(?i)^refrigerator\b|kitchen: refrigerator"),
    ("microwave", r"(?i)^microwave\b|kitchen: microwave"),
    ("desk", r"(?i)^desk: .*desk"),  # not "Low table" / "Simple table"
    ("balcony", r"(?i)balcony|veranda"),
    ("internet", r"^Internet\b|^WiFi"),
    ("tatami", r"(?i)japanese-style|tatami"),
    ("two_people", r"(?i)^(2|two) people"),
    ("loft", r"(?i)\bloft\b"),
    ("video_intercom", r"(?i)^intercom: .*monitor"),
]
XROSS_BUILDING: list[tuple[str, str]] = [
    ("shared_bidet", r"(?i)^Toilet: .*(washlet|bidet)"),
    ("women_toilet", r"(?i)^Toilet: .*(women|female)"),
    ("bathtub", r"(?i)^Bath: .*(tub|unit bath|large bath|bathroom)"),
    ("shared_washer", r"^Washing machine\b"),
    ("dryer", r"(?i)^(?!wash ?basin:).*((?<!hair)dryer|drying machine)"),  # "Washbasin: Dryer" is a hairdryer
    ("lounge", r"(?i)^Living room|lounge"),
    ("autolock", r"(?i)auto[- ]?lock|automatic lock"),
    ("elevator", r"(?i)elevator"),
    ("delivery_box", r"(?i)delivery (box|locker)"),
    ("bike_parking", r"(?i)(^|: )(free )?bicycle parking"),
    ("moto_parking", r"(?i)(^|: )scooter parking"),
    ("gym", r"(?i)\bgym\b"),
    ("coworking", r"(?i)co-?working|work(ing)? space"),
    ("free_internet", r"(?i)wifi \(free\)|free wi-?fi"),
]
# Shared-facility categories that never map to a filter; not reported as unmapped
XROSS_IGNORED = re.compile(r"(?i)^(Post|Mailbox|Air condition(er|ing)|Kitchen|Wash ?basin|Other/special equipment|"
                           r"Entrance key type|Front door lock type|Key type|Bed|Chair|Storage|Tv set|Futon|Mattress|"
                           r"Clothes drying|Drying facilities|Other equipment|Toilet: Toilet|"
                           r"Bath: (Shower|Toiletr(y|ies))|Desk light|Indoor kitchen|In-room kitchen|"
                           r"Living room: (Living|Tv)|(Desk|Chair|Storage space|TV)$|"
                           r"Desk: (Low table|Folding|Simple table)|Safe box|Life ?lines?|Intercom|Kettle|Toaster|"
                           r"Rice cooker|Washing machine: Coin laundry|Shower|Refrigerator|TV:|WiFi: WiFi$)")
_XROSS_ROOM = [(k, re.compile(rx)) for k, rx in XROSS_ROOM]
_XROSS_BUILDING = [(k, re.compile(rx)) for k, rx in XROSS_BUILDING]


def _xross_lines(cats: dict[str, list[dict[str, Any]]]) -> list[str]:
    return [f"{cat}: {i['label']}" for cat, items in cats.items() for i in items]


def _xross_match(lines: Iterable[str], table: list[tuple[str, re.Pattern[str]]], group: str) -> set[str]:
    keys = set()
    for line in lines:
        hits = {k for k, rx in table if rx.search(line)}
        keys |= hits
        if not hits and not XROSS_IGNORED.match(line):
            unmatched[(f"xross/{group}", line[:60], None)] += 1
    return keys


def xross_property_amenities(prop: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Building-level and contract amenities for an Xross House listing."""
    building = _xross_match(_xross_lines(prop["shared_facilities"]), _XROSS_BUILDING, "building")
    b = prop["building"]
    contract = {"no_key_money"}  # the flat registration fee is all they charge at the start (x-house.co.jp/en/flow)
    promos = " | ".join(t["label"] for t in prop["terms"])
    if re.search(r"No security deposit", promos, re.I):
        contract.add("no_deposit")
    if re.search(r"agency fee|brokerage", promos, re.I):
        contract.add("no_brokerage")
    if {"Water", "Electricity", "Gas"} <= set(prop["included"]):
        contract.add("utilities_included")
    if prop["discounts"]:
        contract.add("campaign")
    if re.search(r"as short as one month", b.get("Contract Period", "")):
        contract.add("short_term")
    if re.match(r"No smoking", b.get("About smoking", ""), re.I):
        contract.add("non_smoking")
    if "English" in b.get("Available languages", ""):
        contract.add("foreigners_ok")
    age = re.search(r"to\s*(\d+)\s*years", b.get("Age limit", ""))
    if not b.get("Age limit") or (age and int(age.group(1)) >= 40):
        contract.add("age_40_plus")
    # A guarantee company is always required, so never "no_guarantor"
    return building, contract


def xross_unit_amenities(room: dict[str, Any], building: set[str], contract: set[str]) -> set[str]:
    # Icon labels are bare ("Kitchen", "Desk"); the equipment table says what each one is ("Desk: Low table")
    lines = _xross_lines(room.get("facilities", {})) + [f["label"] for f in room["features"]]
    keys = _xross_match(lines, _XROSS_ROOM, "room") | building | contract | {"furnished"}
    # The "Washing machine" icon also shows for rooms whose only washer is the building's coin laundry
    washers = room.get("facilities", {}).get("Washing machine", [])
    if washers and all(w["label"].startswith("Coin laundry") for w in washers):
        keys.discard("washer_in_room")
    # Apartments list their (free) WiFi per room rather than as a shared facility
    if any(re.search(r"(?i)^Internet: (WiFi \(free\)|free wi-?fi)", line) for line in lines):
        keys.add("free_internet")
    if room["attrs"].get("gender") == "W":
        keys.add("women_only")
    floor = floor_number(room)
    if floor is not None and floor >= 2:
        keys.add("floor2")
    return keys


# "302", or with a letter for the building or a part of the room: "A-302", "302B". Not "B101", which may be a basement
_NUMBER_WITH_FLOOR = re.compile(r"(?:[A-Z]-)?(\d{1,2})\d\d[A-Z]?")


def floor_number(room: dict[str, Any]) -> int | None:
    """Floor a room is on, -1 for the first basement; None when unknown, which Oakhouse writes as 0.
    Xross House never states it, but rooms with three or four digits are numbered by floor ("302" → 3)."""
    raw = room["attrs"].get("floor") or ""
    if raw.lstrip("-").isdigit() and int(raw):
        return int(raw)
    m = re.match(r"(\d+)", room.get("floor_label") or "") or _NUMBER_WITH_FLOOR.fullmatch(room.get("number") or "")
    return int(m.group(1)) or None if m else None


def is_oakhouse_lease(prop: dict[str, Any]) -> bool:
    """Oakhouse's own month-to-month contract with a flat contract fee, flagged on the listing as
    "Short-Term Rental"; other apartments are typical Japanese leases arranged via an agent."""
    return any(t["label"] == "Short-Term Rental" for t in prop["terms"])


def structure(prop: dict[str, Any]) -> str | None:
    """Building structure from "Building outline" (e.g. "RC (Reinforced Concrete) 8-story building"):
    rc (RC/RCC/SRC), wood, steel (incl. light-gauge and ALC), or None when the page doesn't say."""
    # Oakhouse: "Building outline"; Xross: "Structure" ("Steel frame construction, 4 stories")
    outline = prop["building"].get("Building outline") or prop["building"].get("Structure") or ""
    # Concrete first: "Steel-framed Reinforced Concrete" (SRC) also mentions steel
    if re.search(r"\bS?RCC?\b|Reinforced Concrete", outline, re.I):
        return "rc"
    if re.search(r"\bWood", outline, re.I):
        return "wood"
    if re.search(r"Steel|\bALC\b", outline, re.I):
        return "steel"
    return None


def built_year(prop: dict[str, Any], year_now: int) -> int | None:
    """Year the building was completed, or None when the page doesn't say (~310 listings don't).
    Oakhouse: "… 5-story building Year Built:2025/09" in "Building outline" (may be in the future for
    buildings under construction). Xross: "Building age": "49 year", converted relative to `year_now`."""
    m = re.search(r"Year Built:\s*(\d{4})", prop["building"].get("Building outline") or "")
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(\d+)", prop["building"].get("Building age") or "")
    return year_now - int(m.group(1)) if m else None


def catalog() -> list[dict[str, str]]:
    return [{"key": k, "label": label, "group": g} for k, label, g, _, _ in AMENITIES]
