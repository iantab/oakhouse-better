import argparse
import json

import pytest

import build
import checks

ROOM = {"monthly_total": 60000, "maintenance": 15000, "contract_fee": 30000, "size_m2": 8.0, "room_type": "Private room"}


def building(kind="house", rooms=2, **changes):
    room_changes = {k: changes.pop(k) for k in list(changes) if k in ROOM}
    return {"kind": kind, "lat": 35.7, "stations": [{"name": "Ueno"}], "structure": "rc",
            "rooms": [{**ROOM, **room_changes} for _ in range(rooms)], **changes}


def problems(before, now, max_drop=0.10, max_rise=0.05):
    return list(checks.problems(checks.measure(before), checks.measure(now), max_drop, max_rise).values())


def test_unchanged_scrape_passes():
    good = [building() for _ in range(100)]
    assert problems(good, good) == []


def test_lost_locations_fail_even_when_counts_go_up():
    # 29 December 2026: Xross went from 1,059 buildings, all located, to 1,217 with 253 missing
    before = [building() for _ in range(1059)]
    now = [building() for _ in range(964)] + [building(lat=None, stations=[], structure=None) for _ in range(253)]
    found = problems(before, now)
    assert [p.split(" rose")[0] for p in found] == [
        "buildings without coordinates", "buildings without stations", "buildings without structure"]
    assert "from 0.0% to 20.8%" in found[0]


@pytest.mark.parametrize("field, label", [
    ("monthly_total", "rooms without a price"),
    ("maintenance", "rooms without monthly fees"),
    ("size_m2", "rooms without a size"),
    ("contract_fee", "share-house rooms without a contract fee"),
    ("room_type", "share-house rooms without a room type"),
])
def test_lost_room_fields_fail(field, label):
    good = [building() for _ in range(100)]
    now = good[:90] + [building(**{field: None}) for _ in range(10)]
    assert [p.split(" rose")[0] for p in problems(good, now)] == [label]


def test_lost_one_time_costs_fail():
    fees = {"move_out_fee": 55000}
    good = [building("apartment", **fees) for _ in range(100)]
    now = [building("apartment", contract_fee=None) for _ in range(100)]
    assert [p.split(" rose")[0] for p in problems(good, now)] == [
        "apartments without an upfront cost", "buildings without a moving-out fee"]
    for r in (r for p in now for r in p["rooms"]):
        r["initial_cost"] = 400000  # a standard lease states this instead of a contract fee
    assert [p.split(" rose")[0] for p in problems(good, now)] == ["buildings without a moving-out fee"]


def test_small_changes_pass():
    before = [building() for _ in range(100)]
    now = [building() for _ in range(92)] + [building(lat=None) for _ in range(4)]
    assert problems(before, now) == []


def test_each_kind_is_counted():
    # Apartments misread as share houses: the total stays the same
    before = [building("house") for _ in range(100)] + [building("apartment") for _ in range(100)]
    now = [building("house") for _ in range(150)] + [building("apartment") for _ in range(50)]
    assert problems(before, now) == ["apartments dropped from 100 to 50 (more than 10%)"]


def test_slow_loss_is_caught():
    """A field that vanishes 3 points a day never moves 5 points in one run."""
    baseline, stopped = checks.measure([building() for _ in range(100)]), None
    for day in range(1, 5):
        now = checks.measure([building(lat=None) for _ in range(3 * day)] + [building() for _ in range(100 - 3 * day)])
        if checks.problems(baseline, now, 0.10, 0.05):
            stopped = day
            break
        baseline = checks.next_baseline(baseline, now)
    assert stopped == 2


def test_one_unusually_good_run_does_not_block_later_ones():
    baseline = checks.measure([building() for _ in range(100)])
    usual = checks.measure([building(structure=None) for _ in range(5)] + [building() for _ in range(95)])
    for _ in range(30):
        assert not checks.problems(baseline, usual, 0.10, 0.05)
        baseline = checks.next_baseline(baseline, usual)
    assert baseline["missing"]["buildings without structure"] == 0.05


def test_share_of_nothing_is_unknown():
    no_houses, houses = checks.measure([building("apartment")] * 20), checks.measure([building(contract_fee=None)] * 20)
    label = "share-house rooms without a contract fee"
    assert no_houses["missing"][label] is None
    assert label not in checks.problems(no_houses, houses, 0.10, 0.05)
    assert checks.next_baseline(houses, no_houses)["missing"][label] == 1.0


def test_empty_scrape_fails_even_without_a_last_good_run():
    assert checks.problems({}, checks.measure([]), 0.10, 0.05) == {"units": "no units at all"}


def test_empty_scrape_fails():
    assert "houses dropped from 5 to 0 (more than 10%)" in problems([building()] * 5, [])


@pytest.fixture
def last_good(tmp_path, monkeypatch):
    path = tmp_path / "last-good.json"
    monkeypatch.setattr(build, "LAST_GOOD", path)
    return path


def args(accept=False):
    return argparse.Namespace(max_drop=0.10, max_missing_rise=0.05, accept=accept)


def test_first_run_has_nothing_to_compare_with(last_good):
    stats = {"xross": checks.measure([building()])}
    assert build._safety_check(stats, args()) == stats


def test_failed_check_exits_unless_accepted(last_good):
    good = checks.measure([building()] * 100)
    bad = checks.measure([building(lat=None)] * 100 + [building(size_m2=None)] * 4)
    last_good.write_text(json.dumps({"operators": {"oakhouse": good, "xross": good}}))
    with pytest.raises(SystemExit) as exc:
        build._safety_check({"xross": bad}, args())
    assert exc.value.code == 2
    accepted = build._safety_check({"xross": bad}, args(accept=True))
    assert accepted["oakhouse"] == good  # an operator that wasn't scraped keeps its figures
    missing = accepted["xross"]["missing"]
    assert missing["buildings without coordinates"] == bad["missing"]["buildings without coordinates"]
    assert missing["rooms without a size"] == checks.DRIFT  # it passed, so accepting doesn't reset it


@pytest.mark.parametrize("statuses, warns", [(["soon", "full"], True), (["available", "soon"], False), (["full"], False)])
def test_warns_when_an_operator_has_no_room_available(statuses, warns, capsys):
    rooms = [{**ROOM, "rent": 45000, "status": s, "available_from": "2027-01-06" if s == "soon" else None} for s in statuses]
    build._summary("xross", [{**building(), "rooms": rooms}])
    assert ("::warning" in capsys.readouterr().out) == warns
