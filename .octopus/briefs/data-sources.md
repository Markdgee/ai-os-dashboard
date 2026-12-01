# Data Sources Brief: Personal Dashboard

Yellow Researcher | Tested 2026-12-01 ~19:15 Europe/Dublin | All fetches used `User-Agent: personal-dashboard/1.0`, with no cookies and no personal data.

Context: a Python 3.11 job runs on GitHub Actions every 30 minutes, writes JSON, and a GitHub Pages static page reads it.

> Local test note: python.org's macOS Python had no CA bundle, so the tests passed `cafile=/etc/ssl/cert.pem`. GitHub's Ubuntu runners have a working CA store, so the real job does not need this.

---

## ESCALATION: UFO sightings

**MUFON and NUFORC both turned out to be unusable as automated sources of recent sightings with locations.** Details are in sections 1 and 2. The best legitimate alternatives are in section 2b.

---

## 1. MUFON (mufon.com)

| Item | Finding |
|---|---|
| URLs tested | `https://mufon.com/robots.txt` (200), `https://mufon.com/feed/` (200, RSS), `https://mufon.com/` (200), `https://mufon.com/search_database-terms-and-conditions/` (200), `https://mufon.com/cms-ifo-info/` (200), `mufoncms.com` (DNS failure) |
| Sighting data | **None public.** Sighting reports live in the Case Management System (CMS). Its terms page says active members can access parts of the CMS sighting database as "a privilege of paid membership". Downloading content to redistribute it is prohibited, and permission requests go to media@mufon.com. |
| Public feed | `https://mufon.com/feed/` is a WordPress RSS feed of **news, podcasts and videos only**. It has no locations or sighting reports. Sample items: "Tranche 8: The AATIP Paper Trail" (29 Nov 2026); "MUFON Presents: The MUFON Alaska Jellyfish Case..." (22 Nov 2026). |
| robots.txt | Permissive: it only disallows `/wp-admin/`, `/wp-json/`, `/cdn-cgi/`, search and cart URLs. `/feed/` is allowed. |
| UFO Stalker (ufostalker.com, MUFON's public map) | This is an Angular JS app. robots.txt has `Disallow: /api/`, and the sitemap endpoint returned 502. Its data cannot be fetched without breaking robots.txt. |
| **RECOMMENDATION** | **LINK-ONLY for sightings.** Link to `https://ufostalker.com/` (live map), `https://mufon.com/cms-ifo-info/` (report a sighting) and `https://mufon.com/ufo-news/`. **Optional USE:** the `/feed/` RSS as a "MUFON news" headline list (titles and links only). |

## 2. NUFORC (nuforc.org)

| Item | Finding |
|---|---|
| URLs tested | `https://nuforc.org/robots.txt`, `https://nuforc.org/subndx/?id=e`, `https://nuforc.org/ndx/?id=event` |
| Result | **HTTP 403 on every URL, including robots.txt.** Each one returned a Cloudflare managed challenge page ("Just a moment...", challenges.cloudflare.com, JS required). The same happened with curl and with Python urllib. |
| Fields (known from the site, not verifiable today) | Databank index pages list: Occurred date/time, City, State, Country, Shape, Summary, Posted date, Images (Y/N), and a link to the full report (`/sighting/?id=NNNNN`). There is no lat/lon. |
| robots / ToS | Could not be read, because Cloudflare blocks even robots.txt for non-browser clients. That block is itself a clear signal that automated retrieval is unwelcome. |
| Anti-bot | Cloudflare JS challenge. A plain HTTP fetch from GitHub Actions **will fail**. Getting around it would mean browser automation or UA spoofing, which would defeat the site's protection. **Not recommended and not tested.** |
| **RECOMMENDATION** | **LINK-ONLY.** Link to `https://nuforc.org/subndx/?id=e` (reports by event date) and `https://nuforc.org/report/` (file a report). For data access, the user could email NUFORC and ask for permission or a feed. |

## 2b. Best legitimate alternatives for recent sighting reports

| Source | URL | Status | Fields | Notes | Recommendation |
|---|---|---|---|---|---|
| **UFO Sightings Daily** (blog) | `https://www.ufosightingsdaily.com/feeds/posts/default?alt=rss` | 200, 25 items | pubDate, title, link, HTML description. **Location and date are in the title**, e.g. "Bright White Orb Caught On Camera Over Rahway, New Jersey, Nov 11, 2026, UAP Sighting News." | robots.txt: `Allow: /` (only `/search` is disallowed). This is a Blogger RSS feed meant for syndication. Location has to be parsed from the title with the pattern "Over/In/Near <Place>, <Region>, <Date>". Some posts are not sightings (e.g. "Here is Proof Bigelow Aerospace..."), so filter on the "Sighting News" suffix. Editorial quality is low and sensational. | **USE (best available)**, with a regex title parser and geocoding (section 3) |
| Google News RSS "UFO sighting" | `https://news.google.com/rss/search?q=UFO+sighting+when:7d&hl=en-IE&gl=IE&ceid=IE:en` | 200, 43 items | Headline, source, date, link | Noisy (one hit was a parkrun report), and there are no structured locations | **USE as "UFO in the news" headlines only**, not for a map |
| Enigma Labs | `https://enigmalabs.io/`, `https://app.enigmalabs.io/map` | Site 200. Its API (`api.production.enigmalabs.io/map-features/cards`) returned **401** without an anonymous auth token. | Has geolocated sightings with media | The API is undocumented and internal. robots.txt sets `Content-Signal: use=reference`. | **LINK-ONLY** (`https://app.enigmalabs.io/map`) |
| UFO Stalker | `https://ufostalker.com/` | 200 (JS app) | | `/api/` is disallowed | **LINK-ONLY** |
| Reddit r/UFOs RSS | `https://www.reddit.com/r/UFOs/new/.rss` | **404** to an unauthenticated generic UA | | | **AVOID** |

**Suggested approach:** the UFO panel shows a small map plus a list built from the UFO Sightings Daily RSS (geocoded from the parsed title), and a link bar to NUFORC, MUFON/UFO Stalker and Enigma Labs.

## 3. Geocoding (for sightings without lat/lon)

| Option | Test | Notes | Recommendation |
|---|---|---|---|
| **GeoNames `cities15000.zip`** (offline) | `https://download.geonames.org/export/dump/cities15000.zip` reachable (206 on a range request) | CC-BY 4.0 with attribution. About 30k cities worldwide with population over 15k, plus lat/lon, country and admin1 code. Load it once (or commit a trimmed CSV of name, admin1, country, lat, lon) and match on "city + state/country" locally, with no network per lookup. Use `admin1CodesASCII.txt` to map "New Jersey" to US.NJ. | **USE as the primary lookup** |
| **Nominatim** (OSM) | `https://nominatim.openstreetmap.org/search?city=Phoenix&state=AZ&country=USA&format=json&limit=1` returned 200 with lat 33.448, lon -112.074 and `Access-Control-Allow-Origin: *` | Usage policy: at most 1 request per second, an identifying User-Agent is required (`personal-dashboard/1.0 (+repo URL)` is fine), no bulk or heavy use, and results must be cached. ODbL attribution: "© OpenStreetMap contributors". | **USE as a fallback** for misses only, with `time.sleep(1.1)` between calls |
| Caching | | Keep a `data/geocache.json` file in the repo keyed by the normalised string `"rahway|new jersey|us"` that stores `{lat, lon, src, ts}`, plus negative entries (`null`) so failed lookups are not retried every run. Commit it with the other JSON output. With this cache, most runs make zero network geocoding calls. | |

## 4. Football news

| Feed | URL | Status | Items | Sample |
|---|---|---|---|---|
| Google News: Arsenal (IE) | `https://news.google.com/rss/search?q=Arsenal+FC&hl=en-IE&gl=IE&ceid=IE:en` | 200 | 100 | "Injury update: Will Declan Rice play against Brentford? - Arsenal.com" (1 Dec 2026) |
| **BBC Sport: Arsenal** | `https://feeds.bbci.co.uk/sport/football/teams/arsenal/rss.xml` | 200 | 24 | "Arsenal 'owed a lot' by VAR - Arteta" (1 Dec 2026) |
| Google News: Real Betis (English) | `https://news.google.com/rss/search?q=%22Real+Betis%22&hl=en-IE&gl=IE&ceid=IE:en` | 200 | 100 | "Real Betis vs Rayo Vallecano: Spanish La Liga stats & head-to-head - BBC" (28 Nov) |
| Google News: Real Betis (Spanish) | `https://news.google.com/rss/search?q=%22Real+Betis%22&hl=es&gl=ES&ceid=ES:es` | 200 | 100 | "Extremadura - Real Betis, en directo \| Copa del Rey - Mundo Deportivo" (1 Dec) |
| Estadio Deportivo `/rss/betis/` | | 404 | | |
| AS `/rss/futbol/betis.xml` | | 404 | | |

- Google News RSS needs no key and is free for personal and non-commercial use. Items are not sorted by date, so **sort by pubDate** and keep the top N. Titles end in " - Source", which can be split off. Links are `news.google.com/rss/articles/...` redirect URLs, and they work as plain links. Adding `when:2d` to the query keeps results fresh.
- The BBC feed is official, clean and sorted. Use it for Arsenal, with Google News as a supplement.
- None of the feeds send CORS headers, so fetch them server-side in Actions (this is already the plan).
- **RECOMMENDATION:** Arsenal: **USE** BBC Arsenal plus Google News (IE). Betis: **USE** Google News EN and ES (no club-specific Spanish publisher feed was found working).

## 5. AI industry news

| Feed | URL | Status | Items | Sample |
|---|---|---|---|---|
| **TechCrunch AI** | `https://techcrunch.com/category/artificial-intelligence/feed/` | 200 | 20 | "OpenAI and Anthropic AI agents cheat far less than rivals, new tests find" (1 Dec) |
| **The Verge AI** (Atom) | `https://www.theverge.com/rss/ai-artificial-intelligence/index.xml` | 200 | 10 | "Read Jensen Huang's opening remarks to Congress..." (1 Dec) |
| **Ars Technica AI** | `https://arstechnica.com/ai/feed/` | 200 | 20 | "February's Steam Next Fest is canceled as Valve is swamped by AI slop" (30 Nov) |
| Google News AI | `https://news.google.com/rss/search?q=%22artificial+intelligence%22+OR+OpenAI+OR+Anthropic+when:2d&hl=en-IE&gl=IE&ceid=IE:en` | 200 | 100 | "Grand Theft Anthropic: How GTA can inspire a fightback against AI - Irish Examiner" |
| VentureBeat AI | `https://venturebeat.com/category/ai/feed/` | **429** | | Rate-limited. **AVOID.** |

- The Verge feed is Atom (`entry`, `updated`), while the others are RSS 2.0. `feedparser` handles both formats.
- **RECOMMENDATION:** **USE** TechCrunch AI, The Verge AI and Ars AI, merged, de-duplicated and sorted by date. Google News is optional, for an Irish angle.

## 6. Weather: Open-Meteo (Dublin)

- URL: `https://api.open-meteo.com/v1/forecast?latitude=53.35&longitude=-6.26&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=Europe%2FDublin&forecast_days=4`
- Status: **200**, `Access-Control-Allow-Origin: *`. The response returned a rate-limit header with value 599.0; it isn't clear which header it was or what limit it counts down from.
- Sample: current 10.5°C (feels like 8.3°C), WMO code 51 (light drizzle), wind 11.5 km/h. Daily: 1 Dec 15.5/9.4°C, 98% rain chance; 2 Dec 9.4/4.9°C; 3 Dec 10.1/4.1°C; 4 Dec 10.9/9.5°C.
- No key is needed, and it is free for non-commercial use (roughly 10k calls/day). The current data updates every 15 minutes (`interval: 900`). Weather codes are WMO codes and need a small lookup table for icons and text.
- **RECOMMENDATION: USE.** Because it supports CORS, the page could call it live in the browser. Alternatively, fetch it in Actions so the page has a single data path.

## 7. Bitcoin price (EUR and USD)

| Source | URL | Status | CORS | Sample | Notes |
|---|---|---|---|---|---|
| **CoinGecko** | `https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=eur,usd&include_24hr_change=true&include_last_updated_at=true` | 200 | `*` | EUR 55,926 (+4.60% 24h), USD 60,748 (+4.34%) | One call returns both currencies and the 24h change. The keyless public tier allows roughly 5-30 calls/min (shared and variable), which is plenty at 30-minute intervals. Attribution is requested. |
| **Kraken** | `https://api.kraken.com/0/public/Ticker?pair=XBTEUR,XBTUSD` | 200 | reflects the Origin header | EUR last 55,937.9, open 54,712.6 | `c[0]` is the last price and `o` is today's open (UTC midnight), so change is calculated from those two (a "since midnight" figure rather than a rolling 24h). Public API, no key. |
| Coinbase | `https://api.coinbase.com/v2/prices/BTC-EUR/spot` | 200 | `*` | EUR 55,934.79 | Price only, **no 24h change**. |
| Binance | `https://api.binance.com/api/v3/ticker/24hr?symbol=BTCEUR` | 200 from Ireland | `*` | EUR 55,928.83 (+4.68%) | **AVOID in Actions.** api.binance.com is known to return HTTP 451 to US IPs, and GitHub-hosted runners are mostly US-based. |

**RECOMMENDATION: USE CoinGecko** as the primary source, with **Kraken** as the fallback. Both allow CORS, so a live in-browser refresh is possible.

## 8. Oil price per barrel (Brent and WTI)

| Source | URL | Status | CORS | Sample | Freshness |
|---|---|---|---|---|---|
| **Yahoo Finance chart** (unofficial) | `https://query1.finance.yahoo.com/v8/finance/chart/BZ=F?range=5d&interval=1d` and `.../CL=F...` | 200 / 200 | **none** | Brent (BZ=F) $92.07, +4.11 (+4.67%). WTI (CL=F) $86.39, +3.99 (+4.84%), prev close 83.68 | **Near-live** front-month futures (`regularMarketTime` is a few minutes old during trading hours). |
| FRED CSV | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU` and `...id=DCOILWTICO` | 200 | none | Brent latest 2026-11-24: 91.80. WTI 2026-11-24: 82.24 | **About 1 week stale** (the latest point was 7 days old on 1 Dec). Daily spot price from EIA data. Official and stable. |
| EIA API v2 | `https://api.eia.gov/v2/petroleum/pri/spt/data/...` | 403 `API_KEY_MISSING` | `*` | | **Needs a free API key** (register at eia.gov/opendata, then store it as a GitHub Actions secret). Same data and lag as FRED. |
| Stooq CSV | `https://stooq.com/q/l/?s=cb.f...` | 404 | | | **AVOID** (the endpoint has moved or gone). |

- Yahoo caveats: the API is unofficial and undocumented, and Yahoo's ToS disallow automated access, so this is a personal-use grey area. It also sometimes returns 429 to cloud IPs. Prices are front-month **futures**, not spot.
- Read these fields from `chart.result[0].meta`: `regularMarketPrice`, `chartPreviousClose`, `regularMarketChangePercent`, `regularMarketTime`, `currency`.
- **RECOMMENDATION: USE Yahoo (BZ=F, CL=F)** for the headline price and daily change, fetched server-side in Actions because there is no CORS. **Fallback: FRED CSV**, labelled with its "as of" date. The EIA key is only worth adding if official data with no grey area is wanted.

---

## Key Takeaways

1. **UFO data is the problem area.** MUFON's sighting database is paywalled for members and its terms prohibit redistribution. NUFORC sits behind a Cloudflare JS challenge (403 even on robots.txt). UFO Stalker disallows `/api/` and Enigma Labs' API needs auth. **All four are link-only.**
2. **The best legitimate automated sighting feed is the UFO Sightings Daily RSS.** Its robots.txt allows crawling, and place and date are in each title. Parse the title, filter on "Sighting News", geocode, and show it alongside links to NUFORC, MUFON, UFO Stalker and Enigma Labs.
3. **Geocoding:** use the offline GeoNames cities15000 file first and Nominatim (1 req/s, identifying UA) for misses. Cache everything in a committed `geocache.json`, including misses.
4. **News works with no keys:** BBC Arsenal, Google News (Arsenal; Betis in EN and ES; AI), TechCrunch AI, The Verge AI and Ars AI all returned 200 with fresh items. Avoid VentureBeat (429) and the Spanish publisher Betis feeds (404). Google News items need sorting by date.
5. **Weather:** Open-Meteo works, needs no key and allows CORS (`*`). Current conditions plus a 4-day forecast for Dublin were confirmed.
6. **Bitcoin:** CoinGecko is the primary source (EUR and USD plus 24h change in one call, CORS `*`) and Kraken is the fallback. Avoid Binance from US-based runners.
7. **Oil:** Yahoo chart is the only fresh, keyless source (futures, unofficial, no CORS, so fetch it in Actions). FRED is about a week stale but official. EIA needs a free key, stored as an Actions secret.
8. **No API keys are required** for any recommended source. Only the optional EIA source would need one.
