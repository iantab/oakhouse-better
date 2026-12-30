import pytest

import areas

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
