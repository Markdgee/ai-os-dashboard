#!/usr/bin/env python3
"""AI OS Dashboard data updater.

Fetches every dashboard source, writes data/*.json and data/status.json.
Each section is isolated: a failing source keeps its previous data and is
flagged in status.json. Run from the repo root:  python scripts/fetch.py

Test hooks (env):
  AIOSD_FAIL=betis,coingecko   comma list. A section name forces that section
                               to fail; a source tag (see SOURCE_TAGS) points
                               that source's URLs at http://127.0.0.1:9 so the
                               real HTTP request fails.
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import requests

# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------
UA = "ai-os-dashboard/1.0 (+https://github.com/Markdgee/ai-os-dashboard)"
TIMEOUT = 20
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / ".cache"
DUBLIN = ZoneInfo("Europe/Dublin")
SCHEMA = 1

GNEWS_IE = "https://news.google.com/rss/search?q={q}&hl=en-IE&gl=IE&ceid=IE:en"
GNEWS_ES = "https://news.google.com/rss/search?q={q}&hl=es&gl=ES&ceid=ES:es"

URLS = {
    "coingecko": "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=eur,usd"
                 "&include_24hr_change=true&include_last_updated_at=true",
    "kraken": "https://api.kraken.com/0/public/Ticker?pair=XBTEUR,XBTUSD",
    "yahoo": "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=1d",
    "fred": "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}",
    "open_meteo": "https://api.open-meteo.com/v1/forecast?latitude=53.35&longitude=-6.26"
                  "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation"
                  "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                  "&timezone=Europe%2FDublin&forecast_days=4",
    "ufo": "https://www.ufosightingsdaily.com/feeds/posts/default?alt=rss",
    "nominatim": "https://nominatim.openstreetmap.org/search",
    "geonames": "https://download.geonames.org/export/dump/{name}",
}

# Feeds in priority order: (label, url template, lang, is_google_news)
FEEDS = {
    "arsenal": {
        "label": "Arsenal",
        "feeds": [
            ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/teams/arsenal/rss.xml", "en", False, "bbc"),
            ("Google News", GNEWS_IE.format(q="Arsenal+FC{when}"), "en", True, "gnews"),
        ],
    },
    "betis": {
        "label": "Real Betis",
        "feeds": [
            ("Google News", GNEWS_IE.format(q="%22Real+Betis%22{when}"), "en", True, "gnews-en"),
            ("Google News", GNEWS_ES.format(q="%22Real+Betis%22{when}"), "es", True, "gnews-es"),
        ],
    },
    "ai_news": {
        "label": "AI news",
        "feeds": [
            ("TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/", "en", False, "techcrunch"),
            ("The Verge", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "en", False, "verge"),
            ("Ars Technica", "https://arstechnica.com/ai/feed/", "en", False, "ars"),
        ],
    },
}
WHEN = "+when:2d"

LIMITS = {"arsenal": 25, "betis": 25, "ai_news": 30}
HEADLINE_MAX_AGE_DAYS = 14
MIN_TEAM_ITEMS = 5
UFO_KEEP_DAYS = 180
UFO_CAP = 300
NOMINATIM_MAX_CALLS = 10
NOMINATIM_GAP_S = 1.1
GEOCACHE_MISS_RETRY_DAYS = 30
BARE_NAME_MIN_POP = 100_000  # bare place names (no region/country) need a big city

# Host -> tag, for AIOSD_FAIL source simulation.
SOURCE_TAGS = {
    "coingecko": "api.coingecko.com",
    "kraken": "api.kraken.com",
    "yahoo": "query1.finance.yahoo.com",
    "fred": "fred.stlouisfed.org",
    "open-meteo": "api.open-meteo.com",
    "ufosightingsdaily": "www.ufosightingsdaily.com",
    "bbc": "feeds.bbci.co.uk",
    "gnews": "news.google.com",
    "techcrunch": "techcrunch.com",
    "verge": "www.theverge.com",
    "ars": "arstechnica.com",
    "nominatim": "nominatim.openstreetmap.org",
    "geonames": "download.geonames.org",
}
FAIL_URL = "http://127.0.0.1:9/"


def fail_tokens() -> set[str]:
    return {t.strip().lower() for t in os.environ.get("AIOSD_FAIL", "").split(",") if t.strip()}


# --------------------------------------------------------------------------
# io helpers
# --------------------------------------------------------------------------
def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def load_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _canonical(obj, volatile) -> str:
    if isinstance(obj, dict):
        obj = {k: v for k, v in obj.items() if k not in volatile}
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1)


def write_json_if_changed(path: Path, obj, volatile=("generated_at",)) -> bool:
    """Write obj only if it differs from the file ignoring volatile keys."""
    old = load_json(path, None)
    if old is not None and _canonical(old, volatile) == _canonical(obj, volatile):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    os.replace(tmp, path)
    return True


class FetchError(Exception):
    pass


def _maybe_fail_url(url: str) -> str:
    tokens = fail_tokens()
    if tokens:
        host = urlsplit(url).hostname or ""
        for tag, h in SOURCE_TAGS.items():
            if tag in tokens and host == h:
                return FAIL_URL
    return url


def http_get(url: str, *, params=None, headers=None, timeout=TIMEOUT) -> requests.Response:
    """GET with UA + timeout; one retry after 3s on 5xx/timeout/connection error; none on 4xx."""
    host = urlsplit(url).hostname
    url = _maybe_fail_url(url)
    hdrs = {"User-Agent": UA}
    if headers:
        hdrs.update(headers)
    last = None
    for attempt in range(2):
        try:
            r = requests.get(url, params=params, headers=hdrs, timeout=timeout)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = f"{type(exc).__name__}"
            if attempt == 0:
                time.sleep(3)
                continue
            raise FetchError(f"{host}: {last}") from None
        if r.status_code >= 500 and attempt == 0:
            last = f"HTTP {r.status_code}"
            time.sleep(3)
            continue
        if r.status_code != 200:
            raise FetchError(f"{host}: HTTP {r.status_code}")
        return r
    raise FetchError(f"{host}: {last}")


def fetch_feed(url: str) -> list:
    r = http_get(url)
    parsed = feedparser.parse(r.content)
    if parsed.bozo and not parsed.entries:
        raise FetchError(f"{urlsplit(url).hostname}: unparseable feed")
    return list(parsed.entries)


def short_err(msg: str) -> str:
    msg = re.sub(r"\s+", " ", str(msg)).strip()
    return msg[:200]


# --------------------------------------------------------------------------
# text helpers
# --------------------------------------------------------------------------
TAG_RE = re.compile(r"<[^>]*>")


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = s.replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


def clip(s: str, n: int) -> str:
    if len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def clean_summary(raw_html: str | None, max_len: int = 280) -> str:
    return clip(strip_html(raw_html), max_len)


def safe_url(u: str | None) -> str | None:
    if not u or not isinstance(u, str):
        return None
    u = u.strip()
    return u if re.match(r"^https?://", u, re.I) else None


def normalise_text(s: str | None) -> str:
    """NFKD, strip accents, lowercase, collapse whitespace, strip punctuation except hyphen."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"[^\w\s-]", " ", s)
    s = s.replace("_", " ")
    return re.sub(r"\s+", " ", s).strip()


def entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            try:
                return datetime.fromtimestamp(calendar.timegm(st), tz=timezone.utc)
            except (OverflowError, ValueError, TypeError):
                continue
    return None


# --------------------------------------------------------------------------
# markets
# --------------------------------------------------------------------------
def _num(x) -> float:
    v = float(x)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("non-finite number")
    return v


def coingecko_btc() -> dict:
    d = http_get(URLS["coingecko"]).json()["bitcoin"]
    as_of = datetime.fromtimestamp(int(d["last_updated_at"]), tz=timezone.utc)
    out = {"source": "coingecko", "as_of": iso(as_of)}
    for cur in ("eur", "usd"):
        out[cur] = {"price": round(_num(d[cur]), 2),
                    "change_pct": round(_num(d[f"{cur}_24h_change"]), 2),
                    "change_basis": "24h"}
    return out


def kraken_btc() -> dict:
    j = http_get(URLS["kraken"]).json()
    if j.get("error"):
        raise FetchError("kraken: " + ";".join(j["error"]))
    res = j["result"]
    out = {"source": "kraken", "as_of": iso(now_utc())}
    for cur, key in (("eur", "EUR"), ("usd", "USD")):
        k = next(k for k in res if k.endswith(key))
        last = _num(res[k]["c"][0])
        opn = _num(res[k]["o"])
        out[cur] = {"price": round(last, 2),
                    "change_pct": round((last - opn) / opn * 100, 2) if opn else None,
                    "change_basis": "since_00_utc"}
    return out


def get_bitcoin() -> tuple[dict, str, str | None]:
    try:
        b = coingecko_btc()
        note = None
    except Exception as exc:  # noqa: BLE001
        note = f"coingecko failed ({short_err(exc)}), used Kraken"
        b = kraken_btc()
    for cur in ("eur", "usd"):
        if not b[cur]["price"] > 0:
            raise ValueError(f"bitcoin {cur} price not positive")
    return b, b["source"], note


