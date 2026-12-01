"""UFO Sightings Daily title parser tests (real titles from the feed, 2026-12-01)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch  # noqa: E402

# (raw title, expected city, region, country, sighting_date)
REAL_TITLES = [
    ("Bright White Orb Caught On Camera Over Rahway, New Jersey, Nov 11, 2026, UAP Sighting News. VIDEO!!!",
     "Rahway", "New Jersey", "US", "2026-11-11"),
    ("UFO Fleet In V Formation Over Rotterdam, Netherlands, Nov 25, 2026, UAP Sighting News.",
     "Rotterdam", None, "NL", "2026-11-25"),
    ("Triangle Of Three Lights Moves Over Mercyhurst University, Erie, Pennsylvania, Nov 12, 2026, "
     "UAP Sighting News. VIDEO!!!", "Erie", "Pennsylvania", "US", "2026-11-12"),
    ("White Lights Move Up And Down Over Twin Falls, Idaho, Nov 23, 2026, UAP Sighting News. VIDEO!!!",
     "Twin Falls", "Idaho", "US", "2026-11-23"),
    ("Bright UFO With Blue Flame Rises Over Hot Springs, Arkansas, Nov 23, 2026, UAP Sighting News.",
     "Hot Springs", "Arkansas", "US", "2026-11-23"),
    ("Silver Cylinder UFO Seen By Two Pilots Over Ohio, Aug 16, 2026, UAP Sighting News. VIDEO!!!",
     None, "Ohio", "US", "2026-08-16"),
    ("Glowing UFO Over Slovakia, 4 Minutes of Video! Nov 1, 2026, UAP Sighting News.",
     None, None, "SK", "2026-11-01"),
    ("8 Foot Tall Grey Alien Seen Crossing Highway in Utah, USA! Oct 31, 2026 UFO Sighting News.",
     None, "Utah", "US", "2026-10-31"),
    ("Glowing Blue and Yellow UFO Orb Hovers Over Field in Abridge, England before Shooting Toward London! "
     "UAP Sighting News.", "Abridge", None, "GB", None),
    ("Glowing UFO Lights Up Sky Over Utah, Object Coming Out of It! Nov 4, 2026, UAP Sighting News.",
     None, "Utah", "US", "2026-11-04"),
    ("Moon Size Cube UFO Near Earths Sun, Nov 23, 2026, UAP Sighting News.",
     "Earths Sun", None, None, "2026-11-23"),
    # Bare names like "NASA" parse as a city; geocode() refuses to map them (see test_geocode).
    ("Proof of ancient alien civilization on Mars in NASA rover photo, UFO UAP Sighting News.",
     "NASA", None, None, None),
    ("NASA Mercury Orbital Mission Reveals UFO While In Earths Orbit, May 24, 1962 UAP Sighting News.",
     "Earths Orbit", None, None, "1962-05-24"),
]

NO_PLACE = [
    # (title, sighting_date)
    ("Huge UFO With Sequence Of Lights Seen During FAA Ground Stop, West Virginia, Nov 13, 2026, "
     "UAP Sighting News. VIDEO!!!", "2026-11-13"),
    ("Five Alien Orbs Being Followed By Small Aircraft, Madison, Wisconsin, USA Nov 8, 2026, "
     "UFO UAP Sighting News.", "2026-11-08"),
    ("Red TicTac UFO Passes NASA Gemini X Space Capsule, July 1966, UAP Sighting News. VIDEO!!!", None),
    ("Tomorrow In UFO History: Nov 9, 1979....Dechmont Woods Alien Assault: Forest Worker Dragged by "
     "Robotic Entities To UFO! UAP Sighting News.", None),
]

NOT_SIGHTINGS = [
    "Here is Proof Bigelow Aerospace Did Build the Vault Holding Crashed Alien Bodies And UFO Wreckage!",
    "Want to send a UFO report in? Send it into NUFORC.org ...the worlds greatest and kindest UFO "
    "sighting site worldwide.",
    "",
]


class TestUfoTitleParser(unittest.TestCase):
    def test_real_titles(self):
        for title, city, region, country, date in REAL_TITLES:
            with self.subTest(title=title):
                r = fetch.parse_ufo_title(title)
                self.assertIsNotNone(r)
                self.assertIsNotNone(r["place"])
                self.assertEqual(r["place"]["city"], city)
                self.assertEqual(r["place"]["region"], region)
                self.assertEqual(r["place"]["country"], country)
                self.assertEqual(r["sighting_date"], date)
                self.assertNotIn("Sighting News", r["display_title"])
                self.assertNotIn("VIDEO", r["display_title"])

    def test_display_title_strips_date_and_suffix(self):
        r = fetch.parse_ufo_title(REAL_TITLES[0][0])
        self.assertEqual(r["display_title"], "Bright White Orb Caught On Camera Over Rahway, New Jersey")
        self.assertEqual(r["place"]["text"], "Rahway, New Jersey")

    def test_titles_without_place_still_parse(self):
        for title, date in NO_PLACE:
            with self.subTest(title=title):
                r = fetch.parse_ufo_title(title)
                self.assertIsNotNone(r)
                self.assertIsNone(r["place"])
                self.assertEqual(r["sighting_date"], date)

    def test_non_sighting_items_excluded(self):
        for title in NOT_SIGHTINGS:
            with self.subTest(title=title):
                self.assertIsNone(fetch.parse_ufo_title(title))

    def test_day_month_year_date(self):
        r = fetch.parse_ufo_title("Orb Over Galway, Ireland, 3 Sept 2026, UFO Sighting News.")
        self.assertEqual(r["sighting_date"], "2026-09-03")
        self.assertEqual(r["place"]["city"], "Galway")
        self.assertEqual(r["place"]["country"], "IE")

    def test_three_part_place_with_country(self):
        r = fetch.parse_ufo_title("Lights Over Madison, Wisconsin, USA, Nov 8, 2026, UFO Sighting News.")
        self.assertEqual((r["place"]["city"], r["place"]["region"], r["place"]["country"]),
                         ("Madison", "Wisconsin", "US"))

    def test_invalid_date_is_null(self):
        r = fetch.parse_ufo_title("Orb Over Cork, Ireland, Feb 30, 2026, UFO Sighting News.")
        self.assertIsNone(r["sighting_date"])

    def test_clean_summary(self):
        s = fetch.clean_summary("<p>Hello &amp; <b>world</b></p>" + "x" * 400)
        self.assertTrue(s.startswith("Hello & world"))
        self.assertEqual(len(s), 280)
        self.assertTrue(s.endswith("…"))


if __name__ == "__main__":
    unittest.main()
