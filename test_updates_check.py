import copy
import unittest
from datetime import date

from updates_check import find_problems, read
from updates_page import PRODUCTS

NOW = date(2027, 1, 3)


class UpdatesCheckTest(unittest.TestCase):
    def setUp(self):
        self.data = read("openai")
        self.data.update(published="2026-12-11", checked="2027-01-02", review_on=["2027-01-14"])

    def problems(self, previous=None, **changes):
        return find_problems({**copy.deepcopy(self.data), **changes}, "openai", NOW, previous)

    def test_current_files_pass(self):
        for slug in PRODUCTS:
            data = read(slug)
            self.assertEqual(find_problems(data, slug, date.fromisoformat(data["checked"])), [], slug)

    def test_future_or_reversed_dates_are_reported(self):
        self.assertEqual(self.problems(), [])
        self.assertTrue(self.problems(checked="2027-01-04"))
        self.assertTrue(self.problems(published="2027-01-03"))
        self.assertTrue(self.problems(published="昨日"))

    def test_going_back_to_an_older_version_is_reported(self):
        self.assertEqual(self.problems(previous=self.data), [])
        self.assertTrue(self.problems(previous=self.data, published="2026-10-01"))

    def test_unofficial_or_missing_sources_are_reported(self):
        for sources in ([], [{"label": "まとめ", "url": "https://example.com/"}]):
            sections = copy.deepcopy(self.data["sections"])
            sections[0]["sources"] = sources
            self.assertTrue(self.problems(sections=sections))

    def test_broken_shapes_are_reported_without_crashing(self):
        self.assertTrue(find_problems([], "openai", NOW))
        self.assertTrue(self.problems(extra=1))
        self.assertTrue(self.problems(sections=[{"id": "x"}]))
        self.assertTrue(self.problems(lead="**強調**" + "あ" * 80))

    def test_morning_rules_lead_to_the_tabs(self):
        with open("digest_rules.md", encoding="utf-8") as file:
            self.assertIn("updates_rules.md", file.read())


if __name__ == "__main__":
    unittest.main()