def yahoo_chart(symbol: str) -> dict:
    j = http_get(URLS["yahoo"].format(symbol=symbol)).json()
    meta = j["chart"]["result"][0]["meta"]
    price = _num(meta["regularMarketPrice"])
    # With range=5d, chartPreviousClose is the close before the 5-day window, not
    # yesterday's close, so prefer Yahoo's own daily change fields when present.
    pct = meta.get("regularMarketChangePercent")
    if pct is not None:
        pct = _num(pct)
        if meta.get("fulldayChange") is not None:
            change = _num(meta["fulldayChange"])
        else:
            change = price - price / (1 + pct / 100)
    else:
        prev = meta.get("chartPreviousClose")
        change = price - _num(prev) if prev else None
        pct = (price - _num(prev)) / _num(prev) * 100 if prev else None
    change = round(change, 2) if change is not None else None
    pct = round(pct, 2) if pct is not None else None
    return {"source": "yahoo", "symbol": symbol, "price": round(price, 2),
            "currency": meta.get("currency") or "USD", "change": change, "change_pct": pct,
            "as_of": iso(datetime.fromtimestamp(int(meta["regularMarketTime"]), tz=timezone.utc)),
            "kind": "futures"}


def fred_csv(series: str) -> dict:
    r = http_get(URLS["fred"].format(series=series))
    rows = list(csv.reader(io.StringIO(r.text)))
    valid = []
    for row in rows[1:]:
        if len(row) >= 2 and row[1].strip() not in ("", "."):
            try:
                valid.append((row[0].strip(), _num(row[1])))
            except ValueError:
                continue
    if not valid:
        raise FetchError(f"fred {series}: no data")
    date, price = valid[-1]
    change = pct = None
    if len(valid) >= 2:
        prev = valid[-2][1]
        change = round(price - prev, 2)
        pct = round((price - prev) / prev * 100, 2) if prev else None
    as_of = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return {"source": "fred", "symbol": series, "price": round(price, 2), "currency": "USD",
            "change": change, "change_pct": pct, "as_of": iso(as_of), "kind": "spot_daily"}


OIL = {"brent": ("BZ=F", "DCOILBRENTEU"), "wti": ("CL=F", "DCOILWTICO")}


def get_oil() -> tuple[dict, str, str | None]:
    out, notes, used = {}, [], []
    for name, (sym, series) in OIL.items():
        try:
            out[name] = yahoo_chart(sym)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{name}: yahoo {short_err(exc)}, used FRED")
            out[name] = fred_csv(series)
        if not 5 <= out[name]["price"] <= 500:
            raise ValueError(f"{name} price out of range: {out[name]['price']}")
        if out[name]["source"] not in used:
            used.append(out[name]["source"])
    return out, "+".join(used), ("; ".join(notes) or None)


# --------------------------------------------------------------------------
# weather
# --------------------------------------------------------------------------
def get_weather() -> tuple[dict, str, None]:
    j = http_get(URLS["open_meteo"]).json()
    c = j["current"]
    local = datetime.strptime(c["time"], "%Y-%m-%dT%H:%M").replace(tzinfo=DUBLIN)
    current = {"time": iso(local), "temp_c": _num(c["temperature_2m"]),
               "feels_c": _num(c["apparent_temperature"]), "code": int(c["weather_code"]),
               "wind_kmh": _num(c["wind_speed_10m"]), "precip_mm": _num(c["precipitation"])}
    d = j["daily"]
    daily = []
    for i, date in enumerate(d["time"]):
        pp = d["precipitation_probability_max"][i]
        daily.append({"date": date, "code": int(d["weather_code"][i]),
                      "max_c": _num(d["temperature_2m_max"][i]), "min_c": _num(d["temperature_2m_min"][i]),
                      "precip_prob": int(pp) if pp is not None else None})
    if len(daily) != 4:
        raise ValueError(f"weather: expected 4 daily rows, got {len(daily)}")
    return {"location": {"name": "Dublin", "lat": 53.35, "lon": -6.26},
            "current": current, "daily": daily}, "open-meteo", None


# --------------------------------------------------------------------------
# headlines
# --------------------------------------------------------------------------
def canonical_url(u: str) -> str:
    p = urlsplit(u)
    host = (p.hostname or "").lower()
    if p.port:
        host = f"{host}:{p.port}"
    query = p.query if host == "news.google.com" else ""
    path = p.path.rstrip("/")
    return urlunsplit((p.scheme.lower(), host, path, query, ""))


def title_key(t: str) -> str:
    return normalise_text(t).replace("-", " ").strip()


def title_words(t: str) -> set[str]:
    return {w for w in title_key(t).split() if len(w) >= 3}


def normalise_entry(entry, feed_label: str, lang: str = "en", google: bool = False, prio: int = 0) -> dict | None:
    title = strip_html(entry.get("title"))
    source = feed_label
    if google and " - " in title:
        title, src = title.rsplit(" - ", 1)
        title, src = title.strip(), src.strip()
        if src:
            source = src
    title = clip(title, 200)
    url = safe_url(entry.get("link"))
    if not title or not url:
        return None
    return {"title": title, "url": url, "source": source,
            "published": iso(entry_time(entry)), "lang": lang, "_prio": prio}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def dedupe(items: list[dict]) -> list[dict]:
    """Items must be pre-ordered by source priority; first wins."""
    out, urls, keys, kept_words = [], set(), set(), []
    for it in items:
        cu = canonical_url(it["url"])
        tk = title_key(it["title"])
        if cu in urls or tk in keys:
            continue
        words = title_words(it["title"])
        pub = parse_iso(it.get("published"))
        dup = False
        for w, p in kept_words:
            if pub and p and abs((pub - p).total_seconds()) <= 48 * 3600 and _jaccard(words, w) >= 0.8:
                dup = True
                break
        if dup:
            continue
        urls.add(cu)
        keys.add(tk)
        kept_words.append((words, pub))
        out.append(it)
    return out


