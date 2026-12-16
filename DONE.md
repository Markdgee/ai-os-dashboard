# DONE: AI OS Dashboard v1 (Blue Maker)

Built to `.octopus/designs/dashboard-spec.md` and `.octopus/briefs/data-sources.md`, with the Manager's overrides applied:

- one workflow, `.github/workflows/update.yml`;
- Pages deployed through GitHub Actions;
- the user agent `ai-os-dashboard/1.0 (+https://github.com/Markdgee/ai-os-dashboard)`;
- a local `.venv`;
- no remote or push.

## What was built

| File | Purpose |
|---|---|
| `scripts/fetch.py` | The updater: 7 isolated sections, fallbacks (CoinGecko→Kraken, Yahoo→FRED), headline dedupe and sort, UFO title parser, GeoNames + Nominatim geocoder with a committed cache, UFO accumulation (180 days / 300 items), `status.json` write rules, and the `AIOSD_FAIL` failure simulation |
| `scripts/requirements.txt` | `requests==2.32.3`, `feedparser==6.0.11` |
| `index.html`, `assets/style.css`, `assets/app.js`, `assets/wmo.js`, `assets/theme.js` | The static page: CSP, Leaflet 1.9.4 with SRI, dark/light/auto theme, Dublin clock, stale badges, live BTC and weather refresh, UFO map and list with filters, headlines, to-do with undo |
| `.github/workflows/update.yml` | Cron `7,37 * * * *`, dispatch, and push to main (`paths-ignore: data/**`). Fetch, then commit `data/` with `[skip ci]`, then upload-pages-artifact, then deploy-pages. Has permissions, a concurrency group and timeouts |
| `tests/` | 46 unittest cases (see below) |
| `data/` | Live data from a real run on 2026-12-01 |
| `README.md`, `.gitignore`, `.nojekyll` | Docs and housekeeping |

## Test results

1. **Real run:** `python scripts/fetch.py` filled all 7 files with live data, and every section was `ok`:
   - markets: CoinGecko + Yahoo
   - weather: Open-Meteo
   - UFO: 22 sightings, 6 mapped
   - Arsenal 25, Betis 25 (EN+ES), AI 30
   - All timestamps end in `Z`. There are no duplicate URLs, and all lists are sorted.
2. **Simulated failures:**
   - `AIOSD_FAIL=betis,coingecko,yahoo`: Betis was flagged `ok:false` and its old subtree was kept unchanged. Bitcoin moved to Kraken (`since_00_utc`), and oil moved to FRED (`as_of 2026-11-24`, `spot_daily`). Exit code 0.
   - `AIOSD_FAIL=open-meteo,ufosightingsdaily,bbc`: these made real connection failures. Weather and UFO kept their files byte-identical and were flagged. Arsenal stayed `ok` with the note `bbc: … ConnectionError`.
3. **Unit tests:** `python -m unittest discover -s tests` ran 46 tests and all passed:
   - UFO parser: 25 real titles plus edge cases
   - dedupe and sort
   - geocode cache: miss caching, 30-day retry, cap of 10 calls with 1.1 s gaps, network errors not cached
   - end-to-end pipeline with fixtures: isolation for each section, fallbacks, no diff on a second run, accumulation and pruning, status heartbeat
4. **Local server:** `http.server` on port 8765 returned 200 for `index.html`, every asset and all 7 data files. I also loaded the page once in a browser:
   - no console errors;
   - pins rendered, and clicking a list item opened its popup and highlighted the list item;
   - live BTC and weather updated;
   - a corrupted `ai_news.json` showed the error state only in that card;
   - forcing `ok:false` or an old timestamp showed the stale badges with tooltips.
5. **Workflow YAML:** parsed with PyYAML. Triggers, permissions, concurrency and jobs were checked.

## Deviations and choices where the spec was silent or wrong

These are not redesigns. Each is flagged so the Manager can review it.

- **The workflow follows the Manager's override,** not spec §11: `update.yml` deploys Pages from Actions and commits with `[skip ci]`. `.nojekyll` is kept anyway.
- **Titles ending in ` VIDEO!!!`:** most real sighting titles end this way after "Sighting News.", so the spec regex would have excluded them. The parser strips a trailing `VIDEO!*` first.
- **Place parsing heuristics:**
  - A place part is cut at the first lowercase word, so "England before Shooting…" becomes "England".
  - Parts that contain digits or have more than 4 words are dropped.
  - "Landmark, City, State" and "State, USA" are recognised.
