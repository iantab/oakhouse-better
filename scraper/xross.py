"""Scrape Xross House (x-house.co.jp) into the same property/room records parse.py builds for Oakhouse.

Follows x-house.co.jp's robots.txt: listing URLs come from the sitemap, and only the English detail
pages (/en/sharehouse/…) and each property's room list (/ajax/load_more_rooms) are fetched. The map
and search endpoints that robots.txt closes to crawlers are never used. Coordinates come from the
detail page's map embed.

Detail pages change rarely, so they're cached gzipped in .cache/xross/detail and refetched after
7–14 days (spread by id so the refreshes don't all land on one day); CI keeps that folder in
actions/cache. Room lists carry availability and are fetched on every run; their endpoint allows
30 requests/minute per IP, which puts a ~55 min floor under a full run (1,634 listings).

    python xross.py --limit 5     # fetch + parse a few listings and print a summary (no files written)
"""

from __future__ import annotations

import argparse
import gzip
import json
import queue
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from selectolax.lexbor import LexborHTMLParser, LexborNode

from common import CACHE_DIR, PoliteClient, log, setup_logging

XROSS_URL = "https://x-house.co.jp"
ID_OFFSET = 100_000  # Xross ids share the site's /{kind}/{id}/ routes with Oakhouse ids
DETAIL_CACHE = CACHE_DIR / "xross" / "detail"
ROOMS_CACHE = CACHE_DIR / "xross" / "rooms"
ROOMS_INTERVAL_S = 2.1  # /ajax/load_more_rooms allows 30 requests/minute per IP; stay just under it

_PATH_RE = re.compile(r"<loc>https://x-house\.co\.jp/(sharehouse/([a-z-]+)/city/([a-z-]+)/xross-(\d+))/</loc>")
_TOKEN_RE = re.compile(r'<meta name="csrf-token" content="([^"]+)"')
_EMBED_RE = re.compile(r"maps\?output=embed&(?:amp;)?q=(-?\d+\.\d+),(-?\d+\.\d+)")
_LAYOUT_MARK = 'id="overview"'  # the "Property overview" section parse_xross reads; pages cached before Xross's
                               # December 2026 redesign don't have it
_DATE_RE = re.compile(r"(\d{4})[/-](\d{2})[/-](\d{2})")
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_AGE_RE = re.compile(r"(\d+)\s*to\s*(\d+)\s*years")
_AP_RE = re.compile(r"^AP\d+\s+")

# Oakhouse's area tree (prefecture → region → ward for Tokyo, prefecture → city elsewhere), so both
# operators share one area picker. Tokyo cities Oakhouse has no region for go to the Tama region.
TOKYO_REGIONS = {
    "ueno-asakusa-toyosu": ("Asakusa - Ueno - Toyosu", "edogawa koutou taito katsushika adachi sumida"),
    "ikebukuro-korakuen-akabane-nerima": ("Ikebukuro - Akabane - Nerima - Korakuen", "itabashi nerima toshima kita arakawa bunkyo"),
    "akihabara-aoyama-shinagawa-kamata": ("Kamata - Shinagawa - Akihabara - Aoyama", "ota minato shinagawa chuou chiyoda"),
    "shinjuku-takadanobaba-nakano-koenji": ("Shinjuku - Nakano - Koenji - Takadanobaba", "suginami shinjuku nakano"),
    "shibuya-meguro-setagaya": ("Shibuya - Meguro - Setagaya", "setagaya shibuya meguro"),
}
TAMA_REGION = ("kichijoji-tachikawa-koganei-machida", "Kichijoji - Tachikawa - Koganei - Machida")
# Xross slug → Oakhouse slug where they differ
SLUG_ALIASES = {"chuo": "chuou", "koto": "koutou", "higashikurume": "higasikurume", "niiza": "niza"}


def _text(node: LexborNode | None) -> str:
    return " ".join(node.text(separator=" ").split()) if node else ""


