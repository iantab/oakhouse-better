import json

import pytest

import geocode


@pytest.fixture
def files(tmp_path, monkeypatch):
    committed, state = tmp_path / "geocode.json", tmp_path / "state" / "geocode.json"
    state.parent.mkdir()
    monkeypatch.setattr(geocode, "COMMITTED", committed)
    monkeypatch.setattr(geocode, "STATE", state)
    return committed, state


@pytest.fixture
def requests(monkeypatch):
    """Coordinates asked for; the answer names the ward after them."""
    asked = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def get(self, url, params):
            asked.append((params["lat"], params["lon"]))
            return type("Response", (), {"raise_for_status": lambda self: None,
                                         "json": lambda self: {"address": {"city": f"Ward {params['lat'][:4]}"}}})()

    monkeypatch.setattr(geocode, "PoliteClient", Client)
    return asked


def test_a_later_run_does_not_ask_again(files, requests):
    committed, state = files
    committed.write_text("{}")
    first = geocode.Geocoder()
    assert first.lookup(35.7, 139.7)["ward"] == "Ward 35.7"
    first.save()
    committed.write_text("{}")  # CI starts from the committed file again; only the state folder survives
    assert geocode.Geocoder().lookup(35.7, 139.7)["ward"] == "Ward 35.7"
    assert len(requests) == 1


def test_committed_results_win_over_remembered_ones(files, requests):
    committed, state = files
    committed.write_text(json.dumps({"35.700000,139.700000": {"ward": "Committed"}}))
    state.write_text(json.dumps({"35.700000,139.700000": {"ward": "Old"}, "35.800000,139.700000": {"ward": "Remembered"}}))
    geocoder = geocode.Geocoder()
    assert geocoder.lookup(35.7, 139.7)["ward"] == "Committed"
    assert geocoder.lookup(35.8, 139.7)["ward"] == "Remembered"
    assert requests == []


def test_files_are_untouched_when_nothing_is_new(files, requests):
    committed, state = files
    committed.write_text('{"35.700000,139.700000": {"ward": "Committed"}}')
    geocoder = geocode.Geocoder()
    geocoder.lookup(35.7, 139.7)
    geocoder.save()
    assert committed.read_text() == '{"35.700000,139.700000": {"ward": "Committed"}}'
    assert not state.exists()


def test_an_error_answer_is_not_remembered(files, requests, monkeypatch):
    class Client(geocode.PoliteClient):
        def get(self, url, params):
            super().get(url, params)
            return type("Response", (), {"raise_for_status": lambda self: None, "json": lambda self: {"error": "Unable to geocode"}})()

    monkeypatch.setattr(geocode, "PoliteClient", Client)
    geocoder = geocode.Geocoder()
    assert geocoder.lookup(35.7, 139.7) is None
    assert geocoder.lookup(35.7, 139.7) is None
    assert len(requests) == 2
