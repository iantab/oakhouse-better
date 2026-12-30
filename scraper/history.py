"""Remember across daily scrapes when each room became free, what it used to cost and which building page it is on.

Every scrape replaces the last one, so this is the only record of change. It is published with the site as
data/history.json, and the next scrape reads it back from there: unlike a workflow cache, it can't expire while
the site is live.

    {"started": time, "updated": time, "rooms": {"{building id}/{room id}": {
        "free": when it became free (available or soon); "" if it already was when recording started;
                left out while it is full
        "price": monthly total
        "changes": [[when, price before], …], oldest first; left out until there is one
        "gone": the last scrape that listed it; left out while it is listed
        "building": id of its building's page (Xross apartments only)
    }}}

Times are the ISO "updated" stamps of the scrapes, so they compare as text.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from common import CACHE_DIR, SITE_URL, PoliteClient, log, read_json, write_json

FILE = CACHE_DIR / "history.json"  # as downloaded; the updated one goes to the site's data
RELISTED_AFTER = timedelta(days=3)    # a room missing for longer than this is a new listing when it comes back
FORGET_AFTER = timedelta(days=60)     # rooms not listed for this long are dropped
PRICE_DROP_FOR = timedelta(days=14)   # how long a lower price counts as a price drop


def download() -> None:
    """Fetch the live site's history. Raises when it can't be read, so a scrape never deploys an empty one over it."""
    client = PoliteClient(delay=0)
    resp = client.get(f"{SITE_URL}data/history.json")
    client.close()
    if resp.status_code == 404:
        FILE.unlink(missing_ok=True)
        log.warning("the live site has no history.json; starting one")
        return
    resp.raise_for_status()
    write_json(FILE, resp.json())


def _room_key(prop: dict[str, Any], room: dict[str, Any]) -> str:
    # Xross room ids are unique on their own, so apartments still match when a building is renamed or regrouped
    return f"x/{room['id']}" if prop["operator"] == "xross" else f"{prop['id']}/{room['id']}"


def _keep_building_ids(props: list[dict[str, Any]], rooms: dict[str, Any]) -> None:
    """Xross lists apartments one by one, so a building goes by the id of its first unit. Give it the id it had in the
    last scrape instead, so its page stays where it is when that unit is delisted."""
    apartments = [p for p in props if p["operator"] == "xross" and p["kind"] == "apartment"]
    # A unit that is still listed keeps its id for the building it is in
    owner = {i: p["id"] for p in apartments for i in (p["id"], *(r["listing"] for r in p["rooms"]))}
    kept = set()
    for p in apartments:
        for r in p["rooms"]:
            old = rooms.get(_room_key(p, r), {}).get("building")
            if old and old not in kept and owner.get(old, p["id"]) == p["id"]:
                kept.add(old)
                p["id"] = old
                break


def update(props: list[dict[str, Any]], operators: list[str], now: str) -> dict[str, Any]:
    """Add this scrape to the history and return it. Sets each room's `free_since` (None when it is full or was free
    before recording started) and `price_before` (None unless the price dropped recently), and keeps building ids."""
    history = read_json(FILE) or {"started": now, "updated": now, "rooms": {}}
    starting = history["started"] == now
    before, rooms = history["rooms"], {}
    at = datetime.fromisoformat(now)
    since = lambda time: at - datetime.fromisoformat(time)  # noqa: E731

    _keep_building_ids(props, before)
    for p in props:
        for r in p["rooms"]:
            key = _room_key(p, r)
            entry = rooms[key] = before.pop(key, {})
            gone = entry.pop("gone", None)
            if r["status"] == "full" or (gone and since(gone) > RELISTED_AFTER):
                entry.pop("free", None)
            if r["status"] != "full":
                entry.setdefault("free", "" if starting else now)
            price = r["monthly_total"]
            if price is not None:
                if entry.get("price", price) != price:
                    entry.setdefault("changes", []).append([now, entry["price"]])
                entry["price"] = price
            if "listing" in r:
                entry["building"] = p["id"]
            recent = [was for when, was in entry.get("changes", []) if since(when) <= PRICE_DROP_FOR]
            r["free_since"] = entry.get("free") or None
            r["price_before"] = recent[0] if recent and price is not None and recent[0] > price else None

    # What's left wasn't listed this time. Rooms of an operator that wasn't scraped stay as they were.
    for key, entry in before.items():
        if ("xross" if key.startswith("x/") else "oakhouse") in operators:
            entry.setdefault("gone", history["updated"])
            if since(entry["gone"]) > FORGET_AFTER:
                continue
        rooms[key] = entry

    log.info("history since %s: %d rooms, %d became free in this scrape, %d with a recent price drop", history["started"][:10],
             len(rooms), sum(e.get("free") == now for e in rooms.values()),
             sum(r["price_before"] is not None for p in props for r in p["rooms"]))
    return {"started": history["started"], "updated": now, "rooms": rooms}
