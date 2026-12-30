"""Turns the train lines stations.py finds on OpenStreetMap into the list people pick from: one entry per line, under
one name and one operator.

Mappers name lines and operators in their own ways: in English or Japanese, with or without accents, once per
direction, or by a train that runs on over another company's line.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from typing import Any

# Operator → pattern for the names it has on OpenStreetMap
OPERATORS = {
    "JR East": r"East Japan Railway|東日本旅客鉄道|JR東日本|JR East",
    "JR Central": r"Central Japan Railway|東海旅客鉄道|JR東海|JR Central",
    "JR West": r"West Japan Railway|西日本旅客鉄道|JR西日本|JR West",
    "JR Kyushu": r"Kyushu Railway|九州旅客鉄道|JR九州|JR Kyushu",
    "JR Hokkaido": r"Hokkaido Railway|北海道旅客鉄道|JR北海道|JR Hokkaido",
    "Enoshima Electric Railway": r"江ノ島電鉄",
    "Fukuoka City Subway": r"Fukuoka City|福岡市",
    "Hankai Tramway": r"阪堺",
    "Hankyu Railway": r"阪急(?!行)",  # not 北大阪急行
    "Hanshin Electric Railway": r"Hanshin|阪神",
    "Hokuso Railway": r"北総",
    "Keifuku Electric Railroad": r"京福",
    "Keihan Electric Railway": r"京阪",
    "Keikyu": r"Keikyu|京浜急行|京急",
    "Keio": r"Keio|京王",
    "Keisei Electric Railway": r"京成",
    "Kintetsu Railway": r"Kintetsu|近畿日本鉄道|近鉄",
    "Kobe City Subway": r"神戸市",
    "Kobe Electric Railway": r"神戸電鉄",
    "Kobe New Transit": r"神戸新交通",
    "Kyoto City Subway": r"Kyoto Municipal|京都市",
    "Maihama Resort Line": r"舞浜リゾートライン",
    "Metropolitan Intercity Railway": r"Metropolitan Intercity|首都圏新都市鉄道",
    "Nagoya City Subway": r"City of Nagoya|名古屋市",
    "Nankai Electric Railway": r"南海",
    "Nishitetsu": r"西日本鉄道|西鉄",
    "Odakyu Electric Railway": r"Odakyu|小田急",
    "Osaka Metro": r"Osaka Metro|Osaka Municipal|大阪市高速電気軌道|大阪市交通局",
    "Sapporo City Subway": r"札幌市",
    "Seibu Railway": r"Seibu|西武",
    "Sendai Subway": r"仙台市",
    "Shonan Monorail": r"湘南モノレール",
    "Sotetsu": r"Sagami Railway|Sotetsu|相模鉄道|相鉄",
    "Tama Monorail": r"Tama Intercity Monorail|多摩都市モノレール",
    "Tobu Railway": r"東武",
    "Toei": r"Tokyo Metropolitan Bureau|東京都交通局",
    "Tokyo Metro": r"東京地下鉄|東京メトロ",
    "Tokyo Waterfront Area Rapid Transit": r"東京臨海高速鉄道",
    "Tokyu Railways": r"Tokyu|東急",
    "Toyo Rapid Railway": r"T[oō]y[oō] Rapid|東葉高速",
    "Yamaman": r"山万",
    "Yokohama City Subway": r"横浜市",
    "Yokohama Seaside Line": r"横浜シーサイドライン",
    "Yurikamome": r"Yurikamome|ゆりかもめ",
}
# For lines without an operator, when the name doesn't say it either: name, after the rules below → operator
LINE_OPERATORS = {
    "JR Biwako Line": "JR West",
    "JR Chuo Rapid Line": "JR East",
    "JR East Tokaido Line": "JR East",
    "JR Kawagoe Line": "JR East",
    "JR Kobe Line": "JR West",
    "JR Sanyo Main Line": "JR West",
    "JR Sasaguri Line": "JR Kyushu",
    "JR Tsurumi Line": "JR East",
    "Kita-Osaka Kyuko Namboku Line": "Kita-Osaka Kyuko Railway",
    "Noseden Myoken Line": "Nose Electric Railway",
    "Ryutetsu Nagareyama Line": "Ryutetsu",
}
# Applied in this order, after accents are gone
_RULES = [(re.compile(pattern), to) for pattern, to in [
    # One entry per direction, line section or company: "(eastbound)", "(inner)", "(JB)", "(JR East)"
    (r"\s*\((?:(?:east|west|north|south|in|out)bound|up|down|inner|outer|[A-Z]{1,2}|JR \w+)\)$", ""),
    (r"^Keio Railway (?:Keio )?", "Keio "),
    (r"^Hanshin Railway Hanshin ", "Hanshin "),
    (r"^(Odakyu|Sanyo) Electric Railway ", r"\1 "),
    (r"^Osaka Municipal Subway ", "Osaka Metro "),
    (r"^Tokyu-", "Tokyu "),
    (r"^TOBU SKYTREE ", "Tobu Skytree "),
]]
# What the rules can't fix: name after the rules → name
NAMES = {
    "Arima Line": "Kobe Electric Railway Arima Line",
    "Blue Line": "Yokohama City Subway Blue Line",
    "Green Line": "Yokohama City Subway Green Line",
    "Ina Line by New Shuttle": "New Shuttle",
    "JR Central Chuo Suburban Line": "JR Chuo Main Line",
    "JR Central Main Line": "JR Tokaido Main Line",
    "JR Chuo JC Section Line": "JR Chuo Rapid Line",
    "JR Fukuchiyama Line": "JR Takarazuka Line",
    "JR中央線・青梅線 立川 => 西立川": "JR Ome Line",
    "JR鹿児島本線": "JR Kagoshima Line",
    "JRHachiko Line": "JR Hachiko Line",
    "Kagoshima Main Line": "JR Kagoshima Line",
    "Kawagoe Line": "JR Kawagoe Line",
    "KitaKyu Nanboku Line": "Kita-Osaka Kyuko Namboku Line",
    "Kobe City Subway Seishin-Yamate line / Hokushin line": "Kobe City Subway Seishin-Yamate Line",
    "Nagahori Tsurumi-Ryokuchi": "Osaka Metro Nagahori Tsurumi-ryokuchi Line",
    "Nanko Port Town Line": "Osaka Metro Nanko Port Town Line",
    "Osaka Monorail Kokusai Bunka Koen Toshi Monorail Line": "Osaka Monorail Saito Line",
    "Sagamo Line: Kioto - Sonobe": "JR Sagano Line",
    "Sasaguri Line": "JR Sasaguri Line",
    "Sobu Nagareyama Electric Railway": "Ryutetsu Nagareyama Line",
    "Sotestu Shin-Yokohama Line": "Sotetsu Shin-Yokohama Line",
    "Tokyo Metro - Mukogaoka-Yuen Bypass Line": "Odakyu Odawara Line",
    "Yokohama Minatomirai Railway Kodomonokuni Line": "Tokyu Kodomonokuni Line",
    "小田急江ノ島線": "Odakyu Enoshima Line",
    "新京成線": "Keisei Matsudo Line",  # its name since Keisei took it over in 2025
}
# The same for Japanese names: the short names people use, without the kind of train
_RULES_JA = [(re.compile(pattern), to) for pattern, to in [
    (r"^Subway |[\s　]+(?:普通|各停|各駅停車)$|\s*\([A-Z]+\)$|(?<=京メトロ)\s", ""),
    (r"^京浜急行電鉄", "京急"),
    (r"^近畿日本鉄道", "近鉄"),
    (r"^名古屋鉄道", "名鉄"),
    (r"^西日本鉄道", "西鉄"),
    (r"^大阪市高速電気軌道", "Osaka Metro"),
    (r"^(京王|京成|京阪|京福|小田急|西武|東急|東武|南海|阪急|阪神)(?:電鉄|鉄道|電気鉄道)", r"\1"),
    (r"^(..)\1", r"\1"),  # 京王京王線
]]
NAMES_JA = {
    "Aonami Line": "あおなみ線",
    "JR Chuo Rapid Line": "JR中央線快速",
    "Kanazawa Seaside Line": "金沢シーサイドライン",
    "Kobe City Subway Seishin-Yamate Line": "神戸市営地下鉄西神・山手線",
    "Osaka Monorail Saito Line": "大阪モノレール彩都線",
    "Ryutetsu Nagareyama Line": "流鉄流山線",
    "Tokyo Metro Fukutoshin Line": "東京メトロ副都心線",
    "Tokyu Oimachi Line": "東急大井町線",
}
# City subways whose lines are only called "Tozai Line" and the like, which more than one city has
_CITY_SUBWAYS = ("Kobe City Subway", "Kyoto City Subway", "Nagoya City Subway", "Sapporo City Subway", "Sendai Subway")
# Trains that run on over another line, or an entry for several lines at once
_COMBINED_RE = re.compile(r"bypass|through|Lines\b|[/&・]| - |Yokosuka-Sobu", re.I)
SAME_LINE_KM = 10  # entries with one name are different lines when all their stations are further apart than this


_COMPANY_RE = re.compile(r",? (?:Co\.?,? Ltd\.?|Inc\.?|Company)$")


def no_accents(text: str) -> str:
    """"Chūō" → "Chuo", as most names on the map and what people type."""
    # NFC puts Japanese letters back together, which NFD takes apart too
    return unicodedata.normalize("NFC", re.sub("[\u0302\u0304]", "", unicodedata.normalize("NFD", text)))


def operator(name: str | None) -> str | None:
    """One name for an operator. Trains that several companies run together have all of them, separated by ";"."""
    if not name:
        return None
    found = [next((short for short, pattern in OPERATORS.items() if re.search(pattern, part)),
                  _COMPANY_RE.sub("", no_accents(part.strip()))) for part in name.split(";")]
    return ";".join(dict.fromkeys(found))


def _operator_in(name: str) -> str | None:
    """The operator that a line's name mentions: "西武池袋線" → "Seibu Railway"."""
    return next((short for short, pattern in OPERATORS.items() if not short.startswith("JR") and re.search(pattern, name)), None)


