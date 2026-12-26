# AI OS Dashboard

A personal one-page dashboard. It is a static site on GitHub Pages, and its data is refreshed by a GitHub Actions job every 30 minutes. It needs no build step and no API keys.

What it shows:

- **Markets:** Bitcoin in EUR and USD (CoinGecko, with Kraken as fallback), and Brent and WTI oil (Yahoo Finance futures, with FRED daily spot as fallback).
- **Dublin weather:** current conditions and a 4-day forecast (Open-Meteo).
- **UFO sightings:** a clustered Leaflet map and a list built from the UFO Sightings Daily blog feed. Places are parsed from post titles and geocoded with GeoNames, then Nominatim. If the city can't be found, the pin goes to the state or country centre (`geo_precision`: `city` / `region` / `country`; centres are in `scripts/centroids.json`). Approximate pins are drawn hollow and dashed. Each post is classed as `kind: sighting` or `other` (space, NASA photos, archives, opinion). Only sightings are mapped; the others sit in a collapsed "Other UFO stories" list. In dark mode the OSM tiles are darkened with a CSS filter on the tile pane only. The section also links to MUFON, MUFON UFO Stalker, NUFORC and Enigma Labs.
- **Football news:** Arsenal (BBC Sport and Google News) and Real Betis (Google News in English and Spanish).
- **AI news:** TechCrunch AI, The Verge AI and Ars Technica AI, merged and de-duplicated.
- **To-do box:** stored only in your browser (`localStorage`). It is never committed or sent anywhere.

All times are shown in Dublin time (`Europe/Dublin`), whatever time zone the viewing device is set to.

## How it updates

The workflow is `.github/workflows/update.yml`. It runs on a cron (`7,37 * * * *`), on manual dispatch, and on pushes to `main`. Each run:

1. Sets up Python 3.11 and installs `scripts/requirements.txt`.
2. Restores the GeoNames files from `actions/cache` (`.cache/geonames`, refreshed monthly; these files are not committed).
3. Runs `python scripts/fetch.py`, which writes `data/*.json`.
4. Commits `data/` as `github-actions[bot]`, but only if something changed. The commit message contains `[skip ci]` and the push trigger ignores `data/**`, so the bot's own commits never re-trigger the workflow.
5. Uploads `index.html`, `assets/` and `data/` as a Pages artifact and deploys it with `actions/deploy-pages`.

A concurrency group stops runs from overlapping.

**One-time GitHub setup:** go to Settings > Pages > Build and deployment > Source and choose **GitHub Actions**. The repo must be public to use Pages on a free account. Nothing personal is stored in it.

**Failure isolation:** each section (bitcoin, oil, weather, ufo, arsenal, betis, ai_news) is fetched inside its own try/except.

- If a section fails, its previous data is kept and `data/status.json` records `ok: false` with a short error. The page then shows a "Stale" badge on that card, with the error in its tooltip.
- If a fallback was used, or one of several feeds failed, the section stays `ok: true` and the note goes in `error`.
- The script exits 0 whenever it managed to write `status.json`.

**Platform caveats:**

- GitHub cron can run several minutes late, or skip a run under load.
- Scheduled workflows are disabled automatically after 60 days without repository activity. The data commits normally count as activity, but if the job breaks you will need to re-enable it by hand.
- The page header shows "Updater hasn't run since HH:MM" when the last run is more than 2 hours old.

## Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python scripts/fetch.py           # refresh data/*.json (needs network)
python3 -m http.server 8000                 # then open http://localhost:8000
```

The first run downloads about 3.5 MB of GeoNames files into `.cache/geonames/`, which is gitignored.

Run the tests (no network needed):

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Simulating failures

`AIOSD_FAIL` takes a comma-separated list of names. A **section name** (`bitcoin`, `oil`, `weather`, `ufo`, `arsenal`, `betis`, `ai_news`) forces that section to fail. A **source tag** (`coingecko`, `kraken`, `yahoo`, `fred`, `open-meteo`, `ufosightingsdaily`, `bbc`, `gnews`, `techcrunch`, `verge`, `ars`, `nominatim`, `geonames`) points that source's requests at `http://127.0.0.1:9`, so the real HTTP request fails:

```bash
AIOSD_FAIL=betis,coingecko,yahoo .venv/bin/python scripts/fetch.py
```

The command above is expected to:

- keep Betis on its old data, flagged as stale;
- fall back to Kraken for Bitcoin (shown as "since 00:00 UTC");
- fall back to FRED for oil (shown as "as of <date> (FRED daily spot)").

Run it again without the variable to recover.

## Adding or changing feeds

All source URLs live at the top of `scripts/fetch.py`:

- **Headline feeds** are in `FEEDS`. Each entry is `(label, url, lang, is_google_news, tag)` and entries are listed in priority order, because dedupe keeps the first copy it sees.
  - Google News URLs contain `{when}`. The script fills it with `+when:2d`, and for football it retries without it if a team gets fewer than 5 items.
  - For Google News items, the source name is split off the `" - Source"` suffix of the title.
  - The number of items kept per section is set in `LIMITS`. The page shows 12 football headlines, 15 AI headlines, or 8 on mobile before "Show more".
- **To add a new headline section** you need four changes: a key in `FEEDS` and `LIMITS`, an entry in `sections` in `main()`, a JSON file write in `main()`, and a card plus renderer in `index.html` / `assets/app.js`.
- **Markets, weather and UFO URLs** are in `URLS`. The oil symbols and FRED series are in `OIL`.
- **For the `AIOSD_FAIL` simulation**, add the new host to `SOURCE_TAGS`.

Data rules:

- All JSON timestamps are UTC ISO 8601 with a trailing `Z`. The only exception is the weather `daily[].date` values, which are Dublin calendar dates.
- Files are written with sorted keys. They are written only when their content changes (`generated_at` is ignored for that comparison), so commits only happen when something actually changed.

## Files

| Path | What |
|---|---|
| `index.html`, `assets/` | The static page (vanilla JS, no build step). Leaflet 1.9.4 and Leaflet.markercluster 1.5.3 are loaded from unpkg with SRI, as are the Anybody and Hanken Grotesk fonts (Fontsource 6.0.0, OFL) |
| `assets/sky.js` | The header sky: works out the sun's position over Dublin for day, twilight or night, and shows clouds and rain from the current weather code |
| `data/*.json` | Generated data. `geocache.json` is the committed geocoding cache |
| `scripts/fetch.py` | The updater |
| `scripts/centroids.json` | Approximate country and US state centres (Google DSPL canonical lists) used for approximate UFO pins |
| `tests/` | `unittest` suite: UFO title parsing, place cleanup, classification and location fallback, dedupe/sort, geocode cache, and the end-to-end pipeline with fixtures |
| `.octopus/` | The design spec and data-source brief |

## Attribution

- Bitcoin: CoinGecko (fallback Kraken)
- Oil: Yahoo Finance (unofficial, futures) and FRED
- Weather: Open-Meteo.com
- Map: © OpenStreetMap contributors (Leaflet.markercluster for clustering)
- Country and US state centres: Google DSPL canonical countries/states lists
- Geocoding: GeoNames (CC BY 4.0) and Nominatim
- UFO posts: UFO Sightings Daily
- News: BBC Sport, Google News, TechCrunch, The Verge, Ars Technica

UFO Sightings Daily is a blog, not a verified sighting database.
