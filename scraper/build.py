"""Scrape Oakhouse and Xross House and write the site's data files.

    python build.py                 # full run: fetch, then process
    python build.py fetch           # download only: both sites' pages into scraper/.cache + a manifest
    python build.py process         # parse the manifest's cached pages -> geocode -> stations -> amenities -> write
    python build.py --limit 20      # quick local run on the first 20 listings of each operator
    python build.py --offline       # same as `process` (re-parse after changing parse.py / xross.py)
    python build.py --no-xross      # skip Xross House

CI runs the two stages as separate workflow steps ("Scrape listings", "Parse & enrich").

Outputs (all gitignored, regenerated every run):
    web/src/data/buildings.json         facts for our building pages (/house/{id}/, /apartment/{id}/)
    web/src/data/areas.json, amenities.json, meta.json
    web/public/data/search-index.json   compact rows the results page filters in the browser (and the
                                        line search page reads at build time)
    web/public/data/history.json        when rooms became free and past prices (see history.py)
    web/public/data/*.json              copies of the above for `npm run data:pull`

Only facts are published (prices, sizes, stations, amenities, links); the operators' photos and
descriptions are copyrighted and never leave the scraper. Every room links to its page on the operator's site.

The process stage exits with status 2 (site data untouched) if either operator has far fewer listings, or far
more listings with missing data, than the last good run (see checks.py), so a broken scrape never deploys.
If the change is real, --accept lets it through and compares later runs with it.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import amenities as am
import areas
import checks
import history
import xross
from common import CACHE_DIR, STATE_DIR, WEB_DATA, WEB_PUBLIC_DATA, PoliteClient, log, read_json, setup_logging, write_json
from fetch import cache_path, fetch_all
from geocode import Geocoder
from parse import parse_listing
from sitemap import listing_ids

LAST_GOOD = STATE_DIR / "last-good.json"
OPERATORS = ("oakhouse", "xross")
MANIFEST = CACHE_DIR / "manifest.json"  # what the fetch stage downloaded; the process stage reads only these
WALK_M_PER_MIN = 80      # Japanese real-estate standard (不動産の表示に関する公正競争規約)
DETOUR = 1.25            # straight line → street distance
MAX_WALK_MIN = 20


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_stations(prop: dict[str, Any], stations: list[dict[str, Any]], grid: dict) -> list[dict[str, Any]]:
    if prop["lat"] is None:
        return []
    cell = (int(prop["lat"] * 50), int(prop["lng"] * 50))  # ~2km cells
    out = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            for s in grid.get((cell[0] + dy, cell[1] + dx), []):
                d = _distance_m(prop["lat"], prop["lng"], s["lat"], s["lng"])
                walk = math.ceil(d * DETOUR / WALK_M_PER_MIN)
                if walk <= MAX_WALK_MIN:
                    out.append({"id": s["id"], "name": s["name"], "lines": s["lines"], "distance_m": round(d), "walk_min": walk})
    # The same station often has one node per operator (JR + Metro); merge by name.
    merged: dict[str, dict[str, Any]] = {}
    for s in sorted(out, key=lambda s: s["distance_m"]):
        if s["name"].lower() in merged:
            m = merged[s["name"].lower()]
            m["lines"] = sorted(set(m["lines"]) | set(s["lines"]))
            m["ids"].append(s["id"])
        else:
            merged[s["name"].lower()] = {**{k: v for k, v in s.items() if k != "id"}, "ids": [s["id"]]}
    return list(merged.values())[:8]


def _dedupe_stations(stations: list[dict[str, Any]]) -> list[tuple[str, int | None]]:
    """Oakhouse lists a station once per line; keep each station once, with its shortest walk."""
    best: dict[str, int | None] = {}
    for s in stations:
        name, walk = s["station"], s["walk_min"]
        if name not in best or (walk is not None and (best[name] is None or walk < best[name])):
            best[name] = walk
    return list(best.items())


def _station_grid(stations: list[dict[str, Any]]) -> dict:
    grid: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for s in stations:
        grid[(int(s["lat"] * 50), int(s["lng"] * 50))].append(s)
    return grid


def _areas(props: list[dict[str, Any]], unit_counts: dict[int, int]) -> list[dict[str, Any]]:
    """Prefecture → region → ward tree with listing/unit counts."""
    tree: dict[str, Any] = {}
    for p in props:
        names = [p["prefecture"], p["region"], p["ward"]]
        node = tree
        for depth, slug in enumerate(p["area_path"]):
            if slug not in node:
                name_ja = areas.name_ja(p["area_path"][:depth + 1])
                if not name_ja:
                    log.warning("no Japanese name in areas.py for %s", "/".join(p["area_path"][:depth + 1]))
                node[slug] = {"slug": slug, "name": names[depth] or slug, "name_ja": name_ja, "properties": 0, "units": 0,
                              "children": {}}
            entry = node[slug]
            entry["properties"] += 1
            entry["units"] += unit_counts.get(p["id"], 0)
            node = entry["children"]

    def to_list(d: dict[str, Any]) -> list[dict[str, Any]]:
        return sorted(
            ({**v, "children": to_list(v["children"])} for v in d.values()),
            key=lambda x: -x["units"],
        )

    return to_list(tree)


def _counts(props: list[dict[str, Any]]) -> dict[str, int]:
    return {"properties": len(props), "units": sum(len(p["rooms"]) for p in props)}


def _safety_check(stats: dict[str, checks.Stats], args: argparse.Namespace) -> dict[str, checks.Stats]:
    """Exit with status 2 if the scrape looks broken next to the last good run; otherwise return what
    the next run should be compared with."""
    before = (read_json(LAST_GOOD) or {}).get("operators", {})
    found = {op: checks.problems(before.get(op, {}), now, args.max_drop, args.max_missing_rise) for op, now in stats.items()}
    for op, problems in found.items():
        for problem in problems.values():
            if args.accept:
                log.warning("safety check: accepting %s: %s", op, problem)
            else:
                log.error("safety check failed: %s: %s", op, problem)
    if any(found.values()) and not args.accept:
        log.error('site data not written. If the change is real, run again with --accept '
                  '(Actions → Scrape & deploy → Run workflow → tick "accept")')
        sys.exit(2)
    return {**before, **{op: checks.next_baseline(before.get(op, {}), now, found[op]) for op, now in stats.items()}}


def room_class(room_type: str | None) -> str | None:
    """Share-house room class across both operators' wording: private / semi / dorm (None for apartments)."""
    t = (room_type or "").lower()
    if re.search(r"dormitory|share room", t):
        return "dorm"
    if re.search(r"semi|compartment", t):
        return "semi"
    if re.search(r"single room|private room", t):
        return "private"
    return None


