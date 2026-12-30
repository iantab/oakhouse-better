import json

import pytest

import lines
from common import WEB_DATA


@pytest.mark.parametrize("name, short", [
    ("East Japan Railway Company", "JR East"),
    ("東日本旅客鉄道", "JR East"),
    ("西日本旅客鉄道", "JR West"),
    ("Transportation Bureau City of Nagoya", "Nagoya City Subway"),
    ("阪急電鉄", "Hankyu Railway"),
    ("北大阪急行電鉄", "北大阪急行電鉄"),  # not Hankyu (阪急)
    ("Saitama New Urban Transit Co., Ltd.", "Saitama New Urban Transit"),
    ("東武鉄道;東京メトロ", "Tobu Railway;Tokyo Metro"),
    (None, None),
])
def test_operator(name, short):
    assert lines.operator(name) == short


@pytest.mark.parametrize("name, operator, tidied", [
    ("Hankyū Kobe Main Line", "Hankyu Railway", "Hankyu Kobe Main Line"),
    ("Seibu Yurakucho Line (eastbound)", None, "Seibu Yurakucho Line"),
    ("Osaka Loop Line (inner)", "JR West", "JR Osaka Loop Line"),
    ("JR Chūō Main Line (JR Central)", "JR Central", "JR Chuo Main Line"),
    ("Kobe Kosoku Tozai Line (north section)", "Hankyu Railway", "Kobe Kosoku Tozai Line (north section)"),
    ("Keio Railway Keio New Line", "Keio", "Keio New Line"),
    ("Keio Railway Takao Line", "Keio", "Keio Takao Line"),
    ("Tōzai Line", "Kyoto City Subway", "Kyoto City Subway Tozai Line"),
    ("JR中央線・青梅線\u3000立川 => 西立川", "JR East", "JR Ome Line"),
    ("ポートライナー", None, "ポートライナー"),  # accents are gone, but not the ones of Japanese letters
])
def test_line_name(name, operator, tidied):
    assert lines.line_name(name, operator) == tidied


@pytest.mark.parametrize("name, name_ja, tidied", [
    ("Keio Line", "京王電鉄京王線", "京王線"),
    ("Hanshin Namba Line", "阪神電気鉄道阪神なんば線", "阪神なんば線"),
    ("Kintetsu Nara Line", "近畿日本鉄道奈良線 普通", "近鉄奈良線"),
    ("Kobe City Subway Kaigan Line", "Subway 神戸市営地下鉄海岸線", "神戸市営地下鉄海岸線"),
    ("Tokyo Metro Fukutoshin Line", "Tokyo Metro Fukutoshin Line", "東京メトロ副都心線"),
    ("Kurama Line", None, None),
])
def test_japanese_line_name(name, name_ja, tidied):
    assert lines.line_name_ja(name, name_ja) == tidied


def tidied(found, *stations):
    """The lines and each station's lines after tidy(), for lines as id: (name, operator, name_ja) and stations as
    (degrees north, their lines)."""
    raw = [{"id": k, "name": name, "operator": operator, "name_ja": name_ja, "ref": None, "colour": None}
           for k, (name, operator, name_ja) in found.items()]
    stops = [{"id": i, "lat": 35 + north, "lng": 139.0, "lines": list(ids)} for i, (north, ids) in enumerate(stations)]
    out = lines.tidy(stops, raw)
    assert {l["id"] for l in out} == {line_id for s in stops for line_id in s["lines"]}
    return [(l["name"], l["operator"]) for l in out], [s["lines"] for s in stops]


def test_entries_of_one_line_are_merged():
    out, stops = tidied({"a": ("Keihan Uji Line", "Keihan Electric Railway", None), "b": ("Keihan Uji Line", "京阪電気鉄道", "京阪宇治線")},
                        (0, "ab"), (0.01, "a"), (0.02, "b"))
    assert out == [("Keihan Uji Line", "Keihan Electric Railway")]
    assert stops == [["keihan-uji-line"]] * 3


def test_a_line_without_an_operator():
    out, _ = tidied({"a": ("Karasuma Line", None, "京都市営地下鉄烏丸線"), "b": ("JR Kobe Line", None, "JR神戸線")}, (0, "ab"))
    assert out == [("JR Kobe Line", "JR West"), ("Kyoto City Subway Karasuma Line", "Kyoto City Subway")]


def test_lines_with_one_name_in_two_places_stay_apart():
    out, stops = tidied({"a": ("JR Chūō Main Line", "JR East", None), "b": ("JR Chuo Main Line", "JR Central", None)},
                        (0, "a"), (0.01, "a"), (2, "b"))
    assert out == [("JR Chuo Main Line", "JR East"), ("JR Chuo Main Line", "JR Central")]
    assert stops == [["jr-chuo-main-line"], ["jr-chuo-main-line"], ["jr-chuo-main-line-jr-central"]]


def test_trains_that_run_on_over_another_line():
    found = {"own": ("Tokyu Toyoko Line", "Tokyu Railways", None),
             "on": ("Tokyo Metro - Toyoko bypass line", "Tokyu Corporation;Tokyo Metro", None)}
    assert tidied(found, (0, ["own", "on"]), (0.01, ["own"]))[1] == [["tokyu-toyoko-line"]] * 2
    # A station that would have no line left keeps it, and so does the rest of the line
    assert tidied(found, (0, ["own", "on"]), (0.01, ["on"]))[1] == [
        ["tokyo-metro-toyoko-bypass-line", "tokyu-toyoko-line"], ["tokyo-metro-toyoko-bypass-line"]]


def test_the_lines_we_have_are_tidy():
    known = json.loads((WEB_DATA / "lines.json").read_text(encoding="utf-8"))
    stations = json.loads((WEB_DATA / "stations.json").read_text(encoding="utf-8"))
    names = [(l["name"].casefold(), l["operator"]) for l in known]
    assert len(names) == len(set(names))
    assert {l["id"] for l in known} == {line_id for s in stations for line_id in s["lines"]}