def sort_and_limit(items: list[dict], keep: int, max_age_days: int = HEADLINE_MAX_AGE_DAYS,
                   now: datetime | None = None) -> list[dict]:
    now = now or now_utc()
    cutoff = now - timedelta(days=max_age_days)
    kept = [it for it in items if not (parse_iso(it.get("published")) and parse_iso(it["published"]) < cutoff)]

    def key(it):
        p = parse_iso(it.get("published"))
        return (0 if p else 1, -(p.timestamp() if p else 0), it.get("_prio", 0))

    kept.sort(key=key)
    return kept[:keep]


def _collect(feeds, when: str) -> tuple[list[dict], list[str], list[str]]:
    items, used, errs = [], [], []
    for prio, (label, url, lang, google, tag) in enumerate(feeds):
        try:
            entries = fetch_feed(url.format(when=when))
        except Exception as exc:  # noqa: BLE001
            errs.append(f"{tag}: {short_err(exc)}")
            continue
        n = 0
        for e in entries:
            it = normalise_entry(e, label, lang, google, prio)
            if it:
                items.append(it)
                n += 1
        if n:
            base = tag.split("-")[0]
            if base not in used:
                used.append(base)
    return items, used, errs


def _finish(items: list[dict], keep: int) -> list[dict]:
    items = sorted(items, key=lambda it: it["_prio"])  # stable: priority order for dedupe
    items = sort_and_limit(dedupe(items), keep)
    for it in items:
        it.pop("_prio", None)
    return items


def get_headlines(key: str) -> tuple[dict, str, str | None]:
    cfg = FEEDS[key]
    items, used, errs = _collect(cfg["feeds"], WHEN)
    result = _finish(items, LIMITS[key])
    if key in ("arsenal", "betis") and len(result) < MIN_TEAM_ITEMS:
        items2, used2, errs2 = _collect(cfg["feeds"], "")
        result2 = _finish(items2, LIMITS[key])
        if len(result2) > len(result):
            result, used, errs = result2, used2, errs2
    if not result:
        raise FetchError("; ".join(errs) or "no items")
    return {"label": cfg["label"], "items": result}, "+".join(used), ("; ".join(errs) or None)


# --------------------------------------------------------------------------
# ufo: title parsing
# --------------------------------------------------------------------------
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
MON_RE = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)[a-z]*\.?"
SIGHTING_RE = re.compile(r"Sighting News\.?\s*$", re.I)
TRAILING_NOISE_RE = re.compile(r"[\s.!]*\bVIDEOS?\b[\s!.]*$", re.I)
SUFFIX_RE = re.compile(r"[\s,.!]*(?:(?:UFO|UAP)\s+)*Sighting News\.?\s*$", re.I)
DATE_MDY_RE = re.compile(MON_RE + r"\s+(\d{1,2}),?\s+(\d{4})\s*$", re.I)
DATE_DMY_RE = re.compile(r"(\d{1,2})\s+" + MON_RE + r"\s+(\d{4})\s*$", re.I)
PLACE_KW_RE = re.compile(r"\b(?:Over|In|Near|Above|At)\b\s+", re.I)
PLACE_OK_LOWER = {"de", "del", "la", "las", "los", "of", "the", "on", "upon", "sur", "le", "am", "and", "y"}

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia",
}
US_STATE_BY_NAME = {normalise_text(v): k for k, v in US_STATES.items()}
# Small built-in country alias table (GeoNames countryInfo extends it at runtime).
COUNTRY_ALIASES = {
    "usa": "US", "us": "US", "u s a": "US", "united states": "US", "united states of america": "US",
    "america": "US", "uk": "GB", "u k": "GB", "united kingdom": "GB", "england": "GB", "scotland": "GB",
    "wales": "GB", "northern ireland": "GB", "great britain": "GB", "britain": "GB",
    "ireland": "IE", "canada": "CA", "mexico": "MX", "australia": "AU", "netherlands": "NL",
    "holland": "NL", "germany": "DE", "france": "FR", "spain": "ES", "italy": "IT", "brazil": "BR",
    "argentina": "AR", "chile": "CL", "peru": "PE", "colombia": "CO", "slovakia": "SK", "poland": "PL",
    "russia": "RU", "ukraine": "UA", "china": "CN", "japan": "JP", "india": "IN", "turkey": "TR",
    "new zealand": "NZ", "south africa": "ZA", "portugal": "PT", "belgium": "BE", "sweden": "SE",
    "norway": "NO", "finland": "FI", "denmark": "DK", "romania": "RO", "greece": "GR",
    "antarctica": "AQ", "puerto rico": "PR", "philippines": "PH", "indonesia": "ID", "israel": "IL",
}