def _yen(text: str) -> int | None:
    m = _NUM_RE.search(text)
    return int(m.group().replace(",", "")) if m else None


def _br_split(node: LexborNode) -> list[str]:
    """Text of each <br>-separated line of a node, without <small> notes (other inline tags stay on their line)."""
    inner = re.sub(r"^<[^>]+>|</[^>]+>$", "", node.html or "")
    inner = re.sub(r"<small\b.*?</small>", "", inner, flags=re.S)
    parts = re.split(r"<br\s*/?>", inner)
    return [" ".join(LexborHTMLParser(f"<div>{p}</div>").css_first("div").text().split()) for p in parts]


def _lines(node: LexborNode | None) -> list[str]:
    """Cell contents split into items: <li>s if there are any, else <br>-separated lines. An item can carry a
    longer note, after a <br> or in a <small>, so only its first line is kept."""
    if node is None:
        return []
    lis = node.css("li")
    lines = [next((t for t in _br_split(li) if t), "") for li in lis] if lis else _br_split(node)
    return [t for t in lines if t]


def _facility_items(node: LexborNode | None) -> list[dict[str, Any]]:
    """Facility names from a cell, minus the explanatory sentences that sometimes follow them."""
    return [{"label": t, "icon": None} for t in _lines(node) if len(t) <= 60 and not re.search(r"\.( |$)", t)]


# ---------------------------------------------------------------------------------------- fetching

def listing_paths(client: PoliteClient) -> dict[int, str]:
    """{xross id: "sharehouse/{pref}/city/{city}/xross-{id}"} from the sitemap."""
    xml = client.get(f"{XROSS_URL}/sitemap.xml").text
    found = {int(xid): path for path, _, _, xid in _PATH_RE.findall(xml)}
    if not found:
        raise RuntimeError("x-house.co.jp sitemap contained no property URLs; layout changed?")
    return found


def _detail_path(xid: int) -> Path:
    return DETAIL_CACHE / f"{xid}.html.gz"


def _rooms_path(xid: int) -> Path:
    return ROOMS_CACHE / f"{xid}.html.gz"


def _read_gz(path: Path) -> str:
    return gzip.decompress(path.read_bytes()).decode("utf-8")


def _write_gz(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(text.encode("utf-8")))


class Blocked(Exception):
    """x-house.co.jp answered with something other than the page asked for (e.g. a firewall/bot page)."""


class Aborted(RuntimeError):
    """x-house.co.jp kept blocking us; the Xross scrape gives up (and the build fails) for this run."""


_blocked_logged = 0


def _blocked(xid: int, what: str, resp: httpx.Response) -> Blocked:
    """Build a Blocked error; the first few also log what came back, to see what the site sends."""
    global _blocked_logged
    headers = {k: v for k, v in resp.headers.items()
               if k.lower() in ("server", "content-type") or k.lower().startswith(("x-amzn", "cf-", "x-ratelimit"))}
    info = f"HTTP {resp.status_code} {headers} body={resp.text[:200]!r}"
    if _blocked_logged < 3:
        _blocked_logged += 1
        log.warning("xross %d %s: unexpected response: %s", xid, what, info)
    return Blocked(f"xross {xid} {what}: unexpected response (HTTP {resp.status_code})")


