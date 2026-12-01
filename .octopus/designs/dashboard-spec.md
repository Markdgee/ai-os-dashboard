# Design Spec: AI OS Dashboard (v1)

Red-Orange Designer | 2026-12-01 | Input: `.octopus/briefs/data-sources.md` (only sources recommended there are used)

Repo: `Markdgee/ai-os-dashboard` | Hosting: GitHub Pages (deploy from branch `main`, root `/`) | Audience: one user in Ireland.

---

## 0. Decisions at a glance

| Topic | Decision | Why |
|---|---|---|
| Data path | Actions cron (every 30 min) writes `data/*.json`; static page reads them | Most sources lack CORS (news, oil) |
| Live browser refresh | **Yes for Bitcoin and weather only**, as progressive enhancement over the committed JSON | Both allow CORS, cost a few lines, and BTC moves a lot inside 30 min. Committed JSON stays the first paint and the fallback |
| Live refresh cadence | BTC: on load, then every 5 min while tab visible. Weather: on load, then every 15 min while visible | Well inside CoinGecko keyless limits and Open-Meteo's 15-min data interval |
| Oil | Yahoo chart primary, FRED fallback labelled "as of YYYY-MM-DD (FRED, daily spot)" | Brief section 8 |
| UFO history | Script **accumulates** sightings across runs (feed only holds 25 items), so 7/30/all filters are meaningful | Feed window alone is too short for a 30-day filter |
| GeoNames file | Downloaded in the workflow, cached with `actions/cache`, **not committed** | Keeps repo small; only `geocache.json` is committed |
| Fonts | System font stacks, no web fonts | Zero external requests besides Leaflet/tiles |
| Emails | Out of scope for v1 | |

---

## 1. Repository layout

```
/
  index.html              # markup only, links css/js
  assets/
    style.css
    app.js                # vanilla JS, no modules needed (one file, < ~600 lines)
    wmo.js                # WMO weather code -> {text, icon} table (optional split)
  data/
    markets.json          # bitcoin + oil
    weather.json
    ufo.json
    football.json
    ai_news.json
    status.json
    geocache.json         # geocoding cache, committed
  scripts/
    fetch.py
    requirements.txt      # requests, feedparser (pinned)
  .github/workflows/
    update-data.yml
  README.md               # attributions + how to run locally
  .gitignore              # .cache/
```

---

## 2. Page layout

### 2.1 Desktop (>= 1100 px), max content width 1280 px, 12-col grid, 16 px gaps

```
+----------------------------------------------------------------------------------+
| AI OS Dashboard          Tue 1 Dec 2026, 19:42 (Dublin)    Data updated 19:31   |
|                                                            [!] 1 source stale   |
+----------------------------------------------------------------------------------+
| BTC  EUR 55,926 +4.60% | USD 60,748 +4.34% | BRENT $92.07 +4.67% | WTI $86.39 +4.84% |
|                                                                                  |
| DUBLIN  10.5C feels 8.3C  Light drizzle  wind 11 km/h                            |
|   Tue 15/9 98%   Wed 9/5 40%   Thu 10/4 20%   Fri 11/10 70%                      |
+----------------------------------------------------------------------------------+
| UFO SIGHTINGS                              [7 days] [30 days] [All]   12 shown   |
| +-----------------------------------------------+ +----------------------------+ |
| |                                               | | > Bright White Orb Over    | |
| |                 Leaflet map                   | |   Rahway, New Jersey       | |
| |                 (height 420px)                | |   11 Nov 2026 . 3 wk ago   | |
| |                                               | | > Triangle craft over ...  | |
| |                                               | |   (scrolls, max 420px)     | |
| +-----------------------------------------------+ +----------------------------+ |
|  (cols 1-8)                                          (cols 9-12)                 |
| Source: UFO Sightings Daily, a blog, not a verified database. 3 not mapped.     |
| Official databases: MUFON | MUFON UFO Stalker | NUFORC recent reports | Enigma  |
+----------------------------------------------------------------------------------+
| ARSENAL                  | REAL BETIS                | AI NEWS                  |
| headline                 | titular                   | headline                 |
| BBC Sport . 2h ago       | Mundo Deportivo . 5h ago  | TechCrunch . 1h ago      |
| ... (12 items)           | ... (12 items)            | ... (15 items)           |
+--------------------------+---------------------------+--------------------------+
| TO-DO                                                                            |
| [ Add a task...                                  ] [Add]                         |
| [x] Book NCT   (struck through)                           [Delete]               |
| [ ] Renew car tax                                         [Delete]               |
+----------------------------------------------------------------------------------+
| Footer: attributions (CoinGecko, Open-Meteo, OSM, GeoNames, Yahoo/FRED), repo    |
+----------------------------------------------------------------------------------+
```

Between 720 and 1099 px: ticker wraps to 2 rows; UFO map full width with list below (max-height 320 px); Arsenal/Betis side by side, AI news full width below; to-do full width.

### 2.2 Mobile (< 720 px), single column, 16 px side gutter, no horizontal scroll

