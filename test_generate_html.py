import base64
import hashlib
import re
import unittest

from feature_page import load_reports, render_block, render_feature_page, source_url
from headlines import pick_featured
from updates_page import PRODUCTS, load_updates, official_url, render_update_page, update_path
from generate_html import (
    CATEGORIES,
    READER_SCRIPT,
    add_security_meta,
    article_image,
    render_article_page,
    render_category_section,
    render_index,
    render_recommendations,
    safe_image_url,
    useful_summary,
)


class SecurityMetaTest(unittest.TestCase):
    def test_csp_allows_only_the_pages_own_inline_scripts(self):
        script = "\n  console.log('ok');\n"
        page = f'<!doctype html><html><head>\n  <meta charset="utf-8">\n</head><body><script>{script}</script></body></html>'
        result = add_security_meta(page)

        digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn(f"script-src &#x27;sha256-{digest}&#x27;", result)
        self.assertIn("object-src &#x27;none&#x27;", result)
        self.assertIn("base-uri &#x27;none&#x27;", result)
        self.assertNotIn("unsafe-inline", result)
        self.assertNotIn("unsafe-eval", result)
        self.assertLess(result.index("Content-Security-Policy"), result.index("<script>"))

    def test_json_data_block_is_not_treated_as_executable_script(self):
        page = '<meta charset="utf-8"><script id="d" type="application/json">{}</script>'
        self.assertIn("script-src &#x27;none&#x27;", add_security_meta(page))


class ArticlePageInjectionTest(unittest.TestCase):
    def test_script_tags_in_article_text_cannot_break_out_of_the_data_block(self):
        evil = {
            "id": "x",
            "title": "</script><script>alert(1)</script><!--",
            "category": "AI最新情報（国内）",
            "article_body": "<script>alert(2)</script>",
            "url": "https://example.com/",
        }
        page = add_security_meta(render_article_page([evil]))
        # 実行されるインラインscriptは、ページ自身のもの1つだけ（記事由来のscriptが増えていない）。
        self.assertEqual(len(re.findall(r"<script>", page)), 1)
        self.assertEqual(len(re.findall(r"</script>", page)), 2)  # データ用 + ページ自身
        self.assertNotIn("</script><script>alert", page)


class ImageUrlTest(unittest.TestCase):
    def test_only_http_and_local_assets_are_allowed(self):
        self.assertEqual(safe_image_url("https://example.com/a.png"), "https://example.com/a.png")
        self.assertEqual(safe_image_url("assets/default-ai.png"), "assets/default-ai.png")
        for bad in ["javascript:alert(1)", "data:image/svg+xml,<svg onload=alert(1)>", "file:///etc/passwd", "//evil.example/x.png", ""]:
            self.assertEqual(safe_image_url(bad), "", bad)

    def test_unsafe_thumbnail_falls_back_to_category_default(self):
        article = {"category": "AI最新情報（国内）", "thumbnail_url": "javascript:alert(1)"}
        self.assertEqual(article_image(article), "assets/default-ai.png")


class NewspaperLayoutTest(unittest.TestCase):
    def article(self, number, **changes):
        base = {
            "id": f"a{number}",
            "title": f"記事の見出し{number}",
            "source": "Example",
            "category": "AI最新情報（国内）",
            "summary": "見出しとは違う内容が十分な長さで書かれている要約の文章です。",
            "published_at": "2027-01-02T00:00:00+00:00",
        }
        return {**base, **changes}

    def test_default_images_and_inline_styles_are_not_used(self):
        for page in (render_index([self.article(n) for n in range(40)]), render_article_page([self.article(1)])):
            self.assertNotIn("assets/default-", page.split('id="articles-data"')[0])
            self.assertNotIn("style=", page.split('id="articles-data"')[0])
            self.assertNotIn("onclick", page)

    def test_front_page_keeps_five_stories_and_real_photo(self):
        page = render_recommendations([self.article(n, thumbnail_url="https://example.com/a.jpg") for n in range(5)])
        self.assertEqual(page.count("data-read-id"), 5)
        self.assertEqual(page.count("<img"), 1)

    def test_summary_that_only_repeats_the_title_is_hidden(self):
        self.assertEqual(useful_summary(self.article(1, summary="記事の見出し1 Example")), "")
        self.assertEqual(useful_summary(self.article(1, summary="「別の題名」に関するニュースです。続きは元記事で確認できます。")), "")
        self.assertNotEqual(useful_summary(self.article(1)), "")