class Breaker:
    """Counts blocked responses in a row across the detail and room-list pipelines. After `trip` in a row,
    every fetcher pauses for `pause_s`; if the next `trip` are blocked too, the scrape is aborted, so a
    blocked run fails (and the live site keeps its data) instead of deploying a partial Xross."""

    def __init__(self, trip: int = 10, pause_s: float = 300):
        self.trip, self.pause_s = trip, pause_s
        self.lock = threading.Lock()
        self.streak = 0
        self.paused_once = False
        self.resume_at = 0.0
        self.aborted: str | None = None

    def wait(self) -> None:
        while True:
            with self.lock:
                if self.aborted:
                    raise Aborted(self.aborted)
                delay = self.resume_at - time.monotonic()
            if delay <= 0:
                return
            time.sleep(min(delay, 5))

    def ok(self) -> None:
        with self.lock:
            self.streak = 0
            self.paused_once = False

    def blocked(self) -> None:
        with self.lock:
            self.streak += 1
            if self.streak < self.trip:
                return
            self.streak = 0
            if self.paused_once:
                self.aborted = (f"x-house.co.jp is still blocking us after a {self.pause_s / 60:.0f} min pause; "
                                "stopping the Xross scrape")
                raise Aborted(self.aborted)
            self.paused_once = True
            self.resume_at = time.monotonic() + self.pause_s
            log.warning("xross: %d blocked responses in a row; pausing %.0f min", self.trip, self.pause_s / 60)

    def call(self, fn: Any, *args: Any) -> Any:
        """Run one fetch, retrying it once if it comes back blocked."""
        for attempt in range(2):
            self.wait()
            try:
                result = fn(*args)
            except Blocked:
                self.blocked()
                if attempt == 1:
                    raise
                continue
            self.ok()
            return result


class Fetcher:
    def __init__(self, delay: float, detail_max_age_d: float):
        self.client = PoliteClient(delay=delay)
        self.detail_max_age_d = detail_max_age_d
        self.token: str | None = None

    def _token(self, html: str | None = None) -> str:
        """Laravel CSRF token for the room-list POST; any page's <meta> works with the session cookie."""
        if html and (m := _TOKEN_RE.search(html)):
            self.token = m.group(1)
        if self.token is None:
            resp = self.client.get(f"{XROSS_URL}/en/")
            m = _TOKEN_RE.search(resp.text)
            if not m:
                raise _blocked(0, "csrf token", resp)
            self.token = m.group(1)
        return self.token

    def detail(self, xid: int, path: str) -> str | None:
        cached = _detail_path(xid)
        # Stagger refreshes over max_age..2*max_age days so they don't all expire together
        max_age_s = self.detail_max_age_d * 86400 * (1 + (xid % 7) / 7)
        if cached.exists() and time.time() - cached.stat().st_mtime < max_age_s:
            html = _read_gz(cached)
            if _LAYOUT_MARK in html:
                return html
        resp = self.client.get(f"{XROSS_URL}/en/{path}/")
        if resp.status_code == 404:
            log.info("xross %d is gone (404)", xid)
            return None
        resp.raise_for_status()
        if _LAYOUT_MARK not in resp.text:
            raise _blocked(xid, "detail page", resp)
        self._token(resp.text)
        _write_gz(cached, resp.text)
        return resp.text

    def rooms(self, xid: int) -> str:
        data = {"language_for_db_code": "en", "language": "en", "property_id": str(xid),
                "vac_check": "all", "kamata_load": "all"}
        for attempt in range(2):
            resp = self.client.post(f"{XROSS_URL}/ajax/load_more_rooms", data=data, headers={
                "X-Requested-With": "XMLHttpRequest", "X-CSRF-TOKEN": self._token()})
            if resp.status_code == 419 and attempt == 0:  # session/token expired
                self.token = None
                continue
            resp.raise_for_status()
            try:
                html = resp.json().get("html") or ""
            except ValueError:
                raise _blocked(xid, "room list", resp) from None
            _write_gz(_rooms_path(xid), html)
            return html
        raise RuntimeError(f"xross {xid}: room list kept failing")

    def close(self) -> None:
        self.client.close()


def load(entries: list[tuple[int, str]]) -> list[tuple[int, str, str, str]]:
    """(xross id, path, detail html, rooms html) from the cache, for the listings a fetch recorded."""
    out = []
    for xid, path in entries:
        detail, rooms = _detail_path(xid), _rooms_path(xid)
        if detail.exists() and rooms.exists():
            out.append((xid, path, _read_gz(detail), _read_gz(rooms)))
        else:
            log.warning("xross %d: not in the cache; skipping", xid)
    return out


