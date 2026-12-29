#!/usr/bin/env bash
# Decide whether this workflow run should scrape the listing sites or reuse the deployed data.
# Prints "scrape=true|false" and "version=…" (append to $GITHUB_OUTPUT) and a one-line reason on stderr.
#
# The version names the scraper's code. build.py writes it to meta.json, so the live site says which scraper made
# its data. Comparing that with this checkout, instead of looking at what the push changed, still scrapes when a
# newer push replaced the waiting run of the push that changed the scraper.
#
# Env: EVENT (github.event_name), DISPATCH_SCRAPE (inputs.scrape), SITE_URL (default: the live site).
set -uo pipefail

# Everything committed under scraper/ except what can't change the data
version=$(git ls-tree -r HEAD scraper | grep -vE $'\t''scraper/(tests/|requirements-dev\.txt)' | git hash-object --stdin)

case "${EVENT:-}" in
  workflow_dispatch)
    scrape="${DISPATCH_SCRAPE:-true}"; why="manual/daily run" ;;
  push)
    if ! live=$(curl -fsS --max-time 30 "${SITE_URL:-https://iantab.github.io/oakhouse-better/}data/meta.json" | jq -r '.scraper'); then
      scrape=true; why="couldn't read the live data"
    elif [ "$live" = "$version" ]; then
      scrape=false; why="the live data was made by this version of the scraper"
    else
      scrape=true; why="the live data was made by another version of the scraper ($live)"
    fi ;;
  *)
    scrape=true; why="event '${EVENT:-}'" ;;
esac

echo "scrape=$scrape"
echo "version=$version"
echo "Scrape: $scrape ($why)" >&2