_AMOUNT_RE = re.compile(r"[¥￥]\s*(\d[\d,]*)|(\d[\d,]*)\s*(?:yen|円)", re.I)
_PLUS_TAX_RE = re.compile(r"exclud\w* tax|tax exclud|tax not incl|plus tax|\+\s*tax|税別", re.I)


def _amount(text: str) -> int | None:
    """A yen amount in free text ("¥55,000 (tax incl.)", "50,000 yen"); None for anything else ("1 month of rent")."""
    m = _AMOUNT_RE.search(text)
    return int((m.group(1) or m.group(2)).replace(",", "")) if m else None


def initial_cost(r: dict[str, Any]) -> int | None:
    """What brokered apartments cost up front, by Oakhouse's own estimate: first month, key money, deposit, agent and
    guarantor fees… ("¥413,700 ※）Estimate based on a contract date of the first day of the month.")."""
    return _amount((r.get("fees") or {}).get("Estimated initial cost", ""))


def move_out_fee(p: dict[str, Any]) -> int | None:
    """Xross House charges for moving out: "¥55,000 (tax incl.)", or "50,000 yen(Excluding tax)"."""
    text = p["building"].get("Cancellation fee (moving out fee)", "")
    m = _AMOUNT_RE.search(text)
    if not m:
        # Only when that is all it says: "Free under 1 year, otherwise 1 month of rent" is a fee we can't read
        return 0 if re.fullmatch(r"\W*(?:(?:free|of charge|no charge|no fee|none)\b\W*)+", text, re.I) else None
    fee = _amount(text)
    # With a second amount ("¥55,000 (50,000 yen + tax)") a tax note can be about either; the yen amount is the full price
    amounts = re.findall(r"[¥￥]\s*\d[\d,]*|\d[\d,]*\s*(?:yen|円)|\d[\d,]{2,}", text, re.I)
    return round(fee * 1.1) if len(amounts) == 1 and _PLUS_TAX_RE.search(text) else fee


