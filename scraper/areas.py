"""Place listings in one area tree: prefecture → region → ward for Tokyo, prefecture → city elsewhere.

The tree and its slugs are Oakhouse's. Xross listings, and Oakhouse listings whose page doesn't say where they are
in it, are placed by city name. Tokyo cities Oakhouse has no region for go to the Tama region.
"""

from __future__ import annotations

import re

TOKYO_REGIONS = {
    "ueno-asakusa-toyosu": ("Asakusa - Ueno - Toyosu", "edogawa koutou taito katsushika adachi sumida"),
    "ikebukuro-korakuen-akabane-nerima": ("Ikebukuro - Akabane - Nerima - Korakuen", "itabashi nerima toshima kita arakawa bunkyo"),
    "akihabara-aoyama-shinagawa-kamata": ("Kamata - Shinagawa - Akihabara - Aoyama", "ota minato shinagawa chuou chiyoda"),
    "shinjuku-takadanobaba-nakano-koenji": ("Shinjuku - Nakano - Koenji - Takadanobaba", "suginami shinjuku nakano"),
    "shibuya-meguro-setagaya": ("Shibuya - Meguro - Setagaya", "setagaya shibuya meguro"),
}
TAMA_REGION = ("kichijoji-tachikawa-koganei-machida", "Kichijoji - Tachikawa - Koganei - Machida")
# Usual slug → Oakhouse's, where they differ
SLUG_ALIASES = {"chuo": "chuou", "koto": "koutou", "higashikurume": "higasikurume", "niiza": "niza"}
# Slugs that Oakhouse names oddly ("Saitama Niiza", "Fujimino city") or that don't spell the name
NAMES = {"chuou": "Chuo", "koutou": "Koto", "higasikurume": "Higashikurume", "niza": "Niiza", "hachioji": "Hachioji",
         "kawaguchi": "Kawaguchi", "fujimino": "Fujimino", "nagoya": "Nagoya"}

_ADDRESS_RE = re.compile(r"([A-Za-z'-]+)[ -](?:City|Ward), (?:([A-Za-z]+) Prefecture|(Tokyo))\s*$")

Area = tuple[list[str], str, str, str]  # path of slugs, then the prefecture's, region's and ward's names


def by_city(pref: str, city: str) -> Area:
    """Area for a prefecture and city or Tokyo ward, both as slugs ("chuo", "kyoto-shi")."""
    city = SLUG_ALIASES.get(city, city)
    city = re.sub(r"^(kyoto|kobe)-.+$", r"\1", city)
    city = re.sub(r"-shi$", "", city)
    city_name = NAMES.get(city) or city.replace("-", " ").title()
    if pref != "tokyo":
        return [pref, city], pref.title(), city_name, city_name
    region = next((slug for slug, (_, wards) in TOKYO_REGIONS.items() if city in wards.split()), None)
    region_name = TOKYO_REGIONS[region][0] if region else TAMA_REGION[1]
    return ["tokyo", region or TAMA_REGION[0], city], "Tokyo", region_name, city_name


def by_address(address: str) -> Area | None:
    """Area from the end of an English address: "…, Aoba Ward, Sendai City, Miyagi Prefecture" or "…, Kiyose City, Tokyo"."""
    m = _ADDRESS_RE.search(address)
    return by_city((m.group(2) or m.group(3)).lower(), m.group(1).lower()) if m else None