def country_code(text: str | None, extra: dict | None = None) -> str | None:
    n = normalise_text(text)
    if not n:
        return None
    if extra and n in extra:
        return extra[n]
    return COUNTRY_ALIASES.get(n)


def us_state_code(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip()
    if len(t) == 2 and t.upper() in US_STATES:
        return t.upper()
    return US_STATE_BY_NAME.get(normalise_text(t))


def _clean_place_part(part: str) -> tuple[str | None, bool]:
    """Clean one comma-separated place part.

    Returns (text_or_None, stop). A part is cut at the first lowercase word that is
    not a place connector ("England before Shooting..." -> "England"), after which
    parsing stops. Parts with digits or more than 4 words are not place names.
    """
    p = part.strip(" .!?:;\"'")
    if not p or re.search(r"\d", p):
        return None, True
    words, stop = [], False
    for w in p.split():
        if w[0].islower() and w.lower() not in PLACE_OK_LOWER:
            stop = True
            break
        words.append(w)
    while words and words[-1].lower() in PLACE_OK_LOWER:
        words.pop()
    if not words or len(words) > 4:
        return None, True
    return " ".join(words).strip(" .!?:;\"'"), stop


def parse_place(text: str) -> dict | None:
    parts = []
    for raw in text.split(","):
        c, stop = _clean_place_part(raw)
        if c:
            parts.append(c)
        if stop or c is None:
            break
    if not parts:
        return None
    parts = parts[:3]
    city = region = country = None
    if len(parts) == 1:
        p = parts[0]
        if us_state_code(p) and not country_code(p):
            region, country = p, "US"
        elif country_code(p):
            country = country_code(p)
        else:
            city = p
    elif len(parts) == 2:
        first, second = parts
        if country_code(second) == "US" and us_state_code(first):
            region, country = first, "US"          # "Utah, USA"
        elif us_state_code(second) and not country_code(second):
            city, region, country = first, second, "US"
        elif country_code(second):
            city, country = first, country_code(second)
        else:
            city, region = first, second
    else:
        a, b, c = parts
        if us_state_code(c) and not country_code(c):
            city, region, country = b, c, "US"     # "<landmark>, <city>, <state>"
        else:
            city, region = a, b
            country = country_code(c) or c
    return {"text": ", ".join(parts), "city": city, "region": region, "country": country}


def parse_ufo_title(title: str) -> dict | None:
    """Parse a UFO Sightings Daily title. Returns None if not a sighting post."""
    if not title:
        return None
    t = re.sub(r"\s+", " ", strip_html(title)).strip()
    t = TRAILING_NOISE_RE.sub("", t)
    if not SIGHTING_RE.search(t):
        return None
    body = SUFFIX_RE.sub("", t).strip()
    sighting_date = None
    m = DATE_MDY_RE.search(body)
    if m:
        mon, day, year = MONTHS[m.group(1).lower()[:3]], int(m.group(2)), int(m.group(3))
    else:
        m = DATE_DMY_RE.search(body)
        if m:
            day, mon, year = int(m.group(1)), MONTHS[m.group(2).lower()[:3]], int(m.group(3))
    if m:
        try:
            sighting_date = datetime(year, mon, day).strftime("%Y-%m-%d")
        except ValueError:
            sighting_date = None
        body = body[: m.start()]
    body = body.strip(" ,")
    display = body.rstrip(" ,")
    place = None
    kws = list(PLACE_KW_RE.finditer(body))
    if kws:
        place = parse_place(body[kws[-1].end():])
    return {"display_title": display, "place": place, "sighting_date": sighting_date}


# --------------------------------------------------------------------------
# ufo: geocoding
# --------------------------------------------------------------------------
GEONAMES_FILES = ("cities15000.zip", "admin1CodesASCII.txt", "countryInfo.txt")


def ensure_geonames(cache_dir: Path) -> bool:
    """Download GeoNames files if missing. Returns True if all are present."""
    gdir = cache_dir / "geonames"
    gdir.mkdir(parents=True, exist_ok=True)
    for name in GEONAMES_FILES:
        dest = gdir / name
        if dest.exists() and dest.stat().st_size > 0:
            continue
        try:
            r = http_get(URLS["geonames"].format(name=name), timeout=60)
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(r.content)
            os.replace(tmp, dest)
        except Exception as exc:  # noqa: BLE001
            print(f"  geonames: download of {name} failed: {short_err(exc)}")
            return False
    return True


class GeoIndex:
    def __init__(self):
        self.primary: dict[str, list] = {}
        self.alternate: dict[str, list] = {}
        self.admin1_by_name: dict[str, list[tuple[str, str]]] = {}
        self.countries: dict[str, str] = {}

    def add_city(self, names: list[str], alts: list[str], rec: tuple):
        seen = set()
        for n in names:
            k = normalise_text(n)
            if k and k not in seen:
                seen.add(k)
                self.primary.setdefault(k, []).append(rec)
        for n in alts:
            k = normalise_text(n)
            if k and k not in seen and len(k) > 2:
                seen.add(k)
                self.alternate.setdefault(k, []).append(rec)


def load_geonames(cache_dir: Path) -> GeoIndex | None:
    gdir = cache_dir / "geonames"
    try:
        idx = GeoIndex()
        with open(gdir / "countryInfo.txt", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#"):
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) > 4:
                    idx.countries[normalise_text(cols[4])] = cols[0]
        with open(gdir / "admin1CodesASCII.txt", encoding="utf-8") as fh:
            for line in fh:
                cols = line.rstrip("\n").split("\t")
                if len(cols) >= 3 and "." in cols[0]:
                    cc, code = cols[0].split(".", 1)
                    for n in {cols[1], cols[2]}:
                        idx.admin1_by_name.setdefault(normalise_text(n), []).append((cc, code))
        with zipfile.ZipFile(gdir / "cities15000.zip") as zf:
            with zf.open("cities15000.txt") as raw:
                for line in io.TextIOWrapper(raw, encoding="utf-8"):
                    c = line.rstrip("\n").split("\t")
                    if len(c) < 15:
                        continue
                    try:
                        pop = int(c[14] or 0)
                        rec = (float(c[4]), float(c[5]), c[8], c[10], pop)
                    except ValueError:
                        continue
                    alts = c[3].split(",") if c[3] else []
                    idx.add_city([c[1], c[2]], alts, rec)
        return idx
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        print(f"  geonames: load failed: {short_err(exc)}")
        return None


def cache_key(place: dict) -> str:
    country = place.get("country") or ""
    return "|".join([normalise_text(place.get("city")), normalise_text(place.get("region")),
                     country.lower() if len(country) == 2 and country.isupper() else normalise_text(country)])


def geonames_lookup(place: dict, index: GeoIndex | None) -> tuple[float, float] | None:
    if index is None or not place.get("city"):
        return None
    name = normalise_text(place["city"])
    cands = index.primary.get(name) or index.alternate.get(name) or []
    if not cands:
        return None
    cc = place.get("country")
    if cc and not (len(cc) == 2 and cc.isupper()):
        cc = country_code(cc, index.countries)
    region = place.get("region")
    admin = None  # (cc, admin1)
    region_cc = None
    if region:
        st = us_state_code(region)
        if st:
            admin = ("US", st)
        else:
            opts = index.admin1_by_name.get(normalise_text(region), [])
            if cc:
                opts = [o for o in opts if o[0] == cc] or opts
            if opts:
                admin = opts[0]
            else:
                region_cc = country_code(region, index.countries)
    want_cc = cc or (admin[0] if admin else None) or region_cc
    if want_cc:
        cands = [c for c in cands if c[2] == want_cc]
        if not cands:
            return None
    if not (cc or region):
        # Bare name: only accept a well-known primary-name match (pop >= 100k).
        cands = [c for c in (index.primary.get(name) or []) if c[4] >= BARE_NAME_MIN_POP]
        if not cands:
            return None
    if admin:
        cands.sort(key=lambda c: (c[2] == admin[0] and c[3] == admin[1], c[4]), reverse=True)
    else:
        cands.sort(key=lambda c: c[4], reverse=True)
    return cands[0][0], cands[0][1]


def nominatim_lookup(place: dict) -> tuple[float, float] | None:
    params = {"format": "json", "limit": "1", "city": place["city"]}
    if place.get("region"):
        params["state"] = place["region"]
    if place.get("country"):
        params["country"] = place["country"]
    j = http_get(URLS["nominatim"], params=params).json()
    if not j:
        return None
    return round(float(j[0]["lat"]), 4), round(float(j[0]["lon"]), 4)


class GeoBudget:
    def __init__(self, max_calls=NOMINATIM_MAX_CALLS, gap=NOMINATIM_GAP_S, sleep=time.sleep,
                 lookup=None):
        self.max_calls, self.gap, self.sleep = max_calls, gap, sleep
        self.calls = 0
        self.lookup = lookup or nominatim_lookup


def geocode(place: dict | None, cache: dict, index: GeoIndex | None, budget: GeoBudget,
            now: datetime | None = None) -> tuple[float | None, float | None, str | None]:
    """Returns (lat, lon, src). Mutates cache['entries']."""
    if not place or not place.get("city"):
        return None, None, None
    now = now or now_utc()
    entries = cache.setdefault("entries", {})
    key = cache_key(place)
    hit = entries.get(key)
    if hit:
        if hit.get("src") != "miss":
            return hit["lat"], hit["lon"], hit["src"]
        ts = parse_iso(hit.get("ts"))
        if ts and now - ts < timedelta(days=GEOCACHE_MISS_RETRY_DAYS):
            return None, None, None
    g = geonames_lookup(place, index)
    bare = not place.get("region") and not place.get("country")
    if g:
        lat, lon = round(g[0], 4), round(g[1], 4)
        entries[key] = {"lat": lat, "lon": lon, "src": "geonames", "ts": iso(now)}
        return lat, lon, "geonames"
    if bare:
        # A lone name with no region/country ("Airport", "Earths Sun") is too
        # ambiguous for Nominatim's free matching: cache as a miss.
        entries[key] = {"lat": None, "lon": None, "src": "miss", "ts": iso(now)}
        return None, None, None
    if budget.calls >= budget.max_calls:
        return None, None, None
    budget.sleep(budget.gap)
    budget.calls += 1
    try:
        res = budget.lookup(place)
    except Exception as exc:  # noqa: BLE001  network error: leave unresolved, retry next run
        print(f"  nominatim: {short_err(exc)}")
        return None, None, None
    if res:
        entries[key] = {"lat": res[0], "lon": res[1], "src": "nominatim", "ts": iso(now)}
        return res[0], res[1], "nominatim"
    entries[key] = {"lat": None, "lon": None, "src": "miss", "ts": iso(now)}
    return None, None, None


# --------------------------------------------------------------------------
# ufo: section
# --------------------------------------------------------------------------
def post_id(url: str) -> str:
    p = urlsplit(url)
    canon = urlunsplit((p.scheme.lower(), (p.hostname or "").lower(), p.path, "", ""))
    return hashlib.sha1(canon.encode("utf-8")).hexdigest()[:12]


def ufo_filter_date(item: dict) -> datetime | None:
    if item.get("sighting_date"):
        try:
            return datetime.strptime(item["sighting_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return parse_iso(item.get("published")) or parse_iso(item.get("first_seen"))


def merge_ufo(previous: list[dict], new: list[dict], now: datetime) -> list[dict]:
    by_id = {it["id"]: it for it in previous if isinstance(it, dict) and it.get("id")}
    for it in new:
        old = by_id.get(it["id"])
        if old and old.get("first_seen"):
            it["first_seen"] = old["first_seen"]
        by_id[it["id"]] = it
    cutoff = now - timedelta(days=UFO_KEEP_DAYS)
    kept = [it for it in by_id.values() if (ufo_filter_date(it) or now) >= cutoff]
    kept.sort(key=lambda it: ((ufo_filter_date(it) or now).timestamp(), it.get("published") or "", it["id"]),
              reverse=True)
    return kept[:UFO_CAP]


def get_ufo(previous_ufo: dict, geocache: dict, index_loader=None, budget: GeoBudget | None = None,
            now: datetime | None = None, entries=None):
    now = now or now_utc()
    if entries is None:
        entries = fetch_feed(URLS["ufo"])
    new = []
    for e in entries:
        url = safe_url(e.get("link"))
        raw_title = strip_html(e.get("title"))
        parsed = parse_ufo_title(raw_title)
        if not parsed or not url:
            continue
        new.append({"id": post_id(url), "title": parsed["display_title"] or raw_title,
                    "raw_title": raw_title, "url": url, "published": iso(entry_time(e)),
                    "sighting_date": parsed["sighting_date"], "place": parsed["place"],
                    "summary": clean_summary(e.get("summary") or e.get("description")),
                    "first_seen": iso(now)})
    if not new:
        raise FetchError("ufo: zero parsed sightings in feed")
    items = merge_ufo(previous_ufo.get("sightings", []) if isinstance(previous_ufo, dict) else [], new, now)

    budget = budget or GeoBudget()
    index = None
    need = any(it.get("place") and it["place"].get("city") for it in items)
    if need:
        index = (index_loader or _default_index_loader)()
    mapped = unmapped = 0
    for it in items:
        lat, lon, src = geocode(it.get("place"), geocache, index, budget, now)
        it["lat"], it["lon"], it["geo_src"] = lat, lon, src
        if lat is None:
            unmapped += 1
        else:
            mapped += 1
    ufo = {"source": {"name": "UFO Sightings Daily", "url": "https://www.ufosightingsdaily.com/", "kind": "blog"},
           "sightings": items}
    stats = {"mapped": mapped, "unmapped": unmapped, "nominatim_calls": budget.calls}
    return ufo, geocache, stats


_INDEX_CACHE: list = []


def _default_index_loader():
    if not _INDEX_CACHE:
        idx = load_geonames(CACHE_DIR) if ensure_geonames(CACHE_DIR) else None
        _INDEX_CACHE.append(idx)
    return _INDEX_CACHE[0]


# --------------------------------------------------------------------------
# orchestration
# --------------------------------------------------------------------------
def run_section(name: str, fn):
    """Returns (payload or None, source_used, note_or_error, ok)."""
    try:
        if name in fail_tokens():
            raise RuntimeError("simulated failure (AIOSD_FAIL)")
        payload, used, note = fn()
        return payload, used, note, True
    except Exception as exc:  # noqa: BLE001
        return None, None, short_err(f"{type(exc).__name__}: {exc}"), False


def main() -> int:
    now = now_utc()
    stamp = iso(now)
    d = DATA_DIR
    d.mkdir(parents=True, exist_ok=True)
    prev_status = load_json(d / "status.json", {})
    prev_sections = prev_status.get("sections", {}) if isinstance(prev_status, dict) else {}
    markets = load_json(d / "markets.json", {})
    football = load_json(d / "football.json", {})
    prev_ufo = load_json(d / "ufo.json", {})
    geocache = load_json(d / "geocache.json", {"schema": SCHEMA, "entries": {}})
    if not isinstance(geocache, dict) or not isinstance(geocache.get("entries"), dict):
        geocache = {"schema": SCHEMA, "entries": {}}

    results: dict[str, tuple] = {}
    ufo_stats = None

    def ufo_fn():
        nonlocal ufo_stats
        ufo, gc, stats = get_ufo(prev_ufo, json.loads(json.dumps(geocache)), now=now)
        ufo_stats = stats
        return (ufo, gc), "ufosightingsdaily", None

    sections = [
        ("bitcoin", get_bitcoin),
        ("oil", get_oil),
        ("weather", get_weather),
        ("ufo", ufo_fn),
        ("arsenal", lambda: get_headlines("arsenal")),
        ("betis", lambda: get_headlines("betis")),
        ("ai_news", lambda: get_headlines("ai_news")),
    ]
    for name, fn in sections:
        t0 = time.time()
        results[name] = run_section(name, fn)
        payload, used, note, ok = results[name]
        print(f"{name:8s} {'OK  ' if ok else 'FAIL'} {time.time() - t0:5.1f}s  "
              f"{used or '-'}{'  | ' + note if note else ''}")

    changed = False
    # markets.json: bitcoin + oil subtrees
    if not isinstance(markets, dict):
        markets = {}
    m_upd = False
    for name in ("bitcoin", "oil"):
        if results[name][3]:
            markets[name] = results[name][0]
            m_upd = True
    if m_upd:
        markets.update({"schema": SCHEMA, "generated_at": stamp})
        changed |= write_json_if_changed(d / "markets.json", markets)

    if results["weather"][3]:
        changed |= write_json_if_changed(d / "weather.json",
                                         {"schema": SCHEMA, "generated_at": stamp, **results["weather"][0]})

    if results["ufo"][3]:
        ufo, gc = results["ufo"][0]
        changed |= write_json_if_changed(d / "ufo.json", {"schema": SCHEMA, "generated_at": stamp, **ufo})
        gc["schema"] = SCHEMA
        changed |= write_json_if_changed(d / "geocache.json", gc, volatile=())

    if not isinstance(football, dict):
        football = {}
    teams = football.get("teams") if isinstance(football.get("teams"), dict) else {}
    f_upd = False
    for name in ("arsenal", "betis"):
        if results[name][3]:
            teams[name] = results[name][0]
            f_upd = True
    if f_upd:
        changed |= write_json_if_changed(d / "football.json",
                                         {"schema": SCHEMA, "generated_at": stamp, "teams": teams})

    if results["ai_news"][3]:
        changed |= write_json_if_changed(d / "ai_news.json",
                                         {"schema": SCHEMA, "generated_at": stamp,
                                          "items": results["ai_news"][0]["items"]})

    # status.json
    sec_status, status_changed = {}, False
    for name, (payload, used, note, ok) in results.items():
        prev = prev_sections.get(name, {}) if isinstance(prev_sections.get(name), dict) else {}
        entry = {"ok": ok, "source_used": used if ok else None,
                 "last_success_at": stamp if ok else prev.get("last_success_at"),
                 "error": note}
        if name == "ufo":
            entry["geocode"] = ufo_stats if ok else prev.get("geocode")
        if prev.get("ok") != entry["ok"] or prev.get("error") != entry["error"]:
            status_changed = True
        sec_status[name] = entry
    run_url = None
    if os.environ.get("GITHUB_RUN_ID") and os.environ.get("GITHUB_REPOSITORY"):
        run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/"
                   f"{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    prev_run = parse_iso(prev_status.get("last_run_at")) if isinstance(prev_status, dict) else None
    heartbeat = prev_run is None or now - prev_run > timedelta(hours=6)
    if changed or status_changed or heartbeat:
        status = {"schema": SCHEMA, "last_run_at": stamp, "run_url": run_url, "sections": sec_status}
        write_json_if_changed(d / "status.json", status, volatile=())
        print(f"status.json written (data changed={changed}, status changed={status_changed}, "
              f"heartbeat={heartbeat})")
    else:
        print("no changes; status.json left as is")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"fatal: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