def fetch_all(delay: float = 2.0, detail_max_age_d: float = 7, limit: int | None = None,
              workers: int = 1) -> list[tuple[int, str]]:
    """Download every live listing's detail page and room list into the cache; returns (xross id, path)."""
    # Room lists are throttled to 30 requests/minute per IP (x-ratelimit-limit: 30), so one thread
    # fetches them at just under that rate. Detail pages are fetched alongside by `workers` fetchers
    # (default 1, 2 s apart) and handed over through a queue. Keep the total near 1 request/s: a CI run
    # at ~2/s (3 detail fetchers) got the runner's IP blocked by the site's firewall after ~550 requests.
    rooms_f = Fetcher(ROOMS_INTERVAL_S, detail_max_age_d)
    paths = listing_paths(rooms_f.client)
    log.info("xross sitemap: %d listings", len(paths))
    ids = sorted(paths)[:limit] if limit else sorted(paths)
    ready: queue.Queue[int | None] = queue.Queue()  # ids whose detail page is cached
    local = threading.local()
    fetchers: list[Fetcher] = [rooms_f]
    lock = threading.Lock()
    breaker = Breaker()
    failed = gone = 0

    def get_detail(xid: int) -> None:
        nonlocal failed, gone
        f = getattr(local, "f", None)
        if f is None:
            f = local.f = Fetcher(delay, detail_max_age_d)
            with lock:
                fetchers.append(f)
        try:
            detail = breaker.call(f.detail, xid, paths[xid])
            if detail is not None:
                ready.put(xid)
            else:
                with lock:
                    gone += 1
        except Aborted:
            return  # the room-list loop raises it
        except Exception as exc:  # one bad listing shouldn't sink the crawl
            log.error("xross %d detail failed: %s", xid, exc)
            with lock:
                failed += 1

    def details_then_stop() -> None:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            list(pool.map(get_detail, ids))
        ready.put(None)

    out, done, start = [], 0, time.monotonic()
    producer = threading.Thread(target=details_then_stop, daemon=True)
    producer.start()
    try:
        while (xid := ready.get()) is not None:
            try:
                breaker.call(rooms_f.rooms, xid)  # cached as .cache/xross/rooms/{id}.html.gz
                out.append((xid, paths[xid]))
            except Aborted:
                raise
            except Exception as exc:
                log.error("xross %d rooms failed: %s", xid, exc)
                with lock:
                    failed += 1
            done += 1
            if done % 100 == 0:
                elapsed = time.monotonic() - start
                log.info("xross fetched %d/%d (%.0fs elapsed, ~%.0fs left)", done, len(ids), elapsed,
                         (len(ids) - done) * ROOMS_INTERVAL_S)
        producer.join()
        if breaker.aborted:
            raise Aborted(breaker.aborted)
        log.info("xross fetched %d listings in %.0fs (%d failed, %d gone)", len(out), time.monotonic() - start,
                 failed, gone)
        # A run with many failures would deploy a partial Xross; fail instead (covers the first run too,
        # when build.py's drop check has no previous counts to compare against)
        if failed > 0.1 * len(ids):
            raise Aborted(f"{failed} of {len(ids)} Xross listings failed; not using this scrape")
        return sorted(out)
    finally:
        breaker.aborted = breaker.aborted or "stopped"  # release any detail fetcher still waiting
        for f in fetchers:
            f.close()


# ----------------------------------------------------------------------------------------- parsing

def _details(tree: LexborHTMLParser, section: str) -> dict[str, LexborNode]:
    """{label: value cell} from the <dl> lists in one section of the detail page; the first of each label wins."""
    out: dict[str, LexborNode] = {}
    for row in tree.css(f"{section} dl > div"):
        label, value = _text(row.css_first("dt")), row.css_first("dd")
        if label and value is not None:
            out.setdefault(label, value)
    return out