def unit_url(p: dict[str, Any], r: dict[str, Any]) -> str:
    """Where a unit's row links: its own page or anchor when the operator has one, else the building page.
    Oakhouse room rows are <tr id="10063"> (our room id); brokered-apartment cards have no anchor."""
    if r.get("url"):
        return r["url"]
    if p["operator"] == "oakhouse" and r.get("type_key") != "card" and r["id"]:
        return f"{p['url']}#{r['id']}"
    return p["url"]


# Building facts shown on our building pages: short factual fields only (never Oakhouse's "Surroundings" prose)
FACT_FIELDS = {
    "oakhouse": ("Building outline", "Number of property visits by house manager", "Cleaning Frequency"),
    "xross": ("Structure", "Capacity", "About smoking", "Age limit", "Contract Period",
              "Guarantee company", "Registration fee", "Cancellation fee (moving out fee)", "Contract renewal fee",
              "Available languages"),
}
FACT_LABELS = {"Number of property visits by house manager": "House manager visits", "About smoking": "Smoking",
               "Cancellation fee (moving out fee)": "Cancellation fee"}


def _clip(text: Any, n: int = 120) -> str:
    """Short single-line value; long ones keep their first sentence ("This is a one-year fixed-term lease.")."""
    text = " ".join(str(text).split())
    if len(text) > n and ". " in text[:n]:
        return text[: text.index(". ") + 1]
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def building_record(p: dict[str, Any], groups: dict[str, str], year_now: int) -> dict[str, Any]:
    """One building page's data: facts only (see the module docstring). Building-wide amenities are listed once;
    each room keeps its room-level ones plus any it doesn't share with the building (women only…)."""
    op = p["operator"]
    built = am.built_year(p, year_now)
    facts = [[FACT_LABELS.get(k, k), p["building"][k]] for k in FACT_FIELDS[op] if p["building"].get(k)]
    if op == "xross":  # promotions: conditions ("No security deposit") vs offers
        terms = [t["label"] for t in p["terms"] if t["label"] not in p["discounts"]]
    else:
        terms = [t["label"] for t in p["terms"]]
    stations = ([[s["name"], s["walk_min"], s["lines"]] for s in p["stations"]]
                or [[name, walk, []] for name, walk in _dedupe_stations(p["operator_stations"])])
    rooms = []
    for r in p["rooms"]:
        keys = r["amenities"]
        rooms.append({k: v for k, v in {
            "id": r["id"], "number": r["number"], "status": r["status"], "from": r["available_from"],
            "rent": r["rent"], "maint": r["maintenance"], "total": r["monthly_total"], "fee": r["contract_fee"],
            "initial": r["initial_cost"], "since": r["free_since"], "was": r["price_before"],
            "size": r["size_m2"], "floor": r["floor"], "type": r["room_type"], "plan": r.get("floor_plan"),
            "occ": r.get("max_occupancy"),
            "gender": "women" if "women_only" in keys else "men" if "men_only" in keys else None,
            "am": [k for k in keys if groups.get(k) == "room" or k not in p["amenities"]],
            "url": unit_url(p, r),
            "fees": [[_clip(k, 40), _clip(v, 80)] for k, v in (r.get("fees") or {}).items() if v] or None,
        }.items() if v not in (None, [], "")})
    return {k: v for k, v in {
        "id": p["id"], "o": op[0], "kind": p["kind"], "category": p["category"], "name": p["name"],
        "address": p.get("address"), "address_ja": p.get("address_ja"),
        "postcode": p.get("postcode") or (p.get("geo") or {}).get("postcode"),
        "prefecture": p["prefecture"], "region": p["region"], "ward": p["ward"], "area": p["area_path"],
        "lat": p["lat"], "lng": p["lng"],
        "ext": p["url"] if op == "oakhouse" else None,  # Xross rooms each have their own page
        "move_out": p["move_out_fee"],
        "stations": stations, "structure": p["structure"], "built": built,
        "facts": [[k, _clip(v)] for k, v in facts if v], "terms": [_clip(t, 80) for t in terms],
        "discounts": [_clip(d, 80) for d in p["discounts"]],
        "amenities": [k for k in p["amenities"] if groups.get(k) in ("building", "contract")],
        "rooms": rooms,
    }.items() if v not in (None, [], "")}