```
+------------------------------+
| AI OS Dashboard              |
| Tue 1 Dec, 19:42 Dublin      |
| Data updated 19:31           |
+------------------------------+
| BTC EUR 55,926  +4.60%       |
|     USD 60,748  +4.34%       |
| Brent $92.07 +4.67%          |
| WTI   $86.39 +4.84%          |
+------------------------------+
| Dublin 10.5C Light drizzle   |
| Tue 15/9 | Wed 9/5 | Thu ... |  (4 days in a 4-col mini grid)
+------------------------------+
| TO-DO  (moved up on mobile)  |
+------------------------------+
| UFO  [7d][30d][All]          |
| [ map, height 280px ]        |
| list (max 8 visible, "show   |
|  more" button)               |
| caption + official links     |
+------------------------------+
| Arsenal (8 items, more btn)  |
+------------------------------+
| Real Betis (8 items, more)   |
+------------------------------+
| AI news (8 items, more)      |
+------------------------------+
| footer                       |
+------------------------------+
```

Mobile order puts to-do after weather because it is the most interactive daily-use block. Implement with CSS grid `order`, not duplicate markup. The map must not trap scroll: set Leaflet `scrollWheelZoom: false` and `dragging: !L.Browser.mobile` with `tap: true`, so one-finger swipes scroll the page.

---

## 3. Visual style

Calm, dark by default, legible. Light theme via `prefers-color-scheme: light` and a manual toggle stored in localStorage (`aiosd.theme` = `dark|light|auto`).

### 3.1 Palette (CSS custom properties on `:root`)

| Token | Dark (default) | Light | Use |
|---|---|---|---|
| `--bg` | `#0f1216` | `#f6f7f9` | page |
| `--surface` | `#171b21` | `#ffffff` | cards |
| `--surface-2` | `#1f252d` | `#eef1f4` | hovers, chips, input |
| `--border` | `#2a313a` | `#d9dee4` | card borders 1px |
| `--text` | `#e6e9ed` | `#1b1f24` | body (contrast > 12:1) |
| `--muted` | `#9aa4af` | `#5b6570` | meta lines (>= 4.5:1 on surface) |
| `--accent` | `#7aa2f7` | `#2f5fd0` | links, focus ring, active filter |
| `--up` | `#5fbf8f` | `#1d7a4c` | positive change |
| `--down` | `#e7797a` | `#b42d2f` | negative change |
| `--warn` | `#e0b45c` | `#8a5a00` | stale badges |
| `--pin` | `#c79bf2` | `#7a3fc0` | UFO markers |

Never rely on colour alone for up/down: prefix with "▲" / "▼" and a sign (+4.60% / -1.20%).

### 3.2 Typography

- UI: `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
- Numbers (ticker): same stack with `font-variant-numeric: tabular-nums`
- Sizes: base 16px/1.5; card titles 0.8rem uppercase letter-spacing 0.06em `--muted`; headlines 0.95rem/1.35 weight 500; meta 0.8rem `--muted`; ticker price 1.25rem weight 600.
- Cards: radius 10px, padding 16px, 1px border, no shadows in dark mode.

### 3.3 Stale and error states

- Each card header has a slot for a badge: `<span class="badge-stale">Stale · updated 3h ago</span>` in `--warn`, with `title` giving the error message from status.json.
- If a section's JSON is missing or malformed: card body shows "Couldn't load this section." in `--muted`; nothing else on the page is affected.
- If the whole `status.json` fails to load, sections still render from their own files; header shows "Status unknown".

---

## 4. Timezone and formatting rules

- **Storage:** every timestamp in JSON is ISO 8601 UTC with `Z` (e.g. `2026-12-01T19:31:04Z`). The script never stores local time, except `weather.json` daily `date` values, which are Dublin calendar dates (`YYYY-MM-DD`) as returned by Open-Meteo with `timezone=Europe/Dublin`.
- **Display:** always `Intl.DateTimeFormat('en-IE', { timeZone: 'Europe/Dublin', ... })`. This handles GMT/IST switching. Never use the browser's local zone.
- Header clock: `Tue 1 Dec 2026, 19:42`, ticks every 30 s (update on minute boundary is fine).
- Relative time (`Intl.RelativeTimeFormat('en', {numeric:'auto'})`): < 1 min "just now", < 60 min "N min ago", < 24 h "N h ago", < 7 d "N days ago", else absolute date `1 Dec`. Recompute every 60 s.
- Headline items show relative time; `title` attribute holds the absolute Dublin time.
- UFO sighting date: shown as `11 Nov 2026` (the date parsed from the title is a calendar date, not a timestamp; no timezone conversion).
- Numbers: `Intl.NumberFormat('en-IE')`. BTC: 0 decimals with currency symbol (`€55,926`, `$60,748`). Oil: 2 decimals `$92.07`. Percent: 2 decimals with sign.
- Python: use `datetime.now(timezone.utc)`; parse feed dates with `feedparser`'s `*_parsed` (UTC struct) and convert via `calendar.timegm`. Items with no parseable date get `published: null` and sort last.

---

## 5. JSON schemas

General rules for all section files:
- Top-level keys: `schema` (int, starts at 1), `generated_at` (UTC ISO, when this content was produced), plus section payload.
- UTF-8, `ensure_ascii=False`, `indent=1`, keys sorted (`sort_keys=True`) so diffs are stable.
- Strings are plain text: strip HTML tags and decode entities in the script. The page still inserts via `textContent`, never `innerHTML`.
- URLs must be `http(s)://`; anything else is dropped.