def _stations(dd: LexborNode | None) -> list[dict[str, Any]]:
    """"Ueno Station · 5 minutes walk · JR Yamanote Line, …" entries → Oakhouse-style station records."""
    out = []
    for item in dd.css(".s") if dd is not None else []:
        walk = re.search(r"(\d+)\s*minutes? walk", _text(item))
        out.append({"station": re.sub(r"\s*Station$", "", _text(item.css_first("b"))),
                    "walk_min": int(walk.group(1)) if walk else None})
    return out


def _address_ja(tree: LexborHTMLParser) -> str | None:
    """Street address in Japanese, from the page's schema.org data (Xross leaves out the building number)."""
    for script in tree.css('script[type="application/ld+json"]'):
        try:
            nodes = json.loads(script.text())["@graph"]
            return next(n["address"]["streetAddress"] for n in nodes if n["@type"] == "Accommodation")
        except (ValueError, KeyError, TypeError, StopIteration):
            continue
    return None


def _area(pref: str, city: str) -> tuple[list[str], str, str, str]:
    """area_path and (prefecture, region, ward) names in Oakhouse's tree shape."""
    city = SLUG_ALIASES.get(city, city)
    city = re.sub(r"^(kyoto|kobe)-.+$", r"\1", city)
    city = re.sub(r"-shi$", "", city)
    city_name = city.replace("-", " ").title()
    pref_name = pref.title()
    if pref != "tokyo":
        return [pref, city], pref_name, city_name, city_name
    region = next((slug for slug, (_, wards) in TOKYO_REGIONS.items() if city in wards.split()), None)
    region_name = TOKYO_REGIONS[region][0] if region else TAMA_REGION[1]
    return ["tokyo", region or TAMA_REGION[0], city], "Tokyo", region_name, city_name


def _room_status(info: str) -> tuple[str, str | None]:
    m = _DATE_RE.search(info)
    if m:
        when = "-".join(m.groups())
        return ("available" if when <= date.today().isoformat() else "soon"), when
    if "No vacancy" in info or not info:
        return "full", None
    return "available", None


def _parse_rooms(html: str, kind: str, women_only: bool, registration_fee: int | None,
                 building_size: float | None) -> list[dict[str, Any]]:
    tree = LexborHTMLParser(html)
    type_names = [_text(li.css_first("span")) for li in tree.css(".tab-btn-list li")]  # not the "2 available" beside it
    rooms = []
    for i, cont in enumerate(tree.css(".tab-wrap > .tab-cont")):
        for card in cont.css("article.c-vacancy-card"):
            number = _text(card.css_first(".room-number .num"))
            info = _text(card.css_first(".room-number .info"))
            status, available_from = _room_status(info)
            # "Monthly total 56,500 yen" / "Rent 40,000 yen + Common Fee + Support Service Fee 16,500 yen"
            total = _yen(_text(card.css_first(".rent .num")))
            m = re.search(r"\bRent ([\d,]+) yen( \+|$)", _text(card.css_first(".rent")))
            rent = _yen(m.group(1)) if m else None
            features = [{"label": _text(li.css_first(".txt")), "icon": (li.css_first(".c-ico").attributes.get("class") or "").split()[-1]}
                        for li in card.css("ul.c-ico-list li") if li.css_first(".c-ico")]
            facilities: dict[str, list[dict[str, Any]]] = {}
            size = building_size
            for tr in card.css(".c-table01 tr"):
                label, td = _text(tr.css_first("th")), tr.css_first("td")
                if label == "Floor area":
                    m = _NUM_RE.search(_text(td))
                    size = float(m.group().replace(",", "")) if m else size
                elif label:
                    facilities[label] = _facility_items(td)
            # Apartment units are numbered by floor ("302" → 3F); share-house rooms aren't ("03")
            floor = f"{number[:-2]}F" if kind == "apartment" and re.fullmatch(r"\d{3,4}", number) else None
            rooms.append({
                "id": (card.attributes.get("id") or "").removeprefix("room-") or f"{i}-{number}",  # Xross's own room id
                "number": number,
                "status": status,
                "available_from": available_from,
                "rent": rent,
                "maintenance": total - rent if total is not None and rent is not None else None,
                "monthly_total": total,
                "contract_fee": registration_fee,
                "size_m2": size,
                "room_type": type_names[i] if i < len(type_names) else "",
                "floor_plan": None,
                "floor_label": floor,
                "max_occupancy": 2 if any(k.startswith("2 people") for k in facilities) else None,
                "requirements": [],
                "features": features,
                "facilities": facilities,
                "attrs": {"gender": "W"} if women_only or re.search(r"wom[ae]n only", info, re.I) else {},
                "specific_facilities": [],
            })
    return rooms


