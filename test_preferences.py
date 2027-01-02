import unittest
from datetime import datetime, timedelta, timezone

from generate_html import add_security_meta, render_article_page, render_index
from preferences import judge, keep_ratio, render_memo, score_votes, trim_articles

NOW = datetime(2027, 1, 20, tzinfo=timezone.utc)


def vote(kind, title, source="A", reason="", days=0):
    return {"vote": kind, "title": title, "source": source, "reason": reason, "voted_at": (NOW - timedelta(days=days)).isoformat()}


def article(number, title, source="B"):
    return {"id": str(number), "title": title, "source": source, "published_at": (NOW - timedelta(hours=number)).isoformat()}


class PreferencesTest(unittest.TestCase):
    def test_two_bad_votes_change_nothing_and_three_reduce(self):
        two = score_votes([vote("bad", "ロボットの話", reason="topic")] * 2, NOW)
        self.assertEqual(keep_ratio(two["話題：ロボット・自動運転"]), 1)
        three = score_votes([vote("bad", "ロボットの話", reason="topic")] * 3, NOW)
        self.assertEqual(keep_ratio(three["話題：ロボット・自動運転"]), 0.5)
        self.assertNotIn("媒体：A", three)

    def test_known_is_not_dislike_and_quality_hits_source_only(self):
        self.assertEqual(score_votes([vote("bad", "ロボットの話", reason="known")] * 9, NOW), {})
        self.assertEqual(list(score_votes([vote("bad", "ロボットの話", reason="quality")], NOW)), ["媒体：A"])

    def test_old_votes_fade(self):
        table = score_votes([vote("bad", "ロボットの話", reason="topic", days=90)] * 5, NOW)
        self.assertEqual(keep_ratio(table["話題：ロボット・自動運転"]), 1)

    def test_trim_never_reaches_zero_and_keeps_unvoted_and_safety_news(self):
        table = score_votes([vote("bad", "ロボットの話", reason="topic")] * 20, NOW)
        robots = [article(n, f"ロボットの話{n}") for n in range(20)]
        others = [article(50, "天気の話"), article(51, "ロボットに脆弱性")]
        kept = trim_articles(robots + others, table)
        self.assertEqual([a["id"] for a in kept], ["0", "1", "2", "3", "4", "50", "51"])
        self.assertEqual(len(trim_articles(robots[:3], table)), 3)
        self.assertEqual(trim_articles(robots, {}), robots)

    def test_liked_topic_protects_article_and_marks_candidate(self):
        table = score_votes([vote("bad", "ロボットの話", reason="topic")] * 5 + [vote("good", "iPhoneの話", source="C")] * 3, NOW)
        self.assertEqual(judge("iPhoneとロボット", "B", table), "★好み")
        self.assertEqual(judge("ロボットの新作", "B", table), "▽不要が多い")
        self.assertEqual(judge("ロボットへの不正アクセス", "B", table), "")

    def test_memo_separates_fact_and_guess(self):
        votes = [vote("bad", "ロボットの話", reason="topic")] * 3
        memo = render_memo(votes, score_votes(votes, NOW), "", NOW)
        self.assertIn("## 事実：減らしている種類", memo)
        self.assertIn("ロボット・自動運転（良い0・不要3）", memo)
        self.assertIn("AIの推測", memo)

    def test_public_pages_do_not_contain_receiver_address(self):
        for page in (render_index([]), render_article_page([])):
            secured = add_security_meta(page)
            self.assertIn("connect-src &#x27;self&#x27; https://*.workers.dev", secured)
            self.assertNotRegex(secured, r"https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev")


if __name__ == "__main__":
    unittest.main()