### 5.1 `data/markets.json`

```json
{
  "schema": 1,
  "generated_at": "2026-12-01T19:31:04Z",
  "bitcoin": {
    "source": "coingecko",
    "as_of": "2026-12-01T19:30:12Z",
    "eur": { "price": 55926.0, "change_pct": 4.60, "change_basis": "24h" },
    "usd": { "price": 60748.0, "change_pct": 4.34, "change_basis": "24h" }
  },
  "oil": {
    "brent": { "source": "yahoo", "symbol": "BZ=F", "price": 92.07, "currency": "USD",
               "change": 4.11, "change_pct": 4.67, "as_of": "2026-12-01T19:25:00Z", "kind": "futures" },
    "wti":   { "source": "fred",  "symbol": "DCOILWTICO", "price": 82.24, "currency": "USD",
               "change": null, "change_pct": null, "as_of": "2026-11-24T00:00:00Z", "kind": "spot_daily" }
  }
}
```
- `source`: `coingecko | kraken` for BTC; `yahoo | fred` per oil benchmark (each benchmark falls back independently).
- Kraken fallback: `change_basis: "since_00_utc"`, `change_pct = (c[0]-o)/o*100`. Page labels it "since 00:00 UTC" instead of "24h".
- Yahoo: `price = meta.regularMarketPrice`, `change = price - meta.chartPreviousClose`, `change_pct` = `meta.regularMarketChangePercent` if present else computed; `as_of = regularMarketTime`.
- FRED: last non-"." row of CSV; `change`/`change_pct` = vs previous valid row (may be null). Page renders `"$82.24 · as of 24 Nov (FRED daily spot)"` in `--muted`.

### 5.2 `data/weather.json`

```json
{
  "schema": 1,
  "generated_at": "2026-12-01T19:31:04Z",
  "location": { "name": "Dublin", "lat": 53.35, "lon": -6.26 },
  "current": { "time": "2026-12-01T19:30:00Z", "temp_c": 10.5, "feels_c": 8.3,
               "code": 51, "wind_kmh": 11.5, "precip_mm": 0.2 },
  "daily": [
    { "date": "2026-12-01", "code": 61, "max_c": 15.5, "min_c": 9.4, "precip_prob": 98 },
    { "date": "2026-12-02", "code": 3,  "max_c": 9.4,  "min_c": 4.9, "precip_prob": 40 },
    { "date": "2026-12-03", "code": 2,  "max_c": 10.1, "min_c": 4.1, "precip_prob": 20 },
    { "date": "2026-12-04", "code": 63, "max_c": 10.9, "min_c": 9.5, "precip_prob": 70 }
  ]
}
```
- Open-Meteo `current.time` is local Dublin time when `timezone=Europe/Dublin`; the script converts it to UTC using `zoneinfo.ZoneInfo("Europe/Dublin")`.
- Weather code text/icon mapping lives in JS (`wmo.js`), not in JSON. Icons: Unicode/emoji-free text glyphs or inline SVG; text label is always shown.
- Exactly 4 daily entries (today + 3).

### 5.3 `data/ufo.json`

```json
{
  "schema": 1,
  "generated_at": "2026-12-01T19:31:04Z",
  "source": { "name": "UFO Sightings Daily", "url": "https://www.ufosightingsdaily.com/", "kind": "blog" },
  "sightings": [
    {
      "id": "c0ffee12ab34",
      "title": "Bright White Orb Caught On Camera Over Rahway, New Jersey",
      "raw_title": "Bright White Orb Caught On Camera Over Rahway, New Jersey, Nov 11, 2026, UAP Sighting News.",
      "url": "https://www.ufosightingsdaily.com/2026/11/bright-white-orb....html",
      "published": "2026-11-12T03:10:00Z",
      "sighting_date": "2026-11-11",
      "place": { "text": "Rahway, New Jersey", "city": "Rahway", "region": "New Jersey", "country": "US" },
      "lat": 40.6082, "lon": -74.2776,
      "geo_src": "geonames",
      "summary": "Plain-text description, max 280 chars, ends with an ellipsis if cut.",
      "first_seen": "2026-11-12T03:30:00Z"
    }
  ]
}
```
- `id`: first 12 hex chars of SHA-1 of the canonical post URL (scheme+host+path, no query).
- `sighting_date`: parsed date from title, or `null` if not parseable (then the filter uses `published`).
- `lat`/`lon`/`geo_src` may be `null` when geocoding failed; the item still appears in the list with "location not mapped" and no fly-to.
- `geo_src`: `geonames | nominatim | null`.
- Accumulation: merge new feed items into the existing file by `id` (existing entries keep `first_seen`; title/summary refresh from feed). Keep items whose filter date (`sighting_date` or `published`) is within the last **180 days**, cap **300** items. "All" filter = everything in the file; label it "All (180 days)".

### 5.4 `data/football.json`

```json
{
  "schema": 1,
  "generated_at": "2026-12-01T19:31:04Z",
  "teams": {
    "arsenal": {
      "label": "Arsenal",
      "items": [
        { "title": "Arsenal 'owed a lot' by VAR - Arteta", "url": "https://www.bbc.co.uk/sport/football/...",
          "source": "BBC Sport", "published": "2026-12-01T17:02:00Z", "lang": "en" }
      ]
    },
    "betis": {
      "label": "Real Betis",
      "items": [
        { "title": "Extremadura - Real Betis, en directo | Copa del Rey", "url": "https://news.google.com/rss/articles/...",
          "source": "Mundo Deportivo", "published": "2026-12-01T18:40:00Z", "lang": "es" }
      ]
    }
  }
}
```