def parse_xross(detail_html: str, rooms_html: str, xid: int, path: str) -> dict[str, Any]:
    if _LAYOUT_MARK not in detail_html:
        raise ValueError("detail page has no property overview; layout changed?")
    tree = LexborHTMLParser(detail_html)
    feature, overview = _details(tree, "#feature"), _details(tree, "#overview")
    facilities, info = _details(tree, "#pd-facility"), _details(tree, "#pd-info")

    # "Share house (Some are for women only)", "Furnished apartment (Women only)"
    prop_type = _text(overview.get("Property Type"))
    kind = "apartment" if "apartment" in prop_type.lower() else "house"
    women_only = bool(re.search(r"women only|female only", prop_type, re.I)) and not re.search(r"\bSome\b", prop_type, re.I)

    promotions = [_text(p) for p in tree.css("#pd-info .campaign-title")]
    terms = [{"label": p, "icon": None} for p in promotions]
    # Being allowed to apply early ("Applications accepted from 52 days prior…") isn't a discount
    discounts = [p for p in promotions
                 if not re.search(r"security deposit|agency fee|brokerage|applications accepted", p, re.I)]

    registration_fee = next((_text(ini.css_first("p")) for ini in tree.css("#feature .ini")
                             if _text(ini.css_first("b")) == "Registration fee"), "")
    building = {k: _text(node) for k, node in (overview | info).items()
                if k in ("Building age", "Structure", "Capacity", "About smoking", "Age limit", "Contract Period",
                         "Guarantee company", "Cancellation fee (moving out fee)", "Contract renewal fee",
                         "Available languages")}
    building["Registration fee"] = registration_fee  # info's "Registration fee" row is about how to pay it
    building = {k: v for k, v in building.items() if v}
    # The free-text notes ("*Please note…") make these long; keep the first sentence
    for k in ("Contract Period", "Guarantee company"):
        if k in building:
            building[k] = building[k].split("*")[0].strip()

    # Icons say what there is ("Washing machine", "Elevator"); the list below them describes some of it further
    shared = {label: [{"label": label, "icon": None}] for label in map(_text, tree.css("#pd-facility .c-ico-list .txt"))}
    for label, node in facilities.items():
        if items := _facility_items(node):
            shared[label] = items

    # Some room lists leave out the floor area; the overview has it, but a range ("8.1～8.4㎡") says nothing about a room
    size = re.fullmatch(r"(\d+(?:\.\d+)?)㎡", _text(overview.get("Floor area")))

    address_lines = _lines(feature.get("Address"))
    postcode = next((a.lstrip("〒") for a in address_lines if a.startswith("〒")), None)
    address = " ".join(a for a in address_lines if not a.startswith("〒"))
    embed = _EMBED_RE.search(detail_html)

    _, pref, _, city, _ = path.split("/")  # sharehouse/{pref}/city/{city}/xross-{id}
    area_path, prefecture, region, ward = _area(pref, city)

    return {
        "id": ID_OFFSET + xid,
        "operator": "xross",
        "kind": kind,
        "name_missing": False,
        "category": "FURNISHED APARTMENT" if kind == "apartment" else "SHAREHOUSE",
        "name": _text(tree.css_first("h1.c-ttl03")),
        "url": f"{XROSS_URL}/en/{path}/",
        "updated": "",
        "address": address,
        "postcode": postcode,
        "address_ja": _address_ja(tree),
        "prefecture": prefecture,
        "region": region,
        "ward": ward,
        "area_path": area_path,
        "lat": float(embed.group(1)) if embed else None,
        "lng": float(embed.group(2)) if embed else None,
        "operator_stations": _stations(feature.get("Closest station")),
        "terminal": None,
        "terms": terms,
        "discounts": discounts,
        "building": building,
        "shared_facilities": shared,
        "room_types": [],
        "rooms": _parse_rooms(rooms_html, kind, women_only, _yen(registration_fee.split("→")[-1]),
                              float(size.group(1)) if size else None),
    }