def _dur(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


@contextmanager
def step(name: str) -> Iterator[None]:
    """Log a step's start and duration (the CI log's landmarks)."""
    log.info("== %s", name)
    start = time.monotonic()
    yield
    log.info("== %s: done in %s", name, _dur(time.monotonic() - start))


def fetch_stage(args: argparse.Namespace) -> None:
    """Network only: download both sites into the cache and record what was fetched in the manifest."""
    with step("fetch"):
        history.download()
        # Xross runs alongside Oakhouse (different hosts, so neither slows the other); its room lists are
        # capped at 30/min, so it takes about an hour, longer than Oakhouse's whole crawl.
        pool = ThreadPoolExecutor(max_workers=1)
        xross_job = None if args.no_xross else pool.submit(xross.fetch, args)

        client = PoliteClient(delay=args.delay)
        ids = listing_ids(client)
        client.close()
        log.info("oakhouse sitemap: %d listings", len(ids))
        if args.limit:
            ids = ids[: args.limit]
        oakhouse = [[kind, pid] for kind, pid, _ in fetch_all(ids, args.max_age_h, workers=args.workers, delay=args.delay)]
        log.info("oakhouse: fetched %d listings", len(oakhouse))

        xross_entries = xross_job.result() if xross_job is not None else None  # re-raises if Xross failed
        pool.shutdown()
        write_json(MANIFEST, {
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "limited": bool(args.limit),
            "oakhouse": oakhouse,
            "xross": [list(e) for e in xross_entries] if xross_entries is not None else None,
        }, pretty=True)
        log.info("manifest: oakhouse %d, xross %s pages", len(oakhouse),
                 len(xross_entries) if xross_entries is not None else "skipped")


def _label_source(group: str) -> str:
    """Unmapped-facility groups are "xross/…"; anything else ("shared/room"…) is Oakhouse's."""
    return "xross" if group.startswith("xross/") else "oakhouse"


def _summary(operator: str, props: list[dict[str, Any]]) -> None:
    """Counts of missing fields; a big jump here means a site changed its markup."""
    rooms = [r for p in props for r in p["rooms"]]
    status = Counter(r["status"] for r in rooms)
    log.info("%s: %d rooms available, %d soon, %d full", operator, *(status[s] for s in ("available", "soon", "full")))
    if status["soon"] and not status["available"]:
        print(f"::warning title=No {operator} room is available::{status['soon']} are free later. Has the way the "
              "site shows an empty room changed?", flush=True)  # shown on the run's page
    log.info("%s: %d properties, %d units | no coords %d, no stations %d, no structure %d | units without price %d, "
             "without status date (soon) %d", operator, len(props), len(rooms),
             sum(p["lat"] is None for p in props), sum(not p["stations"] for p in props),
             sum(p["structure"] is None for p in props),
             sum(r["monthly_total"] is None and r["rent"] is None for r in rooms),
             sum(r["status"] == "soon" and not r["available_from"] for r in rooms))


def process_stage(args: argparse.Namespace) -> None:
    """No page downloads: parse what the fetch stage cached, enrich, check and write the site's data."""
    manifest = read_json(MANIFEST)
    if not manifest:
        log.error("%s not found; run `python build.py fetch` first", MANIFEST)
        sys.exit(1)
    limited = bool(args.limit or manifest.get("limited"))
    with step(f"process (listings fetched {manifest['fetched_at']})"):
        # 1. Parse
        with step("parse oakhouse"):
            props: list[dict[str, Any]] = []
            entries = manifest["oakhouse"][: args.limit] if args.limit else manifest["oakhouse"]
            for kind, pid in entries:
                path = cache_path(kind, pid)
                if not path.exists():
                    log.warning("%s/%d: not in the cache; skipping", kind, pid)
                    continue
                try:
                    prop = parse_listing(path.read_text(encoding="utf-8"), kind, pid)
                except Exception as exc:
                    log.error("parse %s/%d failed: %s", kind, pid, exc)
                    continue
                if prop["name_missing"] and not prop["rooms"]:
                    log.warning("%s/%d: no name and no rooms, skipping", kind, pid)
                    continue
                props.append(prop)
            log.info("oakhouse: parsed %d properties, %d units", len(props), sum(len(p["rooms"]) for p in props))

        xprops: list[dict[str, Any]] = []
        if manifest.get("xross") is not None and not args.no_xross:
            with step("parse xross + group apartments"):
                xentries = [(xid, path) for xid, path in manifest["xross"]]
                xprops = xross.process(xentries[: args.limit] if args.limit else xentries)

        props += xprops
        n_units = sum(len(p["rooms"]) for p in props)
        write_json(CACHE_DIR / "coords.json", [[p["lat"], p["lng"]] for p in props if p["lat"] is not None])

        # 2. Enrich: address (Nominatim) + nearest stations (OSM, from committed stations.json)
        with step("geocode oakhouse (Nominatim) + nearest stations"):
            geocoder = Geocoder(max_new=args.max_geocode)
            stations = read_json(WEB_DATA / "stations.json", [])
            if not stations:
                log.warning("web/src/data/stations.json missing; run stations.py. Falling back to the operators' station lists")
            grid = _station_grid(stations)
            for p in props:
                # Xross pages already give an English street address and postcode; only Oakhouse needs Nominatim
                p["geo"] = geocoder.lookup(p["lat"], p["lng"]) if p["lat"] is not None and p["operator"] == "oakhouse" else None
                p["stations"] = nearest_stations(p, stations, grid) if stations else []
            geocoder.save()

        scraped = [op for op in OPERATORS if manifest.get(op) is not None and not (op == "xross" and args.no_xross)]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        room_history = history.update(props, scraped, now)

        # 3. Amenities + compact search index
        with step("amenities + search index"):
            amenity_keys = [a["key"] for a in am.catalog()]
            amenity_index = {k: i for i, k in enumerate(amenity_keys)}
            index_props, index_units = [], []
            unit_counts: dict[int, int] = {}
            year_now = datetime.now(timezone.utc).year
            for p in props:
                op = p["operator"]
                building, contract = am.xross_property_amenities(p) if op == "xross" else am.property_amenities(p)
                unit_counts[p["id"]] = len(p["rooms"])
                p["amenities"] = sorted(building | contract)
                p["structure"] = am.structure(p)
                p["move_out_fee"] = move_out_fee(p)
                if op == "oakhouse" and p["kind"] == "apartment" and am.is_oakhouse_lease(p):
                    p["category"] = "OAKHOUSE APARTMENT"  # month-to-month, flat contract fee
                index_props.append({
                    "id": p["id"], "o": p["operator"][0], "k": p["kind"][0], "c": p["category"], "n": p["name"],
                    "a": p["area_path"], "w": p["ward"], "lat": p["lat"], "lng": p["lng"],
                    **({"h": p["url"]} if op == "oakhouse" else {}),  # Xross rooms each have their own page
                    "b": p["structure"], "y": am.built_year(p, year_now),
                    **({"mo": p["move_out_fee"]} if p["move_out_fee"] else {}),
                    # nearest stations: [station name, walk minutes, [line ids], [osm node ids]]
                    "st": [[s["name"], s["walk_min"], s["lines"], s["ids"]] for s in p["stations"]]
                          or [[name, walk, [], []] for name, walk in _dedupe_stations(p["operator_stations"])],
                })
                for r in p["rooms"]:
                    keys = (am.xross_unit_amenities(r, building, contract) if op == "xross" else
                            am.unit_amenities(p, r, building, contract))
                    r["amenities"] = sorted(keys)
                    r["floor"] = am.floor_number(r)
                    r["initial_cost"] = initial_cost(r)
                    index_units.append({
                        "p": p["id"], "u": r["id"], "n": r["number"], "s": r["status"][0],
                        "d": r["available_from"], "r": r["rent"], "t": r["monthly_total"],
                        "sz": r["size_m2"], "f": r["floor"], "rt": r["room_type"], "rc": room_class(r["room_type"]),
                        "am": sorted(amenity_index[k] for k in keys), "l": unit_url(p, r),
                        # One-time costs, when it became free and the price before a drop: each left out when unknown
                        **{k: v for k, v in (("fe", r["contract_fee"]), ("ic", r["initial_cost"]),
                                             ("fs", r["free_since"]), ("pd", r["price_before"])) if v is not None},
                    })
            for operator in OPERATORS:
                _summary(operator, [p for p in props if p["operator"] == operator])
                misses = [(key, n) for key, n in am.unmatched.most_common() if _label_source(key[0]) == operator]
                if misses:
                    log.info("%s: %d facility labels not mapped to an amenity (top 15):", operator, len(misses))
                    for (group, label, icon), n in misses[:15]:
                        log.info("  %5d  %-14s %-44s icon=%s", n, group, label, icon)

        baseline = None if limited else _safety_check(
            {op: checks.measure([p for p in props if p["operator"] == op]) for op in scraped}, args)

        meta = {"updated": now, "scraper": os.environ.get("SCRAPER_VERSION"),  # see .github/scripts/should-scrape.sh
                "properties": len(props), "units": n_units,
                "available": sum(1 for u in index_units if u["s"] != "f"),
                "operators": {op: _counts([p for p in props if p["operator"] == op]) for op in OPERATORS}}

        groups = {a["key"]: a["group"] for a in am.catalog()}
        # A building with no rooms listed has nothing to show (and nothing links to it), so it gets no page
        buildings = [building_record(p, groups, year_now) for p in props if p["rooms"]]

        # 4. Write
        with step("write data files"):
            write_json(WEB_DATA / "areas.json", _areas(props, unit_counts))
            write_json(WEB_DATA / "amenities.json", {"groups": am.GROUPS, "items": am.catalog()}, pretty=True)
            write_json(WEB_DATA / "meta.json", meta, pretty=True)
            write_json(WEB_DATA / "buildings.json", buildings)  # our building pages, read at build time
            write_json(WEB_PUBLIC_DATA / "search-index.json",
                       {"updated": now, "amenities": amenity_keys, "properties": index_props, "units": index_units})
            write_json(WEB_PUBLIC_DATA / "history.json", room_history)
            # Publish the generated files too, so `npm run data:pull` can fetch them from the live site
            for name in ("areas.json", "amenities.json", "meta.json", "buildings.json"):
                shutil.copyfile(WEB_DATA / name, WEB_PUBLIC_DATA / name)
            if baseline is not None:
                write_json(LAST_GOOD, {"updated": now, "operators": baseline}, pretty=True)
        log.info("done: %s", meta)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", nargs="?", choices=["fetch", "process", "all"], default="all",
                    help="fetch = download only; process = parse + enrich + write from the cache; all = both")
    ap.add_argument("--limit", type=int, help="only the first N listings of each operator (local testing)")
    ap.add_argument("--offline", action="store_true", help="same as the `process` stage")
    ap.add_argument("--max-age-h", type=float, default=20, help="re-fetch cached Oakhouse pages older than this")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between Oakhouse page requests, per worker")
    ap.add_argument("--workers", type=int, default=3, help="parallel Oakhouse page fetchers (1 = sequential)")
    ap.add_argument("--max-geocode", type=int, help="cap new Nominatim lookups this run")
    ap.add_argument("--max-drop", type=float, default=0.10, help="safety check: allowed fractional drop in listings")
    ap.add_argument("--max-missing-rise", type=float, default=0.05,
                    help="safety check: allowed rise in the share of listings missing a field (0.05 = 5 points)")
    ap.add_argument("--accept", action="store_true",
                    help="write the data even if the safety check fails, and compare later runs with this one")
    ap.add_argument("--no-xross", action="store_true", help="skip Xross House")
    ap.add_argument("--xross-delay", type=float, default=2.0, help="seconds between x-house.co.jp detail requests, per worker")
    ap.add_argument("--xross-workers", type=int, default=1, help="Xross detail-page fetchers; keep the total near 1 req/s or the site blocks us (room lists are capped at 30/min regardless)")
    ap.add_argument("--xross-max-age-d", type=float, default=7, help="refetch Xross detail pages after this many days")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    setup_logging(args.verbose)
    stage = "process" if args.offline else args.stage
    if stage in ("fetch", "all"):
        fetch_stage(args)
    if stage in ("process", "all"):
        process_stage(args)


if __name__ == "__main__":
    main()