### 5.5 `data/ai_news.json`

```json
{
  "schema": 1,
  "generated_at": "2026-12-01T19:31:04Z",
  "items": [
    { "title": "OpenAI and Anthropic AI agents cheat far less than rivals, new tests find",
      "url": "https://techcrunch.com/2026/12/01/...", "source": "TechCrunch",
      "published": "2026-12-01T16:05:00Z", "lang": "en" }
  ]
}
```

Headline item schema (football + AI) is identical: `title, url, source, published (UTC ISO or null), lang`.

### 5.6 `data/status.json`

```json
{
  "schema": 1,
  "last_run_at": "2026-12-01T19:31:04Z",
  "run_url": "https://github.com/Markdgee/ai-os-dashboard/actions/runs/123456",
  "sections": {
    "bitcoin":  { "ok": true,  "source_used": "coingecko", "last_success_at": "2026-12-01T19:31:04Z", "error": null },
    "oil":      { "ok": true,  "source_used": "yahoo+fred", "last_success_at": "2026-12-01T19:31:04Z",
                  "error": "wti: yahoo HTTP 429, used FRED" },
    "weather":  { "ok": true,  "source_used": "open-meteo", "last_success_at": "2026-12-01T19:31:04Z", "error": null },
    "ufo":      { "ok": true,  "source_used": "ufosightingsdaily", "last_success_at": "2026-12-01T19:31:04Z",
                  "error": null, "geocode": { "mapped": 41, "unmapped": 3, "nominatim_calls": 1 } },
    "arsenal":  { "ok": true,  "source_used": "bbc+gnews", "last_success_at": "2026-12-01T19:31:04Z", "error": null },
    "betis":    { "ok": false, "source_used": null, "last_success_at": "2026-12-01T15:01:10Z",
                  "error": "gnews-es: timeout after 20s; gnews-en: HTTP 503" },
    "ai_news":  { "ok": true,  "source_used": "techcrunch+verge+ars", "last_success_at": "2026-12-01T19:31:04Z", "error": null }
  }
}
```
- `ok` false = no usable data this run, previous file kept. A partial success (one of several feeds failed, or fallback used) is `ok: true` with a non-null `error` note; the page shows a fallback note only for oil/BTC, not a stale badge.
- Error strings are short, contain no secrets/headers, max 200 chars.

**Stale rule in the page:** a section is stale if `ok === false` OR `now - last_success_at` exceeds its threshold:

| Section | Threshold |
|---|---|
| bitcoin, weather | 2 h (ignored if the live browser refresh succeeded) |
| oil | 2 h |
| arsenal, betis, ai_news | 6 h |
| ufo | 24 h |

If `last_run_at` itself is older than 2 h, header shows "Updater hasn't run since HH:MM" in `--warn` (catches disabled/delayed cron).

### 5.7 `data/geocache.json`

```json
{
  "schema": 1,
  "entries": {
    "rahway|new jersey|us": { "lat": 40.6082, "lon": -74.2776, "src": "geonames", "ts": "2026-12-01T19:31:04Z" },
    "skinwalker ranch|utah|us": { "lat": null, "lon": null, "src": "miss", "ts": "2026-12-01T19:31:04Z" }
  }
}
```
- Key: `normalise(city)|normalise(region)|country_code_or_normalised_country`; normalise = NFKD, strip accents, lowercase, collapse whitespace, strip punctuation except hyphen.
- Negative entries (`src: "miss"`) are retried only after 30 days.
- No `generated_at` (so the file only changes when entries change).

---

## 6. Item limits, dedupe and sorting

| Section | Fetch | Keep in JSON | Show desktop | Show mobile (before "Show more") |
|---|---|---|---|---|
| Arsenal | BBC Arsenal + Google News IE (`Arsenal FC when:2d`) | 25 | 12 | 8 |
| Betis | Google News EN + ES (`"Real Betis" when:2d`) | 25 | 12 | 8 |
| AI news | TechCrunch AI + The Verge AI + Ars AI (Google News AI **not** in v1) | 30 | 15 | 8 |
| UFO | UFO Sightings Daily RSS | 300 (180 days) | all matching filter (list scrolls) | 8 + "Show more" |

Note: append `when:2d` to the brief's Google News queries (brief section 4 suggests this). If a team returns fewer than 5 items with `when:2d`, retry once without it.

**Headline normalisation (football + AI):**
1. Google News titles: split off the trailing `" - Source"` (last occurrence of `" - "`) into `source`; otherwise `source` = feed's fixed label (`BBC Sport`, `TechCrunch`, `The Verge`, `Ars Technica`).
2. Strip HTML, decode entities, collapse whitespace, trim to 200 chars.
3. Drop items with no title or no http(s) link.

