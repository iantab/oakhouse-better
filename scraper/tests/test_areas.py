import pytest

import areas
import build

TAMA = "kichijoji-tachikawa-koganei-machida"


@pytest.mark.parametrize("pref, city, path, name", [
    ("tokyo", "chuo", "tokyo/akihabara-aoyama-shinagawa-kamata/chuou", "Chuo"),
    ("tokyo", "kiyose", f"tokyo/{TAMA}/kiyose", "Kiyose"),  # not one of Oakhouse's areas
    ("tokyo", "higashikurume", f"tokyo/{TAMA}/higasikurume", "Higashikurume"),
    ("saitama", "niiza", "saitama/niza", "Niiza"),
    ("kyoto", "kyoto-fushimi", "kyoto/kyoto", "Kyoto"),
])
def test_by_city(pref, city, path, name):
    area_path, _, _, ward = areas.by_city(pref, city)
    assert ("/".join(area_path), ward) == (path, name)


@pytest.mark.parametrize("address, path", [
    ("5-chome, Kurihama, Yokosuka City, Kanagawa Prefecture", "kanagawa/yokosuka"),
    ("3-chome, Sunatsu, Kokurakita Ward, Kitakyushu City, Fukuoka Prefecture", "fukuoka/kitakyushu"),
    ("4-chome, Chuo-Rinkan, Yamato City, Kanagawa Prefecture", "kanagawa/yamato"),
    ("2-chome, Nojio, Kiyose City, Tokyo", f"tokyo/{TAMA}/kiyose"),
    ("2-chome, Nakanobu, Shinagawa Ward, Tokyo", "tokyo/akihabara-aoyama-shinagawa-kamata/shinagawa"),
])
def test_by_address(address, path):
    assert "/".join(areas.by_address(address)[0]) == path


@pytest.mark.parametrize("address", ["", "Kyoto-fu Kyoto-shi Yamashina", "Hayama, Miura County, Kanagawa Prefecture"])
def test_address_without_a_city(address):
    assert areas.by_address(address) is None


@pytest.mark.parametrize("path, name", [
    ("tokyo", "東京都"),
    (f"tokyo/{TAMA}", "吉祥寺・立川・小金井・町田"),
    ("tokyo/akihabara-aoyama-shinagawa-kamata/chuou", "中央区"),
    (f"tokyo/{TAMA}/fuchu", "府中市"),
    ("kyoto/kyoto", "京都市"),
    ("saitama/nowhere", None),
    ("nowhere", None),
    ("nowhere/kita", None),
])
def test_japanese_name(path, name):
    assert areas.name_ja(path.split("/")) == name


def test_every_area_we_place_listings_in_has_a_japanese_name():
    regions = [(slug, wards.split()) for slug, (_, wards) in areas.TOKYO_REGIONS.items()]
    for path in [["tokyo", region, ward] for region, wards in regions for ward in wards] + [["tokyo", areas.TAMA_REGION[0]]]:
        assert areas.name_ja(path) and areas.name_ja(path[:2])


def test_area_tree_has_both_names():
    path, prefecture, region, ward = areas.by_city("tokyo", "chuo")
    prop = {"id": 1, "area_path": path, "prefecture": prefecture, "region": region, "ward": ward}
    [tokyo] = build._areas([prop, {**prop, "id": 2}], {1: 3, 2: 4})
    [chuo] = tokyo["children"][0]["children"]
    assert (tokyo["name_ja"], tokyo["properties"], tokyo["units"]) == ("東京都", 2, 7)
    assert (chuo["name"], chuo["name_ja"], chuo["units"]) == ("Chuo", "中央区", 7)
