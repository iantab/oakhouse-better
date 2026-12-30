import pytest

import stations


@pytest.mark.parametrize("tags, public", [
    ({"name": "吉祥寺", "operator": "京王電鉄"}, True),
    ({"name": "はくぶつかんきた", "train": "yes", "usage": "tourism"}, False),  # a museum's train
    ({"name": "寺務所", "monorail": "yes", "station": "funicular"}, False),  # a temple's slope car
    ({"name": "志茂田", "access": "private", "usage": "training"}, False),  # in a training centre
    ({"name": "川崎貨物"}, False),
    ({"name": "トロッコ嵐山", "train": "yes"}, False),
    ({"name": "山頂駅", "monorail": "yes"}, False),
    ({"name": "東京ターミナル", "operator": "日本貨物鉄道"}, False),
])
def test_places_nobody_commutes_from(tags, public):
    assert stations._is_public(tags) is public


def named(*parts):
    """English names the stations get, for (English name, Japanese name, how many metres north) of each."""
    found = [{"id": i, "name": name, "name_ja": name_ja, "lat": 35 + north / 111_000, "lng": 139.0}
             for i, (name, name_ja, north) in enumerate(parts)]
    stations.name_alike(found)
    assert all(s["slug"] == stations._slugify(s["name"]) for s in found)
    return [s["name"] for s in found]


@pytest.mark.parametrize("spellings, name", [
    (["Kichijōji", "Kichijoji"], "Kichijoji"),
    (["Shin-Ōsaka", "Shin-Osaka", "Shin-Ōsaka"], "Shin-Osaka"),  # names have no accents
    (["Minami-senju", "Minami-Senju", "Minami-Senju"], "Minami-Senju"),
    (["Kamiooka", "Kami-Ooka"], "Kami-Ooka"),
    (["Tenjinbashisuji-rokuchome", "Tenjinbashisuji 6-chome"], "Tenjinbashisuji 6-chome"),
])
def test_parts_of_a_station_get_one_name(spellings, name):
    assert named(*((s, "駅", 100 * i) for i, s in enumerate(spellings))) == [name] * len(spellings)


def test_other_stations_keep_their_names():
    assert named(("Kujō", "九条", 0), ("Kujo", "九条", 40_000)) == ["Kujo", "Kujo"]  # in Kyoto and in Osaka
    assert named(("Kencho-mae", "県庁前", 0), ("Kenchomae", "県庁前", 40_000)) == ["Kencho-mae", "Kenchomae"]
    assert named(("Sai", "西院", 0), ("Saiin", "西院", 170)) == ["Sai", "Saiin"]  # each operator's own name
    assert named(("Oji", "王子", 0), ("O-ji", "王寺", 300)) == ["Oji", "O-ji"]


def test_missing_english_name():
    assert named(("海老名", "海老名", 0), ("Ebina", "海老名", 250)) == ["Ebina", "Ebina"]
    assert named(("海老名", "海老名", 0), ("Ebina", "海老名", 25_000)) == ["海老名", "Ebina"]
    assert named(("川西能勢口", "川西能勢口", 0)) == ["Kawanishi-noseguchi"]