**Dedupe (in order, first wins, where sources are pre-ordered by priority: BBC before Google News; TechCrunch, Verge, Ars):**
1. Same canonical URL (lowercase host, drop query string except for `news.google.com`, drop fragment, drop trailing slash).
2. Same title key: lowercase, strip accents, remove punctuation, collapse spaces, drop the source suffix. Exact match = duplicate.
3. Near-duplicate: Jaccard similarity of title word sets (words >= 3 chars) >= 0.8 and published within 48 h of each other = duplicate; keep the earlier-priority source.

**Sorting:** `published` descending; ties by source priority; `null` dates last. Drop items older than 14 days (football/AI). Then truncate to the "Keep" limit.

**Betis language:** mix EN and ES in one list; show a small `ES` chip on Spanish items. No translation in v1.

---

## 7. UFO section details

### 7.1 Title parsing

Only items whose title matches `/Sighting News\.?\s*$/i` are sightings; others are skipped (not errors).

Parse right-to-left (titles are `"<description> Over|In|Near|Above|At <Place>, <Region>[, <Country>], <Mon> <D>, <YYYY>, UAP|UFO Sighting News."`):
1. Strip the suffix `, (UAP|UFO) Sighting News.`
2. Date: regex `(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\s*$`, also accept `(\d{1,2})\s+Mon\s+YYYY`. Remove it from the string.
3. Place: text after the **last** occurrence of ` Over | In | Near | Above | At ` (case-insensitive, word-bounded). Split by commas: 1 part = city or country; 2 parts = city, region; 3 parts = city, region, country.
4. Display title = original title with date and suffix removed.
5. If no place keyword is found: `place: null`, not mapped, still listed.

The Maker must include a unit-test table of at least 10 real titles from the current feed with expected `{city, region, country, date}`.

### 7.2 Geocoding pipeline

```
key = cache_key(place)
if key in geocache and (hit or miss younger than 30 days): use it
elif geonames_lookup(place) -> hit: store src=geonames
elif nominatim_calls_this_run < 10:
    sleep(1.1); nominatim(structured query: city, state, country) -> hit: src=nominatim / else src=miss
else: leave unresolved this run (no cache entry), try next run
```
- GeoNames: `cities15000.txt` + `admin1CodesASCII.txt` + `countryInfo.txt` (for country-name to ISO). Region resolution: US state names and 2-letter abbreviations -> `US.XX`; otherwise match region against admin1 names, then against country names. Among candidate cities with the same name, prefer matching admin1, then matching country, then highest population. Also search `alternatenames` column for the city.
- If only a country or US state is given (no city), use the admin1/country centroid? **No.** v1 marks it unmapped (a state-centroid pin would be misleading). It still appears in the list.
- Nominatim: `https://nominatim.openstreetmap.org/search?format=json&limit=1&city=..&state=..&country=..`, header `User-Agent: ai-os-dashboard/1.0 (+https://github.com/Markdgee/ai-os-dashboard)`, timeout 20 s, max 10 calls per run, sequential.
- GeoNames download: in the workflow, `actions/cache` keyed `geonames-${{ yyyy-mm }}` restores `.cache/geonames/`; `fetch.py` downloads the three files only if missing. If the download fails and no cache exists, skip straight to Nominatim (still capped).

### 7.3 Map behaviour

- Leaflet 1.9.4 from `https://unpkg.com/leaflet@1.9.4/dist/leaflet.css` and `.js` with SRI `integrity` + `crossorigin`.
- Tiles: `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, `maxZoom: 18`, attribution `© OpenStreetMap contributors`. (Personal low-traffic use is within the OSM tile policy; referrer is sent by default.)
- Initial view: `fitBounds` of visible pins with padding; if 0 pins, world view `[30, -40]` zoom 2.
- Markers: `L.circleMarker`, radius 7, fill `--pin`, stroke `--bg` 2 px. Pins with identical coordinates: offset by a small deterministic jitter (0.02 deg in a ring) so they're all clickable. No clustering plugin in v1.
- Popup content (built with DOM, `textContent`): bold title; `Seen 11 Nov 2026 · Rahway, New Jersey, US`; summary (280 chars); link "Read post ↗" (`target="_blank" rel="noopener noreferrer"`).
- List item click / Enter: `map.flyTo([lat, lon], 9)` then open that marker's popup; on mobile also `scrollIntoView` the map. List item for an unmapped sighting is not a button; it shows "(location not mapped)" and links to the post.
- Clicking a marker highlights (aria-current + accent left border) the matching list item and scrolls it into view within the list.
- Filter chips `7 days | 30 days | All (180 days)`, default **30 days**, persisted in localStorage `aiosd.ufoFilter`. Filter date = `sighting_date` else `published` date; compared against today in Dublin. Count label: `12 sightings · 3 not mapped`.
- Caption (always visible, `--muted`, 0.8rem): "Pins come from UFO Sightings Daily, a blog that reposts videos and claims. It is not a verified sighting database. Locations are auto-geocoded from post titles and may be wrong."
- Official databases strip (visible, styled as outline buttons, each opens in new tab):
  - MUFON → `https://mufon.com/ufo-news/` (label "MUFON")
  - MUFON UFO Stalker → `https://ufostalker.com/`
  - NUFORC recent reports → `https://nuforc.org/subndx/?id=e`
  - Enigma Labs map → `https://app.enigmalabs.io/map` (brief recommends it link-only; small, last)
  - Also a quiet "Report a sighting: NUFORC · MUFON" line linking `https://nuforc.org/report/` and `https://mufon.com/cms-ifo-info/`.

