"""Place listings in one area tree: prefecture → region → ward for Tokyo, prefecture → city elsewhere.

The tree, its slugs and the Japanese names of its regions are Oakhouse's. Xross listings, and Oakhouse listings whose page doesn't say where they are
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
REGIONS_JA = {
    "ueno-asakusa-toyosu": "浅草・上野・豊洲",
    "ikebukuro-korakuen-akabane-nerima": "池袋・赤羽・練馬・後楽園",
    "akihabara-aoyama-shinagawa-kamata": "蒲田・品川・秋葉原・青山",
    "shinjuku-takadanobaba-nakano-koenji": "新宿・中野・高円寺・高田馬場",
    "shibuya-meguro-setagaya": "渋谷・目黒・世田谷",
    "kichijoji-tachikawa-koganei-machida": "吉祥寺・立川・小金井・町田",
}
# Prefecture → its Japanese name, then its cities (Tokyo: also wards) as slug and Japanese name in turn
CITIES_JA = {
    "tokyo": ("東京都", """adachi 足立区 arakawa 荒川区 bunkyo 文京区 chiyoda 千代田区 chuou 中央区 edogawa 江戸川区
        itabashi 板橋区 katsushika 葛飾区 kita 北区 koutou 江東区 meguro 目黒区 minato 港区 nakano 中野区 nerima 練馬区
        ota 大田区 setagaya 世田谷区 shibuya 渋谷区 shinagawa 品川区 shinjuku 新宿区 suginami 杉並区 sumida 墨田区
        taito 台東区 toshima 豊島区 akiruno あきる野市 akishima 昭島市 chofu 調布市 fuchu 府中市 fussa 福生市
        hachioji 八王子市 hamura 羽村市 higashimurayama 東村山市 higashiyamato 東大和市 higasikurume 東久留米市
        hino 日野市 inagi 稲城市 kiyose 清瀬市 kodaira 小平市 koganei 小金井市 kokubunji 国分寺市 komae 狛江市
        kunitachi 国立市 machida 町田市 mitaka 三鷹市 musashimurayama 武蔵村山市 musashino 武蔵野市 nishitokyo 西東京市
        ome 青梅市 tachikawa 立川市 tama 多摩市"""),
    "kanagawa": ("神奈川県", """atsugi 厚木市 ayase 綾瀬市 chigasaki 茅ヶ崎市 ebina 海老名市 fujisawa 藤沢市 hadano 秦野市
        hiratsuka 平塚市 isehara 伊勢原市 kamakura 鎌倉市 kawasaki 川崎市 odawara 小田原市 sagamihara 相模原市
        yamato 大和市 yokohama 横浜市 yokosuka 横須賀市 zama 座間市 zushi 逗子市"""),
    "saitama": ("埼玉県", """ageo 上尾市 asaka 朝霞市 fujimi 富士見市 fujimino ふじみ野市 higashimatsuyama 東松山市
        iruma 入間市 kasukabe 春日部市 kawagoe 川越市 kawaguchi 川口市 koshigaya 越谷市 kumagaya 熊谷市 misato 三郷市
        niza 新座市 saitama さいたま市 sakado 坂戸市 sayama 狭山市 shiki 志木市 soka 草加市 toda 戸田市
        tokorozawa 所沢市 tsurugashima 鶴ヶ島市 wako 和光市 warabi 蕨市 yashio 八潮市"""),
    "chiba": ("千葉県", """abiko 我孫子市 chiba 千葉市 funabashi 船橋市 ichihara 市原市 ichikawa 市川市 kamagaya 鎌ケ谷市
        kashiwa 柏市 matsudo 松戸市 nagareyama 流山市 narashino 習志野市 narita 成田市 noda 野田市 sakura 佐倉市
        urayasu 浦安市 yachiyo 八千代市"""),
    "aichi": ("愛知県", "kariya 刈谷市 nagoya 名古屋市 toyota 豊田市"),
    "kyoto": ("京都府", "kyoto 京都市 muko 向日市 nagaokakyo 長岡京市 uji 宇治市"),
    "osaka": ("大阪府", """higashiosaka 東大阪市 hirakata 枚方市 ibaraki 茨木市 kadoma 門真市 moriguchi 守口市 neyagawa 寝屋川市
        osaka 大阪市 sakai 堺市 settsu 摂津市 suita 吹田市 takatsuki 高槻市 toyonaka 豊中市 yao 八尾市"""),
    "hyogo": ("兵庫県", """akashi 明石市 amagasaki 尼崎市 ashiya 芦屋市 himeji 姫路市 itami 伊丹市 kawanishi 川西市 kobe 神戸市
        nishinomiya 西宮市 takarazuka 宝塚市"""),
    "nara": ("奈良県", "nara 奈良市"),
    "fukuoka": ("福岡県", "fukuoka 福岡市 kasuga 春日市 kitakyushu 北九州市 onojo 大野城市"),
    "hokkaido": ("北海道", "sapporo 札幌市"),
    "miyagi": ("宮城県", "sendai 仙台市"),
    "okinawa": ("沖縄県", "naha 那覇市 Yonabaru-cho_shimajiri-gun 与那原町"),
}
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


def name_ja(path: list[str]) -> str | None:
    """Japanese name of the area at the end of a path of slugs, None if it isn't in the tables above."""
    prefecture, cities = CITIES_JA.get(path[0], (None, ""))
    if len(path) == 1:
        return prefecture
    pairs = iter(cities.split())
    return REGIONS_JA.get(path[-1]) or dict(zip(pairs, pairs)).get(path[-1])