class TabOrderAndHeadlineTest(unittest.TestCase):
    ORDER = ["ai-japan", "ai-global", "anthropic", "openai", "gemini", "apple-official", "apple-rumors"]

    def article(self, name, title, category="AI最新情報（国内）", day=2):
        return {"id": name, "title": title, "category": category, "source": "Example", "published_at": f"2027-01-0{day}T00:00:00+00:00"}

    def test_tabs_and_sections_follow_the_requested_order(self):
        page = render_index([self.article("a", "見出し")])
        nav = page.split('class="category-nav"')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'href="#([^"]+)"', nav), self.ORDER)
        self.assertEqual(re.findall(r'<section class="category-section" id="([^"]+)"', page), self.ORDER)
        feature_nav = render_feature_page(load_reports()).split('class="category-nav"')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'href="index.html#([^"]+)"', feature_nav), self.ORDER)

    def test_relevant_stories_are_big_and_not_repeated(self):
        articles = [
            self.article("new", "ある企業の株価が上昇"),
            self.article("leak", "Claudeの会話が外部に流出", day=1),
            self.article("same", "Claudeの情報流出、別の媒体の記事", day=1),
            self.article("tips", "ChatGPTの使い方を解説", day=1),
        ]
        self.assertEqual([a["id"] for a, _ in pick_featured(articles)], ["leak", "tips"])
        section = render_category_section("AI最新情報（国内）", articles)
        self.assertEqual(section.count("is-big"), 2)
        self.assertEqual(sorted(re.findall(r'data-read-id="([^"]+)"', section)), ["leak", "new", "same", "tips"])

    def test_every_tab_with_news_has_a_big_headline(self):
        for category in CATEGORIES:
            self.assertEqual(render_category_section(category, [self.article("a", "関係のない話", category)]).count("is-big"), 1)
            self.assertNotIn("is-big", render_category_section(category, []))

    def test_sales_stock_and_old_news_are_not_featured(self):
        articles = [
            self.article("sale", "iPhoneケースが期間限定で値下げ", day=9),
            self.article("old", "Claudeの情報流出", day=1),
            self.article("use", "iPhoneの便利機能4選", day=8),
        ]
        self.assertEqual([a["id"] for a, _ in pick_featured(articles)], ["use"])


class AnthropicTagTest(unittest.TestCase):
    def test_tag_leads_to_every_report_on_the_feature_page(self):
        reports = load_reports()
        page = render_index([{"id": "a", "title": "見出し", "category": "AI最新情報（国内）"}])
        self.assertIn('<a href="#anthropic">Anthropic', page)
        section = page.split('id="anthropic"')[1].split("</section>")[0]
        feature = render_feature_page(reports)
        for report in reports:
            self.assertIn(f'href="anthropic-rsi.html#{report["slug"]}"', section)
            self.assertIn(f'id="{report["slug"]}"', feature)
        # ニュースではないので、好みの記録（良い／不要）の対象にしない。
        self.assertNotIn("data-read-id", section)
        self.assertIn('href="index.html#anthropic"', render_article_page([]))
        self.assertIn('href="index.html#anthropic"', feature)


class UpdatePagesTest(unittest.TestCase):
    def test_tags_lead_to_each_update_and_claude_code_comes_first(self):
        page = render_index([{"id": "a", "title": "見出し", "category": "AI最新情報（国内）"}])
        for slug, product in PRODUCTS.items():
            self.assertIn(f'<a href="#{product["anchor"]}">', page)
            section = page.split(f'id="{product["anchor"]}"')[1].split("</section>")[0]
            self.assertIn(f'href="{update_path(slug)}"', section)
            self.assertNotIn("data-read-id", section)
            self.assertIn(f'href="index.html#{product["anchor"]}"', render_article_page([]))
            self.assertIn(f'href="index.html#{product["anchor"]}"', render_feature_page(load_reports()))
        anthropic = page.split('id="anthropic"')[1].split("</section>")[0]
        self.assertLess(anthropic.index("update-claude-code.html"), anthropic.index("anthropic-rsi.html"))

    def test_update_pages_have_sources_and_working_anchors(self):
        for slug, update in load_updates().items():
            self.assertEqual(update["slug"], slug)
            page = add_security_meta(render_update_page(update, "", "style.css", READER_SCRIPT))
            ids = re.findall(r' id="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            for anchor in re.findall(r'href="#([^"]+)"', page):
                self.assertIn(anchor, ids)
            for section in update["sections"]:
                self.assertTrue(section["sources"], section["id"])
            self.assertNotIn(" style=", page)

    def test_only_official_sources_are_allowed(self):
        self.assertTrue(official_url("https://github.com/openai/codex/releases", "openai"))
        for bad in ["javascript:alert(1)", "http://openai.com/", "https://openai.com.evil.example/", "https://notopenai.com/", "https://github.com/someone/openai/"]:
            with self.assertRaises(ValueError, msg=bad):
                official_url(bad, "openai")

    def test_workflow_publishes_the_update_pages(self):
        with open(".github/workflows/update.yml", encoding="utf-8") as file:
            self.assertEqual(file.read().count("update-*.html"), 2)


class FeaturePageTest(unittest.TestCase):
    def test_feature_page_has_every_section_and_working_anchors(self):
        reports = load_reports()
        page = add_security_meta(render_feature_page(reports))
        self.assertEqual(page.count('<article class="feature-report"'), 3)
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        for anchor in re.findall(r'href="#([^"]+)"', page):
            self.assertIn(anchor, ids)
        # CSPで無効になるインラインの装飾やスクリプトを持ち込まない。
        self.assertNotIn("<script", page)
        self.assertNotIn(" style=", page)

    def test_feature_text_is_escaped(self):
        self.assertNotIn("<script>", render_block({"type": "p", "text": "<script>alert(1)</script>"}))

    def test_feature_rejects_unexpected_source_url(self):
        with self.assertRaises(ValueError):
            source_url("javascript:alert(1)")


if __name__ == "__main__":
    unittest.main()