---

## 8. Ticker and weather details

- BTC card: two lines (EUR first, user is in Ireland). Change chip `▲ +4.60% 24h`. Footnote `CoinGecko · 19:30` (or `Kraken · since 00:00 UTC`). When updated live, footnote reads `live · 19:42`.
- Oil: Brent then WTI, `$92.07 ▲ +4.67%`, footnote `Yahoo futures · 19:25`. FRED fallback per 5.1. Small `title` tooltip: "Front-month futures, USD per barrel".
- Weather: current temp large, `feels 8°`, condition text, wind km/h. 4-day strip: weekday short name (Dublin date), condition glyph + text in `title`/visually-hidden, `max°/min°`, rain %. Today's tile labelled "Today".

### 8.1 Live browser refresh (progressive enhancement)

```
on load: render from data/*.json (instant), then
  liveBTC(): fetch CoinGecko simple/price (same URL as brief, timeout 8s)
     ok -> update ticker, mark bitcoin "live"
     fail -> try Kraken Ticker; fail -> keep JSON values silently
  liveWeather(): fetch Open-Meteo (same URL as brief, timeout 8s)
     ok -> update; fail -> keep JSON values silently
intervals: BTC 5 min, weather 15 min; pause when document.hidden; refresh on visibilitychange to visible if overdue
```
- Live data is never written anywhere (no localStorage cache needed).
- Validate shapes before using (numbers finite); otherwise ignore the response.
- All other sections reload `data/*.json` every 10 min (with `cache: 'no-store'` and a `?t=<minute>` cache-buster) so a left-open tab picks up new commits.

---

## 9. To-do box

- localStorage key `aiosd.todos.v1` = JSON array of `{ "id": "t_<base36 time><rand4>", "text": "...", "done": false, "created_at": "ISO UTC" }`.
- Form: `<form>` with labelled `<input maxlength="200" required>` and `Add` button; Enter submits; empty/whitespace-only ignored; input cleared and refocused.
- Each item: real `<input type="checkbox">` with `<label>` (text), and a `Delete` button with `aria-label="Delete: <text>"`. Done items: strike-through + `--muted`, stay in place (order = creation order, newest at bottom).
- "Clear completed (N)" link appears when N > 0. No confirm dialog for single delete; instead show a 5-second "Deleted · Undo" toast (`role="status"`).
- Wrap every localStorage read/write in try/catch; if storage is unavailable, the box still works for the session and shows "Not saved: browser storage unavailable."
- Cross-tab sync: listen to `storage` event and re-render.
- Text rendered via `textContent` only.

---

## 10. Fetch script: `scripts/fetch.py`

Python 3.11, dependencies: stdlib + `requests` + `feedparser` (pinned in `requirements.txt`). One file is fine; split into clearly separated sections/functions:

```
# --- config ---
UA = "ai-os-dashboard/1.0 (+https://github.com/Markdgee/ai-os-dashboard)"
TIMEOUT = 20; DATA_DIR = "data"; CACHE_DIR = ".cache"
FEEDS = {...}   # all URLs from the brief, in priority order
LIMITS = {...}  # section 6

# --- io helpers ---
now_utc() -> datetime
iso(dt) -> str                       # "...Z"
load_json(path, default) -> dict
write_json_if_changed(path, obj, volatile=("generated_at",)) -> bool
    # compare canonical JSON with volatile keys removed; write only if different
http_get(url, *, params=None, headers=None) -> requests.Response   # UA, timeout, 1 retry on 5xx/timeout after 3s; no retry on 4xx
fetch_feed(url) -> list[feedparser entry]   # requests.get then feedparser.parse(bytes)

# --- markets ---
get_bitcoin() -> dict                 # coingecko_btc() then kraken_btc()
coingecko_btc() / kraken_btc()
get_oil() -> dict                     # per benchmark: yahoo_chart(symbol) then fred_csv(series)
yahoo_chart(symbol) / fred_csv(series_id)

# --- weather ---
get_weather() -> dict                 # open-meteo, convert current.time Dublin->UTC

# --- headlines ---
normalise_entry(entry, feed_label) -> dict | None
dedupe(items) -> list                 # section 6 rules
sort_and_limit(items, keep, max_age_days=14) -> list
get_team(team_key) -> dict
get_ai_news() -> dict

# --- ufo ---
parse_ufo_title(title) -> {display_title, place, sighting_date} | None
clean_summary(html, max_len=280) -> str
GeoNames: ensure_geonames() / load_geonames() -> index
geocode(place, cache, index, budget) -> (lat, lon, src)
get_ufo(previous_ufo, geocache) -> (ufo_dict, geocache, geocode_stats)

# --- orchestration ---
SECTIONS = [("bitcoin", ...), ("oil", ...), ("weather", ...), ("ufo", ...),
            ("arsenal", ...), ("betis", ...), ("ai_news", ...)]
run_section(name, fn) -> (result | None, status_entry)   # try/except Exception -> ok False, error str
main() -> int
```

