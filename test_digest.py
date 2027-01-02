import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from digest import find_problems, load_digest, render_digest

NOW = datetime(2027, 1, 3, 0, 0, tzinfo=timezone.utc)


def sample():
    item = {
        "level": "要確認",
        "title": "Claudeの新しい設定が公開された",
        "summary": "Anthropicが新しい設定を公開しました。使う人は画面から切り替えられます。料金は変わらないと説明しています。",
        "audience": "Claudeを使う人",
        "impact": "設定画面を一度確認してください。",
        "source": "Example",
        "published": "2027-01-02",
    }
    return {
        "generated_at": NOW.isoformat(),
        "items": [dict(item, url=f"https://example.com/{n}") for n in range(5)],
    }


class DigestCheckTest(unittest.TestCase):
    def test_good_digest_passes(self):
        self.assertEqual(find_problems(sample()), [])

    def test_bad_values_are_reported(self):
        changes = {
            "level": "緊急",
            "title": "Google pulls another feature",
            "summary": "短い",
            "url": "https://news.google.com/rss/articles/x",
            "impact": "クロードの設定を確認してください。",
            "published": "2027-02-01",
        }
        for key, value in changes.items():
            data = sample()
            data["items"][0][key] = value
            self.assertTrue(find_problems(data), key)
        for url in ["javascript:alert(1)", "http://example.com/", "", "https://example.com/1"]:
            data = sample()
            data["items"][0]["url"] = url
            self.assertTrue(find_problems(data), url)

    def test_wrong_shapes_do_not_crash(self):
        for data in [None, [], {}, {"items": "x"}, {"generated_at": "x", "items": [1] * 5}]:
            self.assertTrue(find_problems(data))


class DigestPageTest(unittest.TestCase):
    def load(self, data, now=NOW):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "digest.json"
            path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
            return load_digest(now, path)

    def test_old_broken_or_missing_digest_is_not_shown(self):
        self.assertIsNotNone(self.load(sample(), NOW + timedelta(hours=29)))
        self.assertIsNone(self.load(sample(), NOW + timedelta(hours=31)))
        self.assertIsNone(self.load("{broken"))
        self.assertIsNone(load_digest(NOW, Path("/nonexistent/digest.json")))

    def test_text_is_escaped(self):
        data = copy.deepcopy(sample())
        data["items"][0]["title"] = "<script>alert(1)</script>の話です"
        page = render_digest(data)
        self.assertNotIn("<script>", page)
        self.assertEqual(page.count("digest-item"), 5)
        self.assertEqual(page.count("1月2日（土）のニュース"), 5)


if __name__ == "__main__":
    unittest.main()
