"""Geocoding cache logic tests (no network: GeoNames index and Nominatim are stubbed)."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch  # noqa: E402

NOW = datetime(2026, 12, 1, 19, 0, tzinfo=timezone.utc)


def make_index():
    idx = fetch.GeoIndex()
    # (lat, lon, cc, admin1, pop)
    idx.add_city(["Rahway"], [], (40.6082, -74.2776, "US", "NJ", 29000))
    idx.add_city(["Springfield"], [], (39.80, -89.64, "US", "IL", 116000))
    idx.add_city(["Springfield"], [], (37.21, -93.29, "US", "MO", 169000))
    idx.add_city(["Rotterdam"], [], (51.9225, 4.4792, "NL", "11", 598000))
    idx.add_city(["Airport"], [], (21.34, -157.93, "US", "HI", 16000))
    idx.add_city(["Cork"], ["Corcaigh"], (51.8979, -8.4706, "IE", "M", 190000))
    idx.admin1_by_name[fetch.normalise_text("South Holland")] = [("NL", "11")]
    idx.countries.update({"netherlands": "NL", "ireland": "IE", "united states": "US"})
    return idx


class FakeNominatim:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def __call__(self, place):
        self.calls.append(place)
        if self.exc:
            raise self.exc
        return self.result


def budget(nom, max_calls=10):
    sleeps = []
    b = fetch.GeoBudget(max_calls=max_calls, gap=1.1, sleep=sleeps.append, lookup=nom)
    b.sleeps = sleeps
    return b


def place(city, region=None, country=None):
    return {"text": city, "city": city, "region": region, "country": country}


class TestCacheKey(unittest.TestCase):
    def test_key_format(self):
        self.assertEqual(fetch.cache_key(place("Rahway", "New Jersey", "US")), "rahway|new jersey|us")
        self.assertEqual(fetch.cache_key(place("São Paulo", None, "Brasil")), "sao paulo||brasil")
        self.assertEqual(fetch.cache_key(place("St. John's", "Newfoundland", None)), "st john s|newfoundland|")


class TestGeocode(unittest.TestCase):
    def test_geonames_hit_cached_and_reused(self):
        cache, idx, nom = {"entries": {}}, make_index(), FakeNominatim()
        r = fetch.geocode(place("Rahway", "New Jersey", "US"), cache, idx, budget(nom), NOW)
        self.assertEqual(r, (40.6082, -74.2776, "geonames"))
        self.assertEqual(cache["entries"]["rahway|new jersey|us"]["src"], "geonames")
        # Second lookup: served from cache even with no index, no Nominatim call.
        r2 = fetch.geocode(place("Rahway", "New Jersey", "US"), cache, None, budget(nom), NOW)
        self.assertEqual(r2, r)
        self.assertEqual(nom.calls, [])

    def test_prefers_admin1_then_population(self):
        idx = make_index()
        r = fetch.geocode(place("Springfield", "Illinois", "US"), {"entries": {}}, idx, budget(FakeNominatim()), NOW)
        self.assertEqual(r[:2], (39.80, -89.64))
        r = fetch.geocode(place("Springfield", None, "US"), {"entries": {}}, idx, budget(FakeNominatim()), NOW)
        self.assertEqual(r[:2], (37.21, -93.29))  # highest population

    def test_alternate_name_and_country_code(self):
        r = fetch.geocode(place("Corcaigh", None, "IE"), {"entries": {}}, make_index(), budget(FakeNominatim()), NOW)
        self.assertEqual(r[2], "geonames")

    def test_country_mismatch_falls_back_to_nominatim(self):
        nom = FakeNominatim(result=(40.0, -75.0))
        cache = {"entries": {}}
        b = budget(nom)
        r = fetch.geocode(place("Rotterdam", "New York", "US"), cache, make_index(), b, NOW)
        self.assertEqual(r, (40.0, -75.0, "nominatim"))
        self.assertEqual(len(nom.calls), 1)
        self.assertEqual(b.sleeps, [1.1])
        self.assertEqual(cache["entries"]["rotterdam|new york|us"]["src"], "nominatim")

    def test_miss_cached_and_not_retried_within_30_days(self):
        nom = FakeNominatim(result=None)
        cache = {"entries": {}}
        p = place("Nowhereville", "Utah", "US")
        self.assertEqual(fetch.geocode(p, cache, make_index(), budget(nom), NOW), (None, None, None))
        e = cache["entries"]["nowhereville|utah|us"]
        self.assertEqual((e["src"], e["lat"], e["lon"]), ("miss", None, None))
        fetch.geocode(p, cache, make_index(), budget(nom), NOW + timedelta(days=29))
        self.assertEqual(len(nom.calls), 1)

    def test_miss_retried_after_30_days(self):
        nom = FakeNominatim(result=(38.0, -111.0))
        cache = {"entries": {"nowhereville|utah|us": {"lat": None, "lon": None, "src": "miss",
                                                       "ts": fetch.iso(NOW - timedelta(days=31))}}}
        r = fetch.geocode(place("Nowhereville", "Utah", "US"), cache, make_index(), budget(nom), NOW)
        self.assertEqual(r, (38.0, -111.0, "nominatim"))
        self.assertEqual(len(nom.calls), 1)

    def test_budget_cap_leaves_unresolved_without_cache_entry(self):
        nom = FakeNominatim(result=None)
        cache = {"entries": {}}
        b = budget(nom, max_calls=10)
        for i in range(15):
            fetch.geocode(place(f"Town{i}", "Utah", "US"), cache, None, b, NOW)
        self.assertEqual(len(nom.calls), 10)
        self.assertEqual(b.calls, 10)
        self.assertEqual(len(b.sleeps), 10)
        self.assertTrue(all(s >= 1.1 for s in b.sleeps))
        self.assertEqual(len(cache["entries"]), 10)

    def test_network_error_not_cached(self):
        nom = FakeNominatim(exc=fetch.FetchError("timeout"))
        cache = {"entries": {}}
        r = fetch.geocode(place("Nowhereville", "Utah", "US"), cache, None, budget(nom), NOW)
        self.assertEqual(r, (None, None, None))
        self.assertEqual(cache["entries"], {})

    def test_no_city_is_unmapped_without_lookup(self):
        nom = FakeNominatim(result=(1.0, 1.0))
        cache = {"entries": {}}
        self.assertEqual(fetch.geocode(place(None, "Ohio", "US"), cache, make_index(), budget(nom), NOW),
                         (None, None, None))
        self.assertEqual(fetch.geocode(None, cache, make_index(), budget(nom), NOW), (None, None, None))
        self.assertEqual(nom.calls, [])
        self.assertEqual(cache["entries"], {})

    def test_bare_name_needs_big_city_and_skips_nominatim(self):
        nom = FakeNominatim(result=(1.0, 1.0))
        cache = {"entries": {}}
        # "Airport" exists in the index but is small: not trusted, cached as a miss, no Nominatim.
        self.assertEqual(fetch.geocode(place("Airport"), cache, make_index(), budget(nom), NOW), (None, None, None))
        self.assertEqual(cache["entries"]["airport||"]["src"], "miss")
        self.assertEqual(nom.calls, [])
        # Rotterdam is big enough to map on its own.
        r = fetch.geocode(place("Rotterdam"), cache, make_index(), budget(nom), NOW)
        self.assertEqual(r[2], "geonames")


if __name__ == "__main__":
    unittest.main()
