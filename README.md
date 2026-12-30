# Heya Search

An unofficial, faster way to search the share houses, social residences and furnished apartments of
[Oakhouse](https://www.oakhouse.jp/eng/) and [Xross House](https://x-house.co.jp/en/) in one place. Pick an area or
a train line, narrow it down by price, room and building, then open the room on the operator's site.

**Live site:** https://iantab.github.io/oakhouse-better/

## How it works

- **A scraper** (Python, in `scraper/`) collects both sites' listings once a day and turns them into JSON.
- **The site** (Astro, in `web/`) is static and hosted on GitHub Pages. Searching and filtering happen in your
  browser, so there's no server or database.
- **Facts only.** The site shows prices, sizes, stations, amenities and building facts. The operators' photos and
  descriptions are theirs, so every room links to its page on the operator's site instead.
- **"New" and price drops** come from `data/history.json`, which each scrape reads from the live site, adds to and
  publishes again. A room is new for 7 days after it became free; a lower price is marked for 14 days.

## Updates

- **Daily:** cron-job.org starts the **Scrape & deploy** workflow, which scrapes (about an hour) and redeploys.
- **By hand:** Actions → Scrape & deploy → Run workflow. Untick "scrape" to just rebuild with the current data.
- **On push to `master`:** the site rebuilds in a few minutes using the data already live. If that data was made by
  another version of `scraper/`, it scrapes first. Put `[no ci]` in the commit message to skip the run; the next push
  then scrapes if it needs to.
- **Safety net:** nothing is deployed, and the site keeps the previous data, if a scrape fails, either site's
  listing count drops by more than 10%, or many more listings than usual are missing data such as their location or
  price. If the change turns out to be real, run the workflow by hand with "accept" ticked.

Scraped listings are never committed; they live in the deployed site. (One-time setup: Settings → Pages →
Source: GitHub Actions.)

## Run it locally

```sh
cd web
npm install
npm run data:pull   # download the latest data from the live site
npm run dev         # http://localhost:4321/oakhouse-better/
```

To run the scraper yourself (Python 3.12+):

```sh
cd scraper
python -m venv .venv && .venv/Scripts/activate   # or: source .venv/bin/activate
pip install -r requirements.txt
python build.py --limit 20   # quick test on 20 listings per site
python build.py              # full run, about an hour
python build.py --help       # more options (download only, re-parse only, skip a site…)
```

## Tests

```sh
pip install -r scraper/requirements-dev.txt && python -m pytest scraper/tests   # parsers and the safety check
cd web && npm test && npm run check                                             # search filters, types
```

They run on every pull request and before each deploy. The parser tests use hand-written pages in
`scraper/tests/pages`; when a site changes its layout, update those along with the parser.

## Stations and addresses

Station and line data (from OpenStreetMap) and Oakhouse addresses (from Nominatim) are committed, because they
rarely change. The daily scrape remembers the addresses it looks up in between. Refresh the committed files every few
months, or when a site opens in a new area:

```sh
cd scraper
python build.py      # looks up addresses for new listings
python stations.py   # rebuilds stations.json and lines.json
```

Then commit `scraper/geocode.json` and `web/src/data/{stations,lines}.json`.

## Crawling politely

- **Oakhouse:** 3 fetchers, each waiting 1 s between pages.
- **Xross House:** only what its robots.txt allows: the sitemap, English listing pages and each listing's room list
  (never its map or search pages). The site limits room lists to 30 a minute, and its firewall blocked us at about
  2 requests a second, so the scraper stays near 1 a second and a run takes about an hour. **Don't speed this up.**
  If the site starts blocking anyway, the scraper waits 5 minutes, then stops without deploying.

## Languages

The site is in English, and in Japanese under `/ja/`. Every page is built once per language from the same file in
`web/src/pages/[...lang]/`, with its texts in two files that share their keys:

- `web/src/i18n/en.json` and `web/src/i18n/ja.json` hold everything the site itself says. To change a text, edit it
  in both. To add one, add its key to both and write `t('the.key')` in the page.
- `web/src/i18n/listings.ja.json` has the Japanese for words that come from the listings, which are scraped in
  English (amenities, fees, lease terms). A word that isn't there shows in English.

Station, line and area names come with the data, in both languages.

## Good to know

- Walking times are estimates: straight-line distance to the nearest OpenStreetMap stations at 80 m a minute,
  plus 25% for streets.
- Prices and vacancies change; always check the operator's page before applying.

## Credits

Station data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL). Oakhouse addresses:
Nominatim (OSM).