- **Bare place names with no region or country** (such as "Airport" or "NASA") are geocoded only to GeoNames cities with population of 100k or more, and never sent to Nominatim. Otherwise they produced false pins in Hawaii and Geneva.
- **Yahoo change:** with `range=5d`, `chartPreviousClose` is the close before the 5-day window, which gave a change with the wrong sign. The script uses `fulldayChange` / `regularMarketChangePercent` instead.
- **CSP:** added `https://tile.openstreetmap.org`, because `*.tile…` does not match the bare host the spec uses for tiles.
- **Status sources:** Betis's `source_used` is reported as `gnews`, covering both the EN and ES feeds.

## Acceptance checklist (§15)

**Fetch script:** all items were verified locally.

- 7 files produced, with `schema: 1` and `Z` timestamps
- per-source failure isolation
- Kraken and FRED fallbacks
- no diff on a second run (fixture test)
- headlines unique, sorted and limited, nothing older than 14 days
- 25 or more real UFO titles tested
- second run makes 0 Nominatim calls; misses cached; at most 10 calls, at least 1.1 s apart, with the user agent
- UFO accumulation and pruning
- no keys, tokens or personal data (grep checked)

**Workflow:**

- **Verified by review and YAML parse:** permissions, concurrency, timeouts, cron.
- **Can only be verified on GitHub:** a successful dispatch run, a bot-authored commit only when data changes, no push conflicts across two dispatches, and the Pages deploy serving new JSON.

**Page:**

- **Verified locally:**
  - runs under `http.server`
  - Dublin clock and "Data updated"
  - corrupted-file error state
  - stale badges and tooltips
  - live BTC and weather
  - UFO pins, popup, and list-to-map interaction
  - caption and official-links strip
  - ES chips with `lang="es"` (9 items)
  - theme toggle
  - footer links
- **Not verified, left for the Manager's browser pass:**
  - Firefox, Safari and mobile browsers
  - the 375 px layout and one-finger scrolling past the map
  - keyboard-only pass
  - Lighthouse score of 95 or more and contrast audit
  - to-do flows, including a private window with storage blocked
  - filters persisting after reload
  - the FRED label on the page (the logic is in place, but the live data is Yahoo)
  - the OS time zone override test

## Not done

- No GitHub repo, remote or push. That is for the Manager.
- Pages source must be set to "GitHub Actions" in the repo settings.

---

# DONE: UFO map overhaul (Blue Maker, 2026-12-16)

**Data (`scripts/fetch.py`)**

- Locations fall back city → state/province centre → country centre, stored as `geo_precision`. Centres come from the committed `scripts/centroids.json`; for non-US regions the script averages the GeoNames cities in that region.
- Place cleanup:
  - Leading and trailing descriptors are stripped ("Ocean Off", "Airport", "State Beach", "County", "Southern").
  - Trailing clauses are cut ("During Vacation", ", Second Cube Appears").
  - "Off" and "Outside" are now place keywords.
  - If no keyword works, a trailing ", <State/Country>" is used ("FAA Ground Stop, West Virginia", "Madison, Wisconsin, USA").
  - Bare words like "Airport" or "NASA" still get no pin.
- A city in a named US state must match that state. Puerto Rico and other US territories are sent to Nominatim as US states.
- Each item gets `kind` (`sighting` or `other`). Stored history is re-parsed on every run. Old-rule geocode misses are purged and retried (`GEO_RULES_VERSION`).
- **Real run:** 33 of 54 stored posts mapped (was 17): 25 to a city, 5 to a state, 3 to a country. 20 are `other`, and 1 sighting has no location.

**Page**

- Full-width section: on desktop (1000 px and up) the map takes 2/3 and is 560 px tall, with a scrolling list beside it. On mobile the map is 380 px tall.
- Basemap: OSM tiles, with a CSS filter on the tile pane in dark mode: `invert(1) hue-rotate(180deg) brightness(0.85) contrast(0.85) saturate(0.35)`. CARTO now needs an API key, so it isn't used.
- Glowing divIcon pins: pins from the last 7 days pulse (no pulse with reduced motion); approximate pins are hollow and dashed.
- Clusters use markercluster 1.5.3 with SRI.
- Themed popups.
- View buttons: Fit pins / World / Europe / North America.
- The list shows sightings only: hovering a row highlights its pin, and clicking flies to it and opens the popup.
- Other stories are in a collapsed `<details>`.
- Zoom is whole numbers only, because fractional zoom stopped markercluster from placing some pins after `flyTo`.

**Tests:** 70 pass (`tests/test_ufo_places.py` is new). Three existing tests were updated:

- Two titles that now give a place moved out of `test_ufo_parse`.
- The pipeline test now expects the state-centre fallback.
- `test_finish_strips_private_keys` failed once the date passed, so it now uses a fixed "now".
