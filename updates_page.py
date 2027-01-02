"""AI製品の最新バージョン解説（Claude Code・OpenAI・Gemini）をJSONから生成する。

本文は features/updates/*.json にあり、毎朝のニュース更新では変わらない。
JSONの文字列はすべてエスケープし、HTMLとしては扱わない。
"""

from __future__ import annotations

import json
import urllib.parse
from html import escape
from pathlib import Path
from typing import Any

from feature_page import format_day, render_block

UPDATE_DIR = Path("features/updates")
# anchor は一覧ページのタグの飛び先。hosts は出典として認める公式サイト（サブドメインを含む）。
PRODUCTS: dict[str, dict[str, Any]] = {
    "claude-code": {
        "name": "Claude Code",
        "company": "Anthropic",
        "anchor": "anthropic",
        "hosts": ["anthropic.com", "claude.com"],
        "paths": ["github.com/anthropics/", "registry.npmjs.org/@anthropic-ai/"],
    },
    "openai": {
        "name": "OpenAI",
        "company": "OpenAI",
        "anchor": "openai",
        "hosts": ["openai.com", "chatgpt.com"],
        "paths": ["github.com/openai/", "registry.npmjs.org/@openai/"],
    },
    "gemini": {
        "name": "Gemini",
        "company": "Google",
        "anchor": "gemini",
        "hosts": ["google.com", "google.dev", "blog.google", "gemini.google", "deepmind.google", "antigravity.google", "googleblog.com"],
        "paths": ["github.com/google-gemini/", "registry.npmjs.org/@google/"],
    },
}


def update_path(slug: str) -> Path:
    return Path(f"update-{slug}.html")


def load_updates() -> dict[str, dict[str, Any]]:
    return {slug: json.loads((UPDATE_DIR / f"{slug}.json").read_text(encoding="utf-8")) for slug in PRODUCTS}


def official_url(url: str, slug: str) -> str:
    """出典は、その会社の公式サイトと公式の配布元だけを認める。"""
    parsed = urllib.parse.urlsplit(url)
    product = PRODUCTS[slug]
    host_ok = any(parsed.netloc == host or parsed.netloc.endswith("." + host) for host in product["hosts"])
    path_ok = any((parsed.netloc + parsed.path + "/").startswith(path) for path in product["paths"])
    if parsed.scheme != "https" or not (host_ok or path_ok):
        raise ValueError(f"公式以外の出典です: {url}")
    return url


def render_update_panel(update: dict[str, Any]) -> str:
    """一覧ページに置く要約。ニュースではないため「良い／不要」と既読（data-read-id）は付けない。"""
    product = PRODUCTS[update["slug"]]
    link = update_path(update["slug"])
    takeaways = "".join(f"<li>{escape(item)}</li>" for item in update["takeaways"])
    return f"""
      <article class="update-panel">
        <div>
          <p class="kicker">{escape(product['name'])} 最新：{escape(update['version'])}（{escape(format_day(update['published']))}公開）</p>
          <h3><a href="{link}">{escape(update['title_ja'])}</a></h3>
          <p class="story-summary">{escape(update['lead'])}</p>
          <p class="story-meta"><span>公式情報の要約</span><span>{escape(format_day(update['checked']))}に確認</span><a href="{link}">くわしく読む →</a></p>
        </div>
        <ul class="update-points">{takeaways}</ul>
      </article>"""


def render_update_section(update: dict[str, Any]) -> str:
    product = PRODUCTS[update["slug"]]
    return f"""
    <section class="category-section" id="{product['anchor']}">
      <div class="section-heading"><h2>{escape(product['name'])}（最新バージョンの要約）</h2><span>{escape(format_day(update['checked']))}時点</span></div>{render_update_panel(update)}
    </section>"""


def render_update_page(update: dict[str, Any], header: str, style_href: str, script: str) -> str:
    slug = update["slug"]
    product = PRODUCTS[slug]
    takeaways = "".join(f"<li>{escape(item)}</li>" for item in update["takeaways"])
    toc = "".join(f'<li><a href="#{escape(s["id"])}">{escape(s["heading"])}</a></li>' for s in update["sections"])
    sections = "\n".join(render_update_detail(section, slug) for section in update["sections"])
    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(product['name'])}の最新バージョン - OHARU WATCH</title>
  <meta name="description" content="{escape(update['lead'])}">
  <link rel="stylesheet" href="{style_href}">
</head>
<body>
  {header}

  <main class="detail-shell update-page">
    <a class="back-link" href="index.html#{product['anchor']}">← 一覧に戻る</a>
    <div class="meta-row"><span class="category-label">{escape(product['name'])}</span><span>最新：{escape(update['version'])}</span><span>{escape(format_day(update['published']))}公開</span></div>
    <h1 class="detail-title">{escape(update['title_ja'])}</h1>
    <p class="update-lead">{escape(update['lead'])}</p>
    <p class="update-notice">{escape(format_day(update['checked']))}に{escape(product['company'])}の公式情報を読んで、OHARU WATCHが日本語で要約したものです。原文の全訳や公式ページではありません。その後の変更は反映されていないことがあるので、正確な内容は各節の出典でご確認ください。</p>
    <section class="detail-block"><h2>先に要点</h2><ul class="point-list">{takeaways}</ul></section>
    <nav class="update-toc" aria-label="目次"><h2>目次</h2><ol>{toc}</ol></nav>
{sections}
    <p><a class="source-link" href="{escape(official_url(update['url'], slug))}" target="_blank" rel="noopener noreferrer">公式ページを読む（英語・{escape(product['company'])}）</a></p>
  </main>
  <script>{script}</script>
</body>
</html>
"""


def render_update_detail(section: dict[str, Any], slug: str) -> str:
    blocks = "\n".join(render_block(block) for block in section["blocks"])
    sources = "".join(
        f'<li><a href="{escape(official_url(source["url"], slug))}" target="_blank" rel="noopener noreferrer">{escape(source["label"])}</a></li>'
        for source in section["sources"]
    )
    return f"""    <section class="update-section" id="{escape(section['id'])}">
      <h2>{escape(section['heading'])}</h2>
{blocks}
      <details class="update-sources"><summary>この節の出典（{len(section['sources'])}件）</summary><ul>{sources}</ul></details>
    </section>"""