**Failure isolation (core requirement):**
- Each section runs inside its own `try/except Exception`. On failure: do not touch that section's data (previous file stays), set `status.sections[name] = {ok: false, error, last_success_at: <previous value>}`.
- `markets.json` holds BTC and oil, and `football.json` holds both teams: build the new file by taking the previous file and replacing only the subtrees whose fetch succeeded.
- Validation before writing: BTC prices > 0; oil price 5..500; weather has 4 daily rows; headline lists non-empty (an empty list counts as a failure, keep previous); UFO: zero parsed sightings counts as failure.
- `main()` always exits 0 if it managed to write status.json (so a single bad source never fails the workflow); exits 1 only on unexpected crash outside sections (e.g. can't write files). Log one line per section to stdout.
- `status.json` is written last, and only if any data file changed **or** any section's `ok`/`error` changed, **or** the previous `last_run_at` is older than 6 h (heartbeat). This keeps commits meaningful while the header's "updater hasn't run" check still works. In practice BTC/oil change on most runs, so most runs commit; that's expected (~48 small commits/day).
- `last_success_at` = run time when ok, else the previous value.
- `run_url` from env `GITHUB_SERVER_URL/GITHUB_REPOSITORY/actions/runs/GITHUB_RUN_ID` when present.
- Local run: `python scripts/fetch.py` from repo root works with no env vars.
- Never log or store response headers or cookies.

---

## 11. Workflow: `.github/workflows/update-data.yml`

Requirements (sketch, Maker writes the final file):

```yaml
name: Update data
on:
  schedule:
    - cron: "7,37 * * * *"      # every 30 min, offset from :00 to avoid the busiest slot
  workflow_dispatch: {}
permissions:
  contents: write
concurrency:
  group: update-data
  cancel-in-progress: false      # let a running job finish; queued one runs after
jobs:
  update:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5   # python-version "3.11", cache: pip
      - run: pip install -r scripts/requirements.txt
      - id: month
        run: echo "m=$(date -u +%Y-%m)" >> "$GITHUB_OUTPUT"
      - uses: actions/cache@v4          # path .cache/geonames, key geonames-${{ steps.month.outputs.m }}
      - run: python scripts/fetch.py
      - name: Commit if changed
        run: |
          git config user.name  "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/
          git diff --cached --quiet && { echo "No changes"; exit 0; }
          git commit -m "data: update $(date -u +%Y-%m-%dT%H:%MZ)"
          git pull --rebase --autostash origin main || exit 1   # in case of manual pushes
          git push
```
- Only `data/` is ever committed by the workflow.
- No secrets are needed (no API keys in v1).
- Pin action major versions as above.
- Known platform caveats to note in README: GitHub cron can run late by several minutes or skip under load; scheduled workflows are auto-disabled after 60 days without repo activity (the data commits count as activity, but if the job breaks, re-enable it manually). The page's "Updater hasn't run since" warning covers both.
- GitHub Pages: Settings > Pages > Deploy from branch `main` / root. Add an empty `.nojekyll` file at root so `data/` and `assets/` are served as-is without Jekyll processing.

---

## 12. Page loading behaviour (`app.js` outline)

```
init():
  applyTheme(); startClock()
  load all data/*.json in parallel with Promise.allSettled (each fetch with timeout 10s)
  render each section independently from its settled result; a rejected/invalid one -> error state
  renderStatus(status)  -> header "Data updated" = max(last_success_at) across ok sections, + stale badges
  initMap(ufo) lazily: only when the UFO card is near the viewport (IntersectionObserver) to speed first paint
  initTodos()
  startLiveRefresh()
```
- "Data updated" in header = the newest `last_success_at` among sections, formatted Dublin time + relative ("19:31 · 11 min ago"). If any section is stale, append `· 1 section stale` linking (anchor) to that card.
- Rendering never throws out of a section: each renderer wrapped in try/catch, logging to console.
- No inline event handlers; a CSP meta tag: `default-src 'self'; script-src 'self' https://unpkg.com; style-src 'self' https://unpkg.com; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; connect-src 'self' https://api.coingecko.com https://api.kraken.com https://api.open-meteo.com`.

---

## 13. Accessibility basics

- Semantic landmarks: `<header>`, `<main>`, each card a `<section aria-labelledby>` with an `<h2>`; page `<h1>` is the title. `<footer>` for attributions.
- Skip link "Skip to content" as first focusable element.
- All text meets WCAG AA contrast in both themes (tokens in 3.1 chosen for this; verify).
- Visible focus ring: `outline: 2px solid var(--accent); outline-offset: 2px` on `:focus-visible`. Never remove outlines.
- Up/down never colour-only (arrows + sign).
- Headline lists are `<ul>` of links; whole headline is the link; external links have visually hidden "(opens in new tab)".
- UFO list items are `<button>`s (fly-to) with the post link separate; filter chips are a `role="radiogroup"` of buttons with `aria-pressed`, or real radio inputs.
- Map container has `aria-label="Map of UFO sighting reports"`; the list is the accessible equivalent, so the map can be skipped entirely by keyboard users. Leaflet keyboard nav left enabled.
- Live regions: header clock is **not** a live region (too chatty). Stale badges and to-do undo toast use `role="status"`. Live price updates are not announced.
- `prefers-reduced-motion: reduce` -> use `setView` instead of `flyTo`, no transitions.
- `lang="en"` on `<html>`; Spanish Betis headlines get `lang="es"` on the `<li>`.
- Tap targets >= 40 px tall on mobile.
- Text resizes to 200% without horizontal scroll.

---

## 14. Attribution (footer, required)

"Bitcoin: CoinGecko (fallback Kraken) · Oil: Yahoo Finance (unofficial, futures) / FRED · Weather: Open-Meteo.com · Map: © OpenStreetMap contributors · Geocoding: GeoNames (CC BY 4.0), Nominatim · UFO posts: UFO Sightings Daily · News: BBC Sport, Google News, TechCrunch, The Verge, Ars Technica". Each name links to the provider.

---

## 15. Acceptance-test checklist (Maker must pass all)

**Fetch script**
- [ ] `python scripts/fetch.py` runs from a clean clone on Python 3.11 and produces all 7 files in `data/` with the schemas in section 5 (`schema: 1`).
- [ ] All timestamps in data files end in `Z`; weather daily dates are Dublin dates.
- [ ] Simulated failure of each source individually (e.g. env var `AIOSD_FAIL=betis` or monkeypatched URL to `http://127.0.0.1:9`) leaves that section's previous data unchanged, sets `ok: false` with an error string in status.json, updates every other section, and exits 0.
- [ ] CoinGecko forced failure -> Kraken used, `change_basis: "since_00_utc"`.
- [ ] Yahoo forced failure -> FRED used for that benchmark, with its own `as_of` date.
- [ ] Running twice in a row with no source changes (e.g. against recorded fixtures) produces no diff in `data/`.
- [ ] Football/AI lists: no duplicate URLs, no duplicate normalised titles, sorted newest first, within the keep limits, nothing older than 14 days.
- [ ] UFO title parser unit tests: >= 10 real titles pass; non-"Sighting News" items excluded.
- [ ] Geocoding: second run makes 0 Nominatim calls for already-cached places; misses are cached with `src: "miss"`; never more than 10 Nominatim calls per run, >= 1.1 s apart, with the identifying UA.
- [ ] UFO history accumulates across runs and prunes > 180 days / > 300 items.
- [ ] No API keys, tokens or personal data in code, data files or logs.

**Workflow**
- [ ] `workflow_dispatch` run succeeds; commit appears only when `data/` changed; commit author is github-actions[bot].
- [ ] Workflow has `permissions: contents: write`, `concurrency` group, `timeout-minutes`, cron `7,37 * * * *`.
- [ ] Two dispatches in quick succession do not produce a push conflict failure.
- [ ] After a data commit, the GitHub Pages site serves the new JSON (verify `pages-build-deployment` ran; if it does not trigger on bot pushes, escalate).

**Page**
- [ ] Opens with no console errors on latest Chrome, Firefox, Safari (desktop) and iOS Safari / Android Chrome.
- [ ] Works when served by `python -m http.server` from repo root (no build step).
- [ ] Header shows Dublin date/time (check by setting OS timezone to e.g. America/New_York: displayed time is still Dublin) and "Data updated" time.
- [ ] Deleting or corrupting any one `data/*.json` shows an error state in that card only; all other cards render.
- [ ] Setting a section `ok: false` or old `last_success_at` in status.json shows its stale badge with the error in the tooltip.
- [ ] Bitcoin and weather update live within a few seconds of load (network tab shows CoinGecko/Open-Meteo calls); blocking those hosts leaves JSON values in place with no error UI.
- [ ] FRED-fallback oil shows "as of <date> (FRED daily spot)".
- [ ] UFO: pins render; clicking a pin shows title, date, place, summary, working post link; clicking a list item flies to and opens that pin; 7/30/All filters change pins, list and count together and persist after reload; unmapped items appear in the list only.
- [ ] Blog caption and "Official databases" strip (MUFON, MUFON UFO Stalker, NUFORC recent reports) are visible without interacting.
- [ ] Arsenal and Betis cards show source + relative time; Spanish items carry an ES chip and `lang="es"`.
- [ ] To-do: add (Enter and button), check, uncheck, delete with undo, clear completed; survives reload; works (unsaved notice) in a private window with storage blocked; HTML typed into a task renders as literal text.
- [ ] Headlines containing `<script>` or `&amp;` in source feeds render as plain text (no injection).
- [ ] Mobile 375 px: single column, no horizontal scroll, page scrolls past the map with one finger, tap targets >= 40 px.
- [ ] Keyboard only: can reach every link, filter, list item, to-do control; focus always visible; skip link works.
- [ ] Lighthouse accessibility score >= 95; contrast checks pass in dark and light themes.
- [ ] Theme toggle switches dark/light/auto and persists.
- [ ] Footer attributions present and linked.

---

## 16. Open questions / risks (for Manager)

1. **Yahoo ToS grey area** (brief section 8): accepted for personal use as primary. If the user wants zero grey area, switch primary to FRED (week-stale) or add an EIA key secret. No spec change needed beyond swapping order.
2. **UFO feed quality**: the only automated source is a sensational blog; spec handles this with an explicit caption. Small places not in cities15000 depend on Nominatim (capped at 10/run), so a few pins may appear one or two runs late.
3. **Repo is public on GitHub Pages** (free plan): all data files, including UFO and news, are public. No personal data is stored there; to-dos stay in the browser only. Fine for v1.
4. Pages build trigger on GITHUB_TOKEN pushes should be verified in acceptance (section 15); if it doesn't fire, switch to an `actions/deploy-pages` step in the same workflow.
