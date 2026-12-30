import json
from datetime import datetime, timedelta, timezone

import pytest

import history

START = datetime(2026, 12, 30, 9, tzinfo=timezone.utc)


def stamp(day):
    return (START + timedelta(days=day)).isoformat(timespec="seconds")


@pytest.fixture
def scrape(tmp_path, monkeypatch):
    """Run one daily scrape and hand its history to the next, as the live site does. Returns each room's
    (free since, price before), by room id."""
    monkeypatch.setattr(history, "FILE", tmp_path / "history.json")

    def run(day, rooms, operator="oakhouse", operators=("oakhouse", "xross")):
        prop = {"id": 9, "operator": operator, "kind": "house", "rooms": [
            {"id": rid, "status": status, "monthly_total": price} for rid, (status, price) in rooms.items()]}
        history.FILE.write_text(json.dumps(history.update([prop], list(operators), stamp(day))))
        return {r["id"]: (r["free_since"], r["price_before"]) for r in prop["rooms"]}

    return run


def saved():
    return json.loads(history.FILE.read_text())


def test_nothing_is_new_when_recording_starts(scrape):
    assert scrape(0, {"1": ("available", 60000), "2": ("full", 50000)}) == {"1": (None, None), "2": (None, None)}
    assert scrape(1, {"1": ("soon", 60000), "2": ("full", 50000)}) == {"1": (None, None), "2": (None, None)}


def test_rooms_that_appear_or_become_free_are_new(scrape):
    scrape(0, {"1": ("full", 60000)})
    assert scrape(1, {"1": ("soon", 60000), "2": ("available", 50000)}) == {"1": (stamp(1), None), "2": (stamp(1), None)}
    # still the same dates later on, also when "soon" turns into "available"
    assert scrape(5, {"1": ("available", 60000), "2": ("available", 50000)}) == {"1": (stamp(1), None), "2": (stamp(1), None)}
    # full in between: new again
    assert scrape(6, {"1": ("full", 60000)})["1"] == (None, None)
    assert scrape(7, {"1": ("available", 60000)})["1"] == (stamp(7), None)


def test_a_room_missing_for_a_few_days_is_not_new(scrape):
    scrape(0, {"1": ("available", 60000), "2": ("available", 50000)})
    scrape(1, {"2": ("available", 50000)})
    scrape(2, {"2": ("available", 50000)})
    assert scrape(3, {"1": ("available", 60000)})["1"] == (None, None)
    assert "gone" not in saved()["rooms"]["9/1"]
    assert scrape(20, {"2": ("available", 50000)})["2"] == (stamp(20), None)  # last listed on day 2


def test_price_drop_is_marked_for_two_weeks(scrape):
    scrape(0, {"1": ("available", 60000)})
    assert scrape(1, {"1": ("available", 57000)})["1"] == (None, 60000)
    assert scrape(2, {"1": ("available", 55000)})["1"] == (None, 60000)  # two drops: the price before both
    assert scrape(15, {"1": ("available", 55000)})["1"] == (None, 60000)
    assert scrape(16, {"1": ("available", 55000)})["1"] == (None, 57000)  # the first drop is over 14 days old
    assert scrape(17, {"1": ("available", 55000)})["1"] == (None, None)
    assert saved()["rooms"]["9/1"] == {"free": "", "price": 55000, "changes": [[stamp(1), 60000], [stamp(2), 57000]]}


def test_a_rise_or_a_rise_and_fall_is_not_a_drop(scrape):
    scrape(0, {"1": ("available", 60000)})
    assert scrape(1, {"1": ("available", 65000)})["1"] == (None, None)
    assert scrape(2, {"1": ("available", 60000)})["1"] == (None, None)


def test_a_missing_price_is_not_a_change(scrape):
    scrape(0, {"1": ("available", 60000)})
    assert scrape(1, {"1": ("available", None)})["1"] == (None, None)
    assert scrape(2, {"1": ("available", 60000)})["1"] == (None, None)
    assert "changes" not in saved()["rooms"]["9/1"]


def test_rooms_gone_for_long_are_forgotten(scrape):
    scrape(0, {"1": ("available", 60000), "2": ("available", 50000)})
    scrape(60, {"2": ("available", 50000)})
    assert saved()["rooms"]["9/1"]["gone"] == stamp(0)
    scrape(61, {"2": ("available", 50000)})
    assert list(saved()["rooms"]) == ["9/2"]


def test_an_operator_that_was_not_scraped_is_left_alone(scrape):
    scrape(0, {"90": ("available", 60000)}, operator="xross")
    scrape(1, {"1": ("available", 50000)}, operators=["oakhouse"])
    assert saved()["rooms"]["x/90"] == {"free": "", "price": 60000}


@pytest.fixture
def group(tmp_path, monkeypatch):
    """Run one daily scrape of Xross apartment buildings, each given as its units' listing ids. Returns the buildings' ids."""
    monkeypatch.setattr(history, "FILE", tmp_path / "history.json")

    def run(day, *buildings):
        props = [{"id": units[0], "operator": "xross", "kind": "apartment", "rooms": [
            {"id": f"room{u}", "listing": u, "status": "full", "monthly_total": 1} for u in units]} for units in buildings]
        history.FILE.write_text(json.dumps(history.update(props, ["xross"], stamp(day))))
        return [p["id"] for p in props]

    return run


def test_a_building_keeps_its_id_when_its_first_unit_is_delisted(group):
    assert group(0, [1, 2, 3], [4, 5]) == [1, 4]
    assert group(1, [2, 3], [4, 5]) == [1, 4]
    assert group(2, [3, 6], [5]) == [1, 4]
    assert group(3, [6], [5]) == [1, 4]  # none of the first units left
    assert group(4, [1, 6], [5]) == [1, 4]


def test_building_ids_stay_unique_when_buildings_are_regrouped(group):
    assert group(0, [1, 2, 3, 4]) == [1]
    assert group(1, [2, 3], [1], [4]) == [2, 1, 4]  # split up: the building with unit 1 stays building 1
    assert group(2, [2], [3], [4]) == [2, 3, 4]
    assert group(3, [2, 3, 4]) == [2]  # and merged again


def test_a_split_building_whose_first_unit_is_gone(group):
    assert group(0, [1, 2, 3]) == [1]
    assert group(1, [2], [3]) == [1, 3]


@pytest.mark.parametrize("status, kept", [(200, {"started": "x"}), (404, None)])
def test_download(tmp_path, monkeypatch, status, kept):
    monkeypatch.setattr(history, "FILE", tmp_path / "history.json")
    history.FILE.write_text('{"started": "old"}')
    response = type("Response", (), {"status_code": status, "json": lambda self: {"started": "x"}, "raise_for_status": lambda self: None})
    monkeypatch.setattr(history.PoliteClient, "get", lambda self, url: response())
    history.download()
    assert (json.loads(history.FILE.read_text()) if history.FILE.exists() else None) == kept
