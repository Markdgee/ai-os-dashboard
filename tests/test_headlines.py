"""Headline normalisation, dedupe and sorting tests."""
import os
import sys
import time
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch  # noqa: E402

NOW = datetime(2026, 12, 1, 19, 0, tzinfo=timezone.utc)


def item(title, url, hours_ago=None, prio=0, source="X"):
    pub = fetch.iso(NOW - timedelta(hours=hours_ago)) if hours_ago is not None else None
    return {"title": title, "url": url, "source": source, "published": pub, "lang": "en", "_prio": prio}


def entry(title, link, ts=None):
    e = {"title": title, "link": link}
    if ts is not None:
        e["published_parsed"] = time.gmtime(ts.timestamp())
    return e


class TestNormaliseEntry(unittest.TestCase):
    def test_google_news_source_split(self):
        it = fetch.normalise_entry(entry("Arsenal win again - BBC Sport - Arsenal.com", "https://news.google.com/a?x=1",
                                         NOW), "Google News", google=True)
        self.assertEqual(it["title"], "Arsenal win again - BBC Sport")
        self.assertEqual(it["source"], "Arsenal.com")
        self.assertEqual(it["published"], "2026-12-01T19:00:00Z")

    def test_fixed_label_and_html_stripped(self):
        it = fetch.normalise_entry(entry("<b>Hello</b> &amp; <script>alert(1)</script> world", "https://a.com/x"),
                                   "TechCrunch")
        self.assertEqual(it["source"], "TechCrunch")
        self.assertEqual(it["title"], "Hello & alert(1) world")
        self.assertIsNone(it["published"])

    def test_escaped_markup_stays_plain_text(self):
        it = fetch.normalise_entry(entry("Tom &lt;script&gt; &amp;amp; Jerry", "https://a.com/x"), "X")
        self.assertEqual(it["title"], "Tom <script> &amp; Jerry")

    def test_drop_bad_items(self):
        self.assertIsNone(fetch.normalise_entry(entry("", "https://a.com"), "X"))
        self.assertIsNone(fetch.normalise_entry(entry("Title", "javascript:alert(1)"), "X"))
        self.assertIsNone(fetch.normalise_entry(entry("Title", None), "X"))

    def test_title_trimmed_to_200(self):
        it = fetch.normalise_entry(entry("a" * 500, "https://a.com"), "X")
        self.assertEqual(len(it["title"]), 200)


class TestDedupe(unittest.TestCase):
    def test_same_canonical_url(self):
        items = [item("One", "https://Example.com/a/?utm=1#frag", 1, 0, "BBC"),
                 item("One again", "https://example.com/a", 2, 1)]
        out = fetch.dedupe(items)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["source"], "BBC")

    def test_google_news_query_kept(self):
        items = [item("A story", "https://news.google.com/rss/articles/x?oc=5", 1),
                 item("Different story", "https://news.google.com/rss/articles/x?oc=6", 1)]
        self.assertEqual(len(fetch.dedupe(items)), 2)

    def test_same_title_key(self):
        items = [item("Arteta: 'We were owed'", "https://a.com/1", 1, 0),
                 item("arteta we were owed!", "https://b.com/2", 3, 1)]
        self.assertEqual(len(fetch.dedupe(items)), 1)

    def test_accented_title_key(self):
        items = [item("Betis gana en Mérida", "https://a.com/1", 1), item("Betis gana en Merida", "https://b.com/2", 1)]
        self.assertEqual(len(fetch.dedupe(items)), 1)

    def test_near_duplicate_within_48h(self):
        a = "Arsenal close in on deal for Brazilian striker after talks progress"
        b = "Arsenal close in on deal for Brazilian striker after talks progress well"
        out = fetch.dedupe([item(a, "https://a.com/1", 1, 0, "BBC"), item(b, "https://b.com/2", 5, 1)])
        self.assertEqual([o["source"] for o in out], ["BBC"])

    def test_near_duplicate_outside_48h_kept(self):
        a = "Arsenal close in on deal for Brazilian striker after talks progress"
        b = "Arsenal close in on deal for Brazilian striker after talks progress well"
        out = fetch.dedupe([item(a, "https://a.com/1", 1), item(b, "https://b.com/2", 60)])
        self.assertEqual(len(out), 2)

    def test_different_titles_kept(self):
        out = fetch.dedupe([item("Arsenal beat Spurs", "https://a.com/1", 1),
                            item("Betis draw with Sevilla", "https://a.com/2", 1)])
        self.assertEqual(len(out), 2)


class TestSortAndLimit(unittest.TestCase):
    def test_sorted_newest_first_nulls_last_ties_by_priority(self):
        items = [item("old", "https://a.com/1", 10, 0), item("none", "https://a.com/2", None, 0),
                 item("new-p1", "https://a.com/3", 1, 1), item("new-p0", "https://a.com/4", 1, 0)]
        out = fetch.sort_and_limit(items, 10, now=NOW)
        self.assertEqual([o["title"] for o in out], ["new-p0", "new-p1", "old", "none"])

    def test_drops_older_than_14_days(self):
        items = [item("fresh", "https://a.com/1", 24 * 13), item("stale", "https://a.com/2", 24 * 15)]
        self.assertEqual([o["title"] for o in fetch.sort_and_limit(items, 10, now=NOW)], ["fresh"])

    def test_limit(self):
        items = [item(f"t{i}", f"https://a.com/{i}", i) for i in range(40)]
        out = fetch.sort_and_limit(items, 25, now=NOW)
        self.assertEqual(len(out), 25)
        self.assertEqual(out[0]["title"], "t0")

    def test_finish_strips_private_keys(self):
        # Pin "now" so the fixture item is never older than the 14-day cut-off.
        with mock.patch.object(fetch, "now_utc", return_value=NOW):
            out = fetch._finish([item("a", "https://a.com/1", 1)], 5)
        self.assertNotIn("_prio", out[0])


if __name__ == "__main__":
    unittest.main()