def line_name(name: str, operated_by: str | None) -> str:
    """A line's name in one style: "Tokyu-Denentoshi Line" → "Tokyu Denentoshi Line"."""
    name = " ".join(no_accents(name).split())  # split() also takes the wide space of Japanese text
    for pattern, to in _RULES:
        name = pattern.sub(to, name)
    name = NAMES.get(name, name)
    if (operated_by or "").startswith("JR ") and not name.startswith("JR"):
        name = f"JR {name}"
    if operated_by in _CITY_SUBWAYS and not name.startswith(operated_by):
        name = f"{operated_by} {name}"
    return name


def line_name_ja(name: str, name_ja: str | None) -> str | None:
    """A line's Japanese name, by its tidied English name and what the map has."""
    if name in NAMES_JA:
        return NAMES_JA[name]
    for pattern, to in _RULES_JA:
        name_ja = pattern.sub(to, name_ja or "")
    return name_ja or None


def _near(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
    """Whether some station of one is near one of the other."""
    return any(math.hypot(s["lat"] - t["lat"], (s["lng"] - t["lng"]) * 0.8) * 111 <= SAME_LINE_KM for s in a for t in b)


def tidy(stations: list[dict[str, Any]], lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Returns the lines with one entry for each, and changes the stations' `lines` to match."""
    stops: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in stations:
        for line_id in s["lines"]:
            stops[line_id].append(s)

    # Leave out combined entries whose stations all have a line of their own
    combined = {l["id"] for l in lines
                if ";" in (l["operator"] or "") or _COMBINED_RE.search(line_name(l["name"], operator(l["operator"])))}
    for line_id in sorted(combined):
        if all(any(other not in combined for other in s["lines"]) for s in stops[line_id]):
            for s in stops.pop(line_id, []):
                s["lines"].remove(line_id)

    merged: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for l in sorted(lines, key=lambda l: (-len(stops[l["id"]]), l["id"])):
        if not stops[l["id"]]:
            continue
        run_by = operator(l["operator"]) or _operator_in(f"{l['name']} {l['name_ja'] or ''}")
        name = line_name(l["name"], run_by)
        # Some have a name in `ref` instead of the letters on the signs
        ref = l["ref"] if re.fullmatch(r"[A-Z]{1,3}", l["ref"] or "") else None
        found = {**l, "name": name, "name_ja": line_name_ja(name, l["name_ja"]),
                 "operator": run_by or LINE_OPERATORS.get(name), "ref": ref}
        twin = next((m for m in merged[name.casefold()] if _near(m["stops"], stops[l["id"]])), None)
        if twin:
            twin["stops"] += stops[l["id"]]
            for k, v in found.items():
                twin[k] = twin[k] or v
        else:
            merged[name.casefold()].append({**found, "stops": list(stops[l["id"]])})

    for s in stations:
        s["lines"] = []
    out, used = [], set()
    for l in (l for group in merged.values() for l in group):
        slug = re.sub(r"[^a-z0-9]+", "-", l["name"].lower()).strip("-") or l["id"]
        if slug in used:  # the same name in another part of the country
            slug += "-" + re.sub(r"[^a-z0-9]+", "-", (l["operator"] or str(len(used))).lower()).strip("-")
        used.add(slug)
        for s in {s["id"]: s for s in l.pop("stops")}.values():
            s["lines"].append(slug)
        out.append({**l, "id": slug})
    for s in stations:
        s["lines"].sort()
    return sorted(out, key=lambda l: (l["name"], l["id"]))
