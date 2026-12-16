"""UFO v2 rules: place cleanup, trailing-place fallback, item classification and the
city -> region -> country geocoding chain. Real titles from the feed (2026-12)."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch  # noqa: E402

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

# (raw title, city, region, country)
CLEANUP_TITLES = [
    ("Fleet Of 15 Glowing UFOs Hover Near Toluca Airport, Mexico, Dec 8, 2026, UAP Sighting News.",
     "Toluca", None, "MX"),
    ("Nine Lights In A Triangle Hover For Hours Over Trelew Airport, Argentina, Nov 25, 2026, UAP Sighting News.",
     "Trelew", None, "AR"),
    ("Glowing Orange Orb Moves Slowly Over Cabo Rojo, Puerto Rico, Dec 2, 2026, UAP Sighting News. VIDEO!!!",
     "Cabo Rojo", None, "PR"),
    ("Rainbow Cube UFO Twists And Changes Colors Over Bostwick, Georgia, Second Cube Appears, Dec 1, 2026, "
     "UAP Sighting News.", "Bostwick", "Georgia", "US"),
    ("Giant Glowing Orb Enters Side Of Volcano In Mexico, Dec 1, 2026, UAP UFO Sighting News.",
     None, None, "MX"),
    ("First Ever Photo of Dark Triangle UFO With Three White Lights Hovers Over US Naval Academy, Maryland, "
     "Nov 18, 2026, UAP Sighting News.", "US Naval Academy", "Maryland", "US"),
    ("UFO Researcher Makes Unexpected Discovery In Southern Taiwan During Vacation. UAP Sighting News.",
     None, None, "TW"),
    ("Huge Oval UFO Rises Out Of Ocean Off Fort Bragg, California, Five Lights Enter It, Nov 25, 2026, "
     "UAP Sighting News.", "Fort Bragg", "California", "US"),
    ("Huge UFO With Sequence Of Lights Seen During FAA Ground Stop, West Virginia, Nov 13, 2026, "
     "UAP Sighting News. VIDEO!!!", None, "West Virginia", "US"),
    ("Five Alien Orbs Being Followed By Small Aircraft, Madison, Wisconsin, USA Nov 8, 2026, "
     "UFO UAP Sighting News.", "Madison", "Wisconsin", "US"),
    ("Pentagon UFO Files Release 9: Fighter Jets Meet UFOs Flying In A V, And A Disc With A Pendulum Over "
     "Maryland, July 1952, UAP Sighting News.", None, "Maryland", "US"),
    ("Shiny Sphere With Dark Underside Hovers Over Carlsbad State Beach, California, Nov 11, 2026, "
     "UAP Sighting News. VIDEO!!!", "Carlsbad", "California", "US"),
    ("Orange Lights Appear, Dim And Move Erratically Over Bottineau County, North Dakota, Nov 6, 2026, "
     "UAP Sighting News. VIDEO!!!", "Bottineau", "North Dakota", "US"),
    ("Huge Dark Gray Disc Hovers Motionless Over Highway In Danbury, Connecticut, Nov 20, 2026, UAP Sighting News.",
     "Danbury", "Connecticut", "US"),
    ("Three Bright UFOs Chase Each Other Over Nodaway, Iowa, One Looks Like Blue Metallic Disc, Dec 6, 2026, "
     "UAP Sighting News.", "Nodaway", "Iowa", "US"),
]

# Titles that must not yield a usable place.
NO_PLACE = [
    "Orb Fleet Over Airport, May Explain Pilots Telling Passangers To Shut Windows. UFO Sighting News.",
    "Red TicTac UFO Passes NASA Gemini X Space Capsule, July 1966, UAP Sighting News. VIDEO!!!",
    "Dr. Phil Asks: Will China Or Russia Disclose Aliens Before America? Dec 4, 2026, UAP Sighting News. VIDEO!!!",
    "2km kangaroo carved into Australia desert, made by aliens? \U0001F47D UFO UAP sighting news.",
]

OTHER = [
    "Artificial Light Beams Up From Mars Surface In NASA Curiosity Photo, April 2014, UFO Sighting News.",
    "Huge White Alien Structure Found On Mars In NASA Mars Trek Map, UFO UAP Sighting News. VIDEO!!!",
    "Ever wanted to send a message into deep space which would travel forever at the speed of light? "
    "UFO UAP Sighting News.",
    "Moon Size Cube Exiting Sun In Newest NASA Sun Photo! UFO UAP Sighting News. Video!!!",
    "Moon Size Cube UFO Near Earths Sun, Nov 23, 2026, UAP Sighting News.",
    "Massive Standing Alien Figure Found Sculpted Inside The Cat's Head Nebula! Proof Of A Type III Alien "
    "Civilization, UFO Sighting News.",
    "Pentagon UFO Files Release 9: Fighter Jets Meet UFOs Flying In A V, And A Disc With A Pendulum Over "
    "Maryland, July 1952, UAP Sighting News.",
    "Proof of ancient alien civilization on Mars in NASA rover photo, UFO UAP Sighting News.",
    "3 Mile Tall Building On Planet Mercury In Center Of Crater, NASA Photo! UFO Sighting News.",
    "Dr. Phil Asks: Will China Or Russia Disclose Aliens Before America? Dec 4, 2026, UAP Sighting News. VIDEO!!!",
    "ALIENS WILL NOT ALLOW AI TO DESTROY HUMANITY! They Have Protected Earth From Nuclear War Before, And They "
    "Will Do It Again! UFO Sighting News.",
    "Alien Pyramid Found On Google Earth On Island Near Antarctica. UFO UAP Sighting News.",
    "Tomorrow In UFO History: Nov 9, 1979....Dechmont Woods Alien Assault: Forest Worker Dragged by Robotic "
    "Entities To UFO! UAP Sighting News.",
    "2km kangaroo carved into Australia desert, made by aliens? \U0001F47D UFO UAP sighting news.",
]

SIGHTINGS = [t for t, *_ in CLEANUP_TITLES if not t.startswith("Pentagon")] + [
    "Orb Fleet Over Airport, May Explain Pilots Telling Passangers To Shut Windows. UFO Sighting News.",
    "Glowing UFO Over Slovakia, 4 Minutes of Video! Nov 1, 2026, UAP Sighting News.",
    "Black Pyramid UFO Hovers Motionless Over Pimpri-Chinchwad, India, Dec 2, 2026, UAP Sighting News.",
    "Silver Cylinder UFO Seen By Two Pilots Over Ohio, Aug 16, 2026, UAP Sighting News. VIDEO!!!",
]


def place_of(title):
    r = fetch.parse_ufo_title(title)
    return r and r["place"]


class TestPlaceCleanup(unittest.TestCase):
    def test_real_titles(self):
        for title, city, region, country in CLEANUP_TITLES:
            with self.subTest(title=title):
                p = place_of(title)
                self.assertIsNotNone(p)
                self.assertEqual((p["city"], p["region"], p["country"]), (city, region, country))

    def test_no_place(self):
        for title in NO_PLACE:
            with self.subTest(title=title):
                self.assertIsNone(place_of(title))

    def test_lone_words_never_become_regions(self):
        # "Airport" is stripped to nothing; "NASA" stays a bare name that locate() refuses.
        self.assertIsNone(fetch.parse_place("Airport"))
        p = fetch.parse_place("NASA")
        self.assertEqual((p["city"], p["region"], p["country"]), ("NASA", None, None))

    def test_descriptor_helpers(self):
        self.assertEqual(fetch._clean_place_part("Ocean Off Fort Bragg")[0], "Fort Bragg")
        self.assertEqual(fetch._clean_place_part("Field In Abridge")[0], "Abridge")
        self.assertEqual(fetch._clean_place_part("Highway In Danbury")[0], "Danbury")
        self.assertEqual(fetch._clean_place_part("Near Buckeye")[0], "Buckeye")
        self.assertEqual(fetch._clean_place_part("Southern Taiwan During Vacation")[0], "Taiwan")
        # Real names that look like descriptors are kept.
        self.assertEqual(fetch._clean_place_part("Long Beach")[0], "Long Beach")
        self.assertEqual(fetch._clean_place_part("North Dakota")[0], "North Dakota")
        self.assertEqual(fetch._clean_place_part("Northern Ireland")[0], "Northern Ireland")

    def test_georgia_is_the_us_state(self):
        self.assertEqual(fetch.us_state_code("Georgia"), "GA")
        self.assertIsNone(fetch.country_code("Georgia"))


class TestClassify(unittest.TestCase):
    def test_other(self):
        for title in OTHER:
            with self.subTest(title=title):
                self.assertEqual(fetch.classify_ufo(title, fetch.parse_ufo_title(title)), "other")

    def test_sightings(self):
        for title in SIGHTINGS:
            with self.subTest(title=title):
                self.assertEqual(fetch.classify_ufo(title, fetch.parse_ufo_title(title)), "sighting")

    def test_sun_city_is_a_place_not_the_sun(self):
        t = "Orb Over Sun City, Arizona, Nov 1, 2026, UAP Sighting News."
        self.assertEqual(fetch.classify_ufo(t, fetch.parse_ufo_title(t)), "sighting")


def make_index():
    idx = fetch.GeoIndex()
    # (lat, lon, cc, admin1, pop)
    idx.add_city(["Toluca"], [], (19.2826, -99.6557, "MX", "15", 489000))
    idx.add_city(["Fort Bragg"], [], (35.139, -79.006, "US", "NC", 39000))
    idx.add_city(["Kansas City"], [], (39.0997, -94.5786, "US", "MO", 475000))
    idx.add_city(["Kansas City"], [], (39.1142, -94.6275, "US", "KS", 152000))
    idx.add_city(["Airport"], [], (21.34, -157.93, "US", "HI", 16000))
    idx.add_city(["Toronto"], [], (43.70, -79.42, "CA", "08", 2600000))
    idx.add_city(["Ottawa"], [], (45.41, -75.70, "CA", "08", 1000000))
    idx.admin1_by_name[fetch.normalise_text("Ontario")] = [("CA", "08")]
    idx.countries.update({"mexico": "MX", "canada": "CA", "georgia": "GE"})
    return idx


class FakeNominatim:
    def __init__(self, result=None):
        self.result, self.calls = result, []

    def __call__(self, place):
        self.calls.append(place)
        return self.result


def budget(nom, max_calls=10):
    return fetch.GeoBudget(max_calls=max_calls, gap=1.1, sleep=lambda s: None, lookup=nom)


CENTROIDS = {"countries": {"MX": [23.6, -102.5, "Mexico"], "TW": [23.7, 121.0, "Taiwan"], "US": [37.1, -95.7, "US"]},
             "us_states": {"MD": [39.0, -76.6], "CA": [36.8, -119.4], "GA": [32.2, -82.9], "WV": [38.6, -80.5]}}


def pl(city=None, region=None, country=None):
    return {"text": "", "city": city, "region": region, "country": country}


class TestLocate(unittest.TestCase):
    def loc(self, place, nom=None, idx="default", cache=None):
        idx = make_index() if idx == "default" else idx
        return fetch.locate(place, cache if cache is not None else {"entries": {}}, idx,
                            budget(nom or FakeNominatim()), NOW, CENTROIDS)

    def test_city(self):
        self.assertEqual(self.loc(pl("Toluca", None, "MX")), (19.2826, -99.6557, "geonames", "city"))

    def test_region_only(self):
        self.assertEqual(self.loc(pl(None, "Maryland", "US")), (39.0, -76.6, "centroid", "region"))
        self.assertEqual(self.loc(pl(None, "West Virginia", "US")), (38.6, -80.5, "centroid", "region"))

    def test_country_only(self):
        self.assertEqual(self.loc(pl(None, None, "MX")), (23.6, -102.5, "centroid", "country"))
        self.assertEqual(self.loc(pl(None, None, "TW")), (23.7, 121.0, "centroid", "country"))

    def test_city_miss_falls_back_to_region(self):
        nom = FakeNominatim(result=None)
        r = self.loc(pl("US Naval Academy", "Maryland", "US"), nom)
        self.assertEqual(r, (39.0, -76.6, "centroid", "region"))
        self.assertEqual(len(nom.calls), 1)

    def test_city_miss_falls_back_to_country(self):
        r = self.loc(pl("Nowhere", None, "MX"), FakeNominatim(result=None))
        self.assertEqual(r, (23.6, -102.5, "centroid", "country"))

    def test_non_us_region_uses_geonames_admin1_mean(self):
        r = self.loc(pl(None, "Ontario", "CA"))
        self.assertEqual(r[2:], ("centroid", "region"))
        self.assertAlmostEqual(r[0], (43.70 + 45.41) / 2, places=3)

    def test_us_state_is_strict(self):
        # GeoNames only has Fort Bragg, NC: California must go to Nominatim, not North Carolina.
        nom = FakeNominatim(result=(39.4457, -123.8053))
        self.assertEqual(self.loc(pl("Fort Bragg", "California", "US"), nom),
                         (39.4457, -123.8053, "nominatim", "city"))
        self.assertEqual(len(nom.calls), 1)
        self.assertEqual(self.loc(pl("Kansas City", "Missouri", "US"))[:2], (39.0997, -94.5786))

    def test_georgia_state_not_country(self):
        r = self.loc(pl("Bostwick", "Georgia", "US"), FakeNominatim(result=None))
        self.assertEqual(r, (32.2, -82.9, "centroid", "region"))

    def test_bare_names_get_no_pin(self):
        nom = FakeNominatim(result=(1.0, 1.0))
        for name in ("Airport", "NASA", "Earths Sun"):
            with self.subTest(name=name):
                self.assertEqual(self.loc(pl(name), nom), (None, None, None, None))
        self.assertEqual(nom.calls, [])
        self.assertEqual(self.loc(None), (None, None, None, None))

    def test_works_without_geonames_index(self):
        self.assertEqual(self.loc(pl(None, "Maryland", "US"), idx=None), (39.0, -76.6, "centroid", "region"))

    def test_committed_centroids_file(self):
        c = fetch.load_centroids()
        for cc in ("US", "MX", "TW", "PR", "AR", "SK", "GB"):
            self.assertIn(cc, c["countries"])
        for st in ("MD", "WV", "GA", "UT", "OH", "CA"):
            self.assertIn(st, c["us_states"])
        self.assertEqual(fetch.country_code("Taiwan"), "TW")
        self.assertEqual(fetch.country_code("Puerto Rico"), "PR")


class TestNominatimParams(unittest.TestCase):
    def test_us_territory_sent_as_state(self):
        self.assertEqual(fetch.nominatim_params(pl("Cabo Rojo", None, "PR")),
                         {"format": "json", "limit": "1", "city": "Cabo Rojo", "state": "Puerto Rico", "country": "US"})

    def test_plain_place(self):
        self.assertEqual(fetch.nominatim_params(pl("Bostwick", "Georgia", "US")),
                         {"format": "json", "limit": "1", "city": "Bostwick", "state": "Georgia", "country": "US"})


class TestMissVersioning(unittest.TestCase):
    def test_old_rule_miss_is_retried(self):
        nom = FakeNominatim(result=(33.5, -82.4))
        cache = {"entries": {"bostwick|georgia|us": {"lat": None, "lon": None, "src": "miss",
                                                     "ts": fetch.iso(NOW - timedelta(days=2))}}}
        r = fetch.geocode(pl("Bostwick", "Georgia", "US"), cache, make_index(), budget(nom), NOW)
        self.assertEqual(r, (33.5, -82.4, "nominatim"))

    def test_current_rule_miss_is_not_retried(self):
        nom = FakeNominatim(result=(33.5, -82.4))
        cache = {"entries": {"bostwick|georgia|us": {"lat": None, "lon": None, "src": "miss", "v": fetch.GEO_RULES_VERSION,
                                                     "ts": fetch.iso(NOW - timedelta(days=2))}}}
        self.assertEqual(fetch.geocode(pl("Bostwick", "Georgia", "US"), cache, make_index(), budget(nom), NOW),
                         (None, None, None))
        self.assertEqual(nom.calls, [])


class TestReprocessHistory(unittest.TestCase):
    def test_get_ufo_reparses_stored_items(self):
        old_title = ("Rainbow Cube UFO Twists And Changes Colors Over Bostwick, Georgia, Second Cube Appears, "
                     "Dec 1, 2026, UAP Sighting News.")
        mars = "Huge White Alien Structure Found On Mars In NASA Mars Trek Map, UFO UAP Sighting News. VIDEO!!!"
        prev = {"sightings": [
            {"id": "aaaaaaaaaaaa", "title": "x", "raw_title": old_title, "url": "https://example.com/a",
             "published": "2026-12-10T00:00:00Z", "sighting_date": "2026-12-01", "first_seen": "2026-12-10T00:00:00Z",
             "place": {"text": "Bostwick, Georgia, Second Cube Appears", "city": "Bostwick", "region": "Georgia",
                       "country": "Second Cube Appears"}, "lat": None, "lon": None, "geo_src": None},
            {"id": "bbbbbbbbbbbb", "title": "y", "raw_title": mars, "url": "https://example.com/b",
             "published": "2026-12-11T00:00:00Z", "sighting_date": None, "first_seen": "2026-12-11T00:00:00Z",
             "place": {"text": "NASA Mars Trek Map", "city": "NASA Mars Trek Map", "region": None, "country": None},
             "lat": None, "lon": None, "geo_src": None},
        ]}
        feed = [{"title": "Lights Over Ohio, Dec 12, 2026, UAP Sighting News.", "link": "https://example.com/c",
                 "published_parsed": (NOW - timedelta(days=3)).timetuple(), "summary": "s"}]
        cache = {"entries": {"bostwick|georgia|second cube appears": {"lat": None, "lon": None, "src": "miss",
                                                                      "ts": fetch.iso(NOW)}}}
        nom = FakeNominatim(result=None)
        ufo, gc, stats = fetch.get_ufo(prev, cache, index_loader=make_index, budget=budget(nom), now=NOW,
                                       entries=feed)
        by_id = {s["id"]: s for s in ufo["sightings"]}
        b = by_id["aaaaaaaaaaaa"]
        self.assertEqual(b["place"]["country"], "US")
        self.assertEqual((b["kind"], b["geo_precision"]), ("sighting", "region"))
        m = by_id["bbbbbbbbbbbb"]
        self.assertEqual((m["kind"], m["lat"], m["geo_precision"]), ("other", None, None))
        self.assertEqual(stats["other"], 1)
        self.assertEqual(stats["mapped"], 2)
        # The stale old-rule miss was purged; the new key was looked up once.
        self.assertNotIn("bostwick|georgia|second cube appears", gc["entries"])
        self.assertEqual([p["city"] for p in nom.calls], ["Bostwick"])


if __name__ == "__main__":
    unittest.main()
