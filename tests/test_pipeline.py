"""End-to-end main() tests against synthetic fixtures (no network).

Covers: failure isolation, CoinGecko->Kraken and Yahoo->FRED fallbacks, no diff on a
repeat run, UFO accumulation/pruning and status.json write rules.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch  # noqa: E402

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{l}</link><pubDate>{format_datetime(d)}</pubDate>"
        f"<description>{desc}</description></item>" for t, l, d, desc in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def h(n):
    return NOW - timedelta(hours=n)


FIXTURES = {
    "api.coingecko.com": {"bitcoin": {"eur": 55926.0, "eur_24h_change": 4.6, "usd": 60748.0,
                                      "usd_24h_change": 4.34, "last_updated_at": 1796150000}},
    "api.kraken.com": {"error": [], "result": {"XXBTZEUR": {"c": ["55900.0", "1"], "o": "55000.0"},
                                               "XXBTZUSD": {"c": ["60700.0", "1"], "o": "60000.0"}}},
    "query1.finance.yahoo.com": {"chart": {"result": [{"meta": {
        "regularMarketPrice": 92.07, "regularMarketChangePercent": 4.673, "fulldayChange": 4.11,
        "chartPreviousClose": 94.61, "regularMarketTime": 1796152829, "currency": "USD"}}]}},
    "fred.stlouisfed.org": "observation_date,X\n2026-11-21,91.20\n2026-11-24,91.80\n2026-11-25,.\n",
    "api.open-meteo.com": {
        "current": {"time": "2026-12-01T19:30", "temperature_2m": 10.5, "apparent_temperature": 8.3,
                    "weather_code": 51, "wind_speed_10m": 11.5, "precipitation": 0.2},
        "daily": {"time": ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"],
                  "weather_code": [61, 3, 2, 63], "temperature_2m_max": [15.5, 9.4, 10.1, 10.9],
                  "temperature_2m_min": [9.4, 4.9, 4.1, 9.5], "precipitation_probability_max": [98, 40, 20, 70]}},
    "www.ufosightingsdaily.com": rss([
        ("Bright White Orb Caught On Camera Over Rahway, New Jersey, "
         + (NOW - timedelta(days=3)).strftime("%b %-d, %Y") + ", UAP Sighting News. VIDEO!!!",
         "https://www.ufosightingsdaily.com/2026/11/orb.html", h(30), "&lt;p&gt;An orb.&lt;/p&gt;"),
        ("Lights Over Nowhereville, Utah, " + (NOW - timedelta(days=2)).strftime("%b %-d, %Y")
         + ", UAP Sighting News.", "https://www.ufosightingsdaily.com/2026/11/lights.html", h(20), "Lights"),
        ("Here is Proof Of Something!", "https://www.ufosightingsdaily.com/2026/11/proof.html", h(10), "x"),
    ]),
    "feeds.bbci.co.uk": rss([(f"BBC Arsenal story {i} about tactics number{i}", f"https://www.bbc.co.uk/sport/{i}",
                              h(i), "") for i in range(8)]),
    "news.google.com": rss([(f"Google story {i} on topic{i} - Outlet {i}", f"https://news.google.com/rss/articles/{i}",
                             h(i + 0.5), "") for i in range(8)]
                           + [("BBC Arsenal story 0 about tactics number0 - BBC", "https://news.google.com/rss/articles/dup",
                               h(0.2), "")]),
    "techcrunch.com": rss([(f"TC &lt;script&gt;alert(1)&lt;/script&gt; story about subject{i}", f"https://techcrunch.com/{i}/",
                            h(i), "") for i in range(5)]),
    "www.theverge.com": rss([(f"Verge story {i}", f"https://www.theverge.com/{i}", h(i + 0.3), "") for i in range(5)]),
    "arstechnica.com": rss([(f"Ars story {i}", f"https://arstechnica.com/{i}", h(100 * 24), "")
                            for i in range(2)] + [("Ars fresh", "https://arstechnica.com/fresh", h(2), "")]),
    "nominatim.openstreetmap.org": [],
}


class FakeResp:
    def __init__(self, payload):
        self.status_code = 200
        if isinstance(payload, bytes):
            self.content, self.text = payload, payload.decode()
        elif isinstance(payload, str):
            self.content, self.text = payload.encode(), payload
        else:
            self.text = json.dumps(payload)
            self.content = self.text.encode()
        self._payload = payload

    def json(self):
        return json.loads(self.text)


CALLS = []


def fake_http_get(url, *, params=None, headers=None, timeout=None):
    host = urlsplit(url).hostname
    CALLS.append(host)
    if fetch._maybe_fail_url(url) == fetch.FAIL_URL:
        raise fetch.FetchError(f"{host}: ConnectionError")
    if host not in FIXTURES:
        raise fetch.FetchError(f"{host}: no fixture")
    return FakeResp(FIXTURES[host])


def tiny_index():
    idx = fetch.GeoIndex()
    idx.add_city(["Rahway"], [], (40.6082, -74.2776, "US", "NJ", 29000))
    return idx


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data = self.tmp / "data"
        patches = [
            mock.patch.object(fetch, "DATA_DIR", self.data),
            mock.patch.object(fetch, "CACHE_DIR", self.tmp / ".cache"),
            mock.patch.object(fetch, "http_get", fake_http_get),
            mock.patch.object(fetch, "_default_index_loader", tiny_index),
            mock.patch.object(fetch.time, "sleep", lambda s: None),
            mock.patch.dict(os.environ, {"AIOSD_FAIL": ""}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_main(self, fail=""):
        os.environ["AIOSD_FAIL"] = fail
        with mock.patch("sys.stdout"):
            self.assertEqual(fetch.main(), 0)

    def read(self, name):
        return json.loads((self.data / name).read_text(encoding="utf-8"))

    def snapshot(self):
        return {p.name: p.read_bytes() for p in sorted(self.data.glob("*.json"))}

    def test_full_run_schemas(self):
        self.run_main()
        names = {p.name for p in self.data.glob("*.json")}
        self.assertEqual(names, {"markets.json", "weather.json", "ufo.json", "football.json",
                                 "ai_news.json", "status.json", "geocache.json"})
        for n in names:
            self.assertEqual(self.read(n)["schema"], 1)
        st = self.read("status.json")
        self.assertTrue(all(s["ok"] for s in st["sections"].values()))
        self.assertEqual(self.read("weather.json")["current"]["time"], "2026-12-01T19:30:00Z")
        self.assertEqual(len(self.read("weather.json")["daily"]), 4)
        m = self.read("markets.json")
        self.assertEqual(m["bitcoin"]["source"], "coingecko")
        self.assertEqual(m["oil"]["brent"]["change"], 4.11)
        # Timestamps all end in Z
        blob = json.dumps([self.read(n) for n in names])
        import re
        for ts in re.findall(r'"\d{4}-\d\d-\d\dT[^"]*"', blob):
            self.assertTrue(ts.endswith('Z"'), ts)

    def test_headlines_dedupe_sort_and_plain_text(self):
        self.run_main()
        teams = self.read("football.json")["teams"]
        ars = teams["arsenal"]["items"]
        urls = [i["url"] for i in ars]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertNotIn("https://news.google.com/rss/articles/dup", urls)  # same title as BBC item
        pubs = [i["published"] for i in ars]
        self.assertEqual(pubs, sorted(pubs, reverse=True))
        self.assertEqual(teams["betis"]["items"][0]["lang"], "en")
        ai = self.read("ai_news.json")["items"]
        tc = [i["title"] for i in ai if i["source"] == "TechCrunch"]
        self.assertEqual(len(tc), 5)
        self.assertFalse(any("<script" in t or "</" in t for t in tc), tc)  # markup never survives
        self.assertNotIn("https://arstechnica.com/0", [i["url"] for i in ai])  # > 14 days old
        self.assertLessEqual(len(ai), 30)

    def test_second_run_no_diff(self):
        self.run_main()
        before = self.snapshot()
        self.run_main()
        self.assertEqual(before, self.snapshot())

    def test_section_failure_isolated(self):
        self.run_main()
        before = self.snapshot()
        for section in ("bitcoin", "oil", "weather", "ufo", "arsenal", "betis", "ai_news"):
            with self.subTest(section=section):
                self.run_main(fail=section)
                st = self.read("status.json")["sections"]
                self.assertFalse(st[section]["ok"])
                self.assertIn("simulated", st[section]["error"])
                self.assertTrue(all(v["ok"] for k, v in st.items() if k != section))
                after = self.snapshot()
                # Only status.json may differ; the failed section's data is untouched.
                for name in before:
                    if name != "status.json":
                        self.assertEqual(before[name], after[name], name)
                self.run_main()  # recover

    def test_coingecko_failure_uses_kraken(self):
        self.run_main(fail="coingecko")
        b = self.read("markets.json")["bitcoin"]
        self.assertEqual(b["source"], "kraken")
        self.assertEqual(b["eur"]["change_basis"], "since_00_utc")
        self.assertEqual(b["eur"]["change_pct"], round((55900 - 55000) / 55000 * 100, 2))
        st = self.read("status.json")["sections"]["bitcoin"]
        self.assertTrue(st["ok"])
        self.assertIn("Kraken", st["error"])

    def test_yahoo_failure_uses_fred(self):
        self.run_main(fail="yahoo")
        oil = self.read("markets.json")["oil"]
        for k in ("brent", "wti"):
            self.assertEqual(oil[k]["source"], "fred")
            self.assertEqual(oil[k]["as_of"], "2026-11-24T00:00:00Z")
            self.assertEqual(oil[k]["price"], 91.8)
            self.assertEqual(oil[k]["kind"], "spot_daily")

    def test_all_feeds_of_section_fail(self):
        self.run_main()
        self.run_main(fail="techcrunch,verge,ars")
        st = self.read("status.json")["sections"]["ai_news"]
        self.assertFalse(st["ok"])
        self.assertIn("techcrunch", st["error"])

    def test_partial_feed_failure_is_ok_with_note(self):
        self.run_main(fail="bbc")
        st = self.read("status.json")["sections"]["arsenal"]
        self.assertTrue(st["ok"])
        self.assertEqual(st["source_used"], "gnews")
        self.assertIn("bbc", st["error"])

    def test_ufo_geocode_and_accumulate(self):
        self.run_main()
        ufo = self.read("ufo.json")
        self.assertEqual(len(ufo["sightings"]), 2)  # non-sighting post excluded
        rahway = next(s for s in ufo["sightings"] if "Rahway" in s["title"])
        self.assertEqual((rahway["lat"], rahway["geo_src"]), (40.6082, "geonames"))
        self.assertEqual(rahway["summary"], "An orb.")
        st = self.read("status.json")["sections"]["ufo"]["geocode"]
        # Nowhereville misses at city level and falls back to the Utah state centre.
        self.assertEqual(st, {"mapped": 2, "unmapped": 0, "other": 0, "nominatim_calls": 1,
                              "precision": {"city": 1, "region": 1, "country": 0}})
        utah = next(s for s in ufo["sightings"] if "Nowhereville" in s["title"])
        self.assertEqual((utah["geo_precision"], utah["geo_src"], utah["kind"]), ("region", "centroid", "sighting"))
        self.assertEqual(rahway["geo_precision"], "city")
        gc = self.read("geocache.json")["entries"]
        self.assertEqual(gc["nowhereville|utah|us"]["src"], "miss")
        self.assertEqual(gc["nowhereville|utah|us"]["v"], fetch.GEO_RULES_VERSION)
        # Second run: cached, zero Nominatim calls.
        CALLS.clear()
        self.run_main()
        self.assertNotIn("nominatim.openstreetmap.org", CALLS)
        self.assertIn("www.ufosightingsdaily.com", CALLS)

        # Accumulation: an older sighting no longer in the feed is kept; > 180 days is pruned.
        old_keep = dict(rahway, id="aaaaaaaaaaaa", first_seen="2026-01-01T00:00:00Z",
                        sighting_date=(NOW - timedelta(days=100)).strftime("%Y-%m-%d"))
        old_drop = dict(rahway, id="bbbbbbbbbbbb", sighting_date=(NOW - timedelta(days=200)).strftime("%Y-%m-%d"))
        ufo["sightings"] += [old_keep, old_drop]
        first_seen = rahway["first_seen"]
        (self.data / "ufo.json").write_text(json.dumps(ufo), encoding="utf-8")
        self.run_main()
        ids = [s["id"] for s in self.read("ufo.json")["sightings"]]
        self.assertIn("aaaaaaaaaaaa", ids)
        self.assertNotIn("bbbbbbbbbbbb", ids)
        again = next(s for s in self.read("ufo.json")["sightings"] if "Rahway" in s["title"])
        self.assertEqual(again["first_seen"], first_seen)

    def test_ufo_cap(self):
        now = datetime.now(timezone.utc)
        prev = [{"id": f"{i:012x}", "sighting_date": None, "published": fetch.iso(now - timedelta(hours=i)),
                 "first_seen": fetch.iso(now)} for i in range(400)]
        out = fetch.merge_ufo(prev, [], now)
        self.assertEqual(len(out), 300)
        self.assertEqual(out[0]["id"], f"{0:012x}")

    def test_status_not_rewritten_when_nothing_changed(self):
        self.run_main()
        st1 = (self.data / "status.json").read_bytes()
        self.run_main()
        self.assertEqual(st1, (self.data / "status.json").read_bytes())
        # Heartbeat: last_run_at older than 6 h forces a rewrite.
        st = json.loads(st1)
        st["last_run_at"] = fetch.iso(NOW - timedelta(hours=7))
        (self.data / "status.json").write_text(json.dumps(st), encoding="utf-8")
        self.run_main()
        self.assertNotEqual(self.read("status.json")["last_run_at"], st["last_run_at"])


if __name__ == "__main__":
    unittest.main()