# ---------------------------------------------------------------------------------------- grouping

def _building_name(name: str, numbers: list[str]) -> str:
    """"AP22 Sunrise Nakadai 101 (Kami-Itabashi)" → "Sunrise Nakadai (Kami-Itabashi)"."""
    name = _AP_RE.sub("", name)
    for n in numbers:
        name = re.sub(rf"\s+{re.escape(n)}(?=\s|$)", "", name)
    return " ".join(name.split())


def group_apartments(props: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Xross lists each furnished-apartment unit as its own property; merge units of one building
    (same street address and building name) into a single property whose rooms are the units.
    Unit pages fill in building details unevenly (one says "Structure: wooden", another omits the
    row), so the building takes each detail from the first unit that states it."""
    out, buildings = [], {}
    for p in sorted(props, key=lambda p: p["id"]):
        if p["kind"] != "apartment":
            out.append(p)
            continue
        name = _building_name(p["name"], [r["number"] for r in p["rooms"]])
        for r in p["rooms"]:
            r["url"] = p["url"]
        key = (p["address_ja"] or p["address"], name)
        if key not in buildings:
            buildings[key] = {**p, "name": name, "building": dict(p["building"])}
            out.append(buildings[key])
            continue
        b = buildings[key]
        b["rooms"] = b["rooms"] + p["rooms"]
        b["discounts"] = sorted(set(b["discounts"]) | set(p["discounts"]))
        for k, v in p["building"].items():
            b["building"].setdefault(k, v)
    return out


def fetch(args: argparse.Namespace) -> list[tuple[int, str]]:
    """build.py's fetch stage: download into the cache; returns the (xross id, path) entries for its manifest."""
    return fetch_all(delay=args.xross_delay, detail_max_age_d=args.xross_max_age_d, limit=args.limit,
                     workers=args.xross_workers)


def process(entries: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """build.py's process stage: parse the cached pages and group apartments; returns property records."""
    start = time.monotonic()
    props = []
    for xid, path, detail, rooms in load(entries):
        try:
            props.append(parse_xross(detail, rooms, xid, path))
        except Exception as exc:
            log.error("parse xross %d failed: %s", xid, exc)
    log.info("xross: parsed %d of %d listings in %.0fs", len(props), len(entries), time.monotonic() - start)
    grouped = group_apartments(props)
    log.info("xross: %d listings → %d properties, %d units", len(props), len(grouped),
             sum(len(p["rooms"]) for p in grouped))
    return grouped


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--xross-delay", type=float, default=2.0)
    ap.add_argument("--xross-max-age-d", type=float, default=7)
    ap.add_argument("--xross-workers", type=int, default=1)
    args = ap.parse_args()
    setup_logging()
    for p in process(fetch(args)):
        rooms = p["rooms"]
        log.info("%d %s | %s | %s | %s | %s,%s | %d rooms (%s) | stations %s", p["id"], p["category"], p["name"],
                 "/".join(p["area_path"]), p["address"], p["lat"], p["lng"], len(rooms),
                 ", ".join(f"{r['number']}:{r['status']}:{r['monthly_total']}" for r in rooms[:4]),
                 [s["station"] for s in p["operator_stations"]][:3])


if __name__ == "__main__":
    main()
