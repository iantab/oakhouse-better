"""Deploy safety check: compare a scrape with the last good one before anything is written.

Two things stop a deploy, each per operator:
  - counts: buildings of either kind, or rooms, dropped by more than `max_drop`
    (no rooms at all always does)
  - missing data: the share of buildings or rooms without a field rose by more than `max_rise`

A redesigned listing page usually keeps the counts intact and only loses fields, so the second check
is the one that catches it.

Missing shares are compared with a slow-moving low point, not with yesterday. Xross detail pages are refetched
over one to two weeks, so a field that vanished from the site disappears a few percent a day, and comparing with
yesterday would let each step through. The low point may rise by DRIFT a run, which absorbs ordinary change.
"""

from __future__ import annotations

from typing import Any, Iterable

Stats = dict[str, dict[str, Any]]
DRIFT = 0.002  # 0.2 points a run


def _share(items: list[Any], missing: Any) -> float | None:
    """Share of items for which `missing` is true; None when there are none to judge by."""
    return round(sum(map(missing, items)) / len(items), 4) if items else None


def measure(props: list[dict[str, Any]]) -> Stats:
    """Counts and missing-field shares (0–1) for one operator's enriched buildings."""
    rooms = [r for p in props for r in p["rooms"]]
    houses = [p for p in props if p["kind"] == "house"]
    house_rooms = [r for p in houses for r in p["rooms"]]
    apartment_rooms = [r for p in props if p["kind"] != "house" for r in p["rooms"]]
    return {
        "counts": {"houses": len(houses), "apartments": len(props) - len(houses), "units": len(rooms)},
        "missing": {
            "buildings without coordinates": _share(props, lambda p: p["lat"] is None),
            "buildings without stations": _share(props, lambda p: not p["stations"]),
            "buildings without structure": _share(props, lambda p: p["structure"] is None),
            "rooms without a price": _share(rooms, lambda r: r["monthly_total"] is None),
            "rooms without monthly fees": _share(rooms, lambda r: r["maintenance"] is None),
            "rooms without a size": _share(rooms, lambda r: r["size_m2"] is None),
            # Share houses only: most Oakhouse apartments never state one, so their mix would move the share
            "share-house rooms without a contract fee": _share(house_rooms, lambda r: r["contract_fee"] is None),
            # Leases state either a contract fee or an estimate of the initial cost; only Xross charges for moving out
            "apartments without an upfront cost": _share(
                apartment_rooms, lambda r: r["contract_fee"] is None and r.get("initial_cost") is None),
            "buildings without a moving-out fee": _share(props, lambda p: p.get("move_out_fee") is None),
            "share-house rooms without a room type": _share(house_rooms, lambda r: not r["room_type"]),
        },
    }


def problems(before: Stats, now: Stats, max_drop: float, max_rise: float) -> dict[str, str]:
    """{label: what got much worse than the last good run}; empty when the scrape is fine to deploy.
    Anything the last good run didn't record is skipped, except that a scrape without rooms is never fine."""
    out = {}
    if not now["counts"]["units"]:
        out["units"] = "no units at all"
    for label, count in now["counts"].items():
        was = before.get("counts", {}).get(label)
        if was and count < was * (1 - max_drop):
            out[label] = f"{label} dropped from {was} to {count} (more than {max_drop:.0%})"
    for label, share in now["missing"].items():
        was = before.get("missing", {}).get(label)
        if was is not None and share is not None and share > was + max_rise:
            out[label] = f"{label} rose from {was:.1%} to {share:.1%} (more than {max_rise * 100:.0f} points)"
    return out


def next_baseline(before: Stats, now: Stats, accepted: Iterable[str] = ()) -> Stats:
    """What the next run is compared with. Fields in `accepted` start over from this run's share."""
    def share(label: str) -> float | None:
        was, current = before.get("missing", {}).get(label), now["missing"][label]
        if was is None or current is None or label in accepted:
            return was if current is None else current
        return min(current, round(was + DRIFT, 4))

    return {"counts": now["counts"], "missing": {label: share(label) for label in now["missing"]}}
