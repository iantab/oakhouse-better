"""The workflow's choice between a fresh scrape and the data already live (.github/scripts/should-scrape.sh)."""

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github/scripts/should-scrape.sh"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    commit(tmp_path, "scraper/build.py", "v1")
    return tmp_path


def commit(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", name], cwd=repo, check=True)


def decide(repo, event="push", live=None, **env):
    """The script's outputs when the live site's meta.json holds `live` (None: no such file)."""
    data = repo / "live" / "data"
    data.mkdir(parents=True, exist_ok=True)
    meta = data / "meta.json"
    meta.unlink(missing_ok=True)
    if live is not None:
        meta.write_text(json.dumps(live))
    out = subprocess.run(["bash", SCRIPT], cwd=repo, capture_output=True, text=True, check=True,
                         env={**os.environ, "EVENT": event, "SITE_URL": f"file://{repo}/live/", **env}).stdout
    return dict(line.split("=", 1) for line in out.splitlines())


def test_push_reuses_data_made_by_the_same_scraper(repo):
    version = decide(repo)["version"]
    commit(repo, "web/index.html", "changed")
    commit(repo, "scraper/tests/test_x.py", "changed")
    assert decide(repo, live={"scraper": version}) == {"scrape": "false", "version": version}


def test_push_scrapes_while_the_live_data_is_from_another_scraper(repo):
    version = decide(repo)["version"]
    commit(repo, "scraper/build.py", "v2")
    commit(repo, "web/index.html", "changed")  # this push replaced the waiting run of the one before
    assert decide(repo, live={"scraper": version})["scrape"] == "true"


@pytest.mark.parametrize("live", [None, {}, {"scraper": None}])
def test_push_scrapes_when_the_live_version_is_unknown(repo, live):
    assert decide(repo, live=live)["scrape"] == "true"


def test_manual_runs_follow_the_checkbox(repo):
    version = decide(repo)["version"]
    assert decide(repo, "workflow_dispatch", {"scraper": version}, DISPATCH_SCRAPE="true")["scrape"] == "true"
    assert decide(repo, "workflow_dispatch", None, DISPATCH_SCRAPE="false")["scrape"] == "false"
