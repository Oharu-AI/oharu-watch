"""特集ページ（Anthropicのレポート解説）をJSONから生成する。

本文は features/anthropic-rsi/*.json にあり、毎朝のニュース更新では変わらない。
JSONの文字列はすべてエスケープし、HTMLとしては扱わない。
"""

from __future__ import annotations

import json
import urllib.parse
from html import escape
from pathlib import Path
from typing import Any


FEATURE_PATH = Path("anthropic-rsi.html")
FEATURE_DIR = Path("features/anthropic-rsi")
REPORT_SLUGS = [
    "recursive-self-improvement",
    "ai-changing-ai-research",
    "acceleration-in-ai-capabilities",
]
REPORT_SHORT = {
    "recursive-self-improvement": "そもそも何が起きているのか",
    "ai-changing-ai-research": "社内の仕事はどこまで任されたか",
    "acceleration-in-ai-capabilities": "この先どれだけ速くなりうるか",
}
VIDEO_URL = "https://www.youtube.com/watch?v=7GJdL44AOfE"


def load_reports() -> list[dict[str, Any]]:
    return [json.loads((FEATURE_DIR / f"{slug}.json").read_text(encoding="utf-8")) for slug in REPORT_SLUGS]


def render_feature_page(reports: list[dict[str, Any]]) -> str:
    map_items = "\n".join(
        f"""<li><a href="#{escape(report['slug'])}"><span class="feature-map-no">{number:02d}</span>"""
        f"""<strong>{escape(report['title_ja'])}</strong>"""
        f"""<span class="feature-map-desc">{escape(REPORT_SHORT.get(report['slug'], ''))}</span></a></li>"""
        for number, report in enumerate(reports, start=1)
    )
    body = "\n".join(render_report(report, number) for number, report in enumerate(reports, start=1))
    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>特集：AIがAIを作る - OHARU WATCH</title>
  <meta name="description" content="Anthropicの「再帰的自己改善」に関する3本のレポートを、日本語でやさしく解説">
  <link rel="stylesheet" href="feature-base.css?v=20270102">
  <link rel="stylesheet" href="feature.css?v=20270102">
</head>
<body class="feature-page">
  <header class="site-header">
    <div class="signal-strip"><span>OHARU WATCH / DAILY INTELLIGENCE</span><span>AI &amp; APPLE NEWS</span></div>
    <div class="header-inner">
      <div class="brand-block">
        <a class="site-title" href="index.html">OHARU<i>/</i>WATCH</a>
        <span class="site-tagline">AIとAppleの重要ニュースを日本語で</span>
      </div>
      <nav class="category-nav" aria-label="カテゴリ">
        <a href="index.html#anthropic">Anthropic</a>
        <a href="index.html#openai">OpenAI</a>
        <a href="index.html#gemini">Gemini</a>
        <a href="index.html#ai-japan">AI（国内）</a>
        <a href="index.html#ai-global">AI（国外）</a>
        <a href="index.html#apple-official">Apple（公式）</a>
        <a href="index.html#apple-rumors">Apple（リーク）</a>
      </nav>
    </div>
  </header>

  <main class="feature-shell">
    <header class="feature-hero">
      <p class="feature-kicker">特集</p>
      <h1>AIがAIを作る</h1>
      <p class="feature-lead">AIが、自分より賢い次のAIを作る「再帰的自己改善」。Anthropicが公開した3本のレポートを、数字と限界も含めて日本語でやさしく読み解きます。</p>
      <p class="feature-meta">2027年1月2日作成 ／ きっかけ：<a href="{escape(VIDEO_URL)}" target="_blank" rel="noopener noreferrer">にゃんたのAIチャンネルの解説動画</a></p>
    </header>
    <section class="feature-notice">
      <p>このページは原文の翻訳ではなく、OHARU WATCHが内容を読んで書いた解説です。Anthropicの公式ページではありません。正確な表現や図は、各レポートの末尾にある原文でご確認ください。</p>
    </section>
    <nav class="feature-map" aria-label="3本のレポート">
      <ol>
{map_items}
      </ol>
    </nav>
{body}
    <p class="feature-back"><a href="index.html">トップへ戻る</a></p>
  </main>
</body>
</html>
"""


def render_report(report: dict[str, Any], number: int) -> str:
    slug = escape(report["slug"])
    dates = [f"公開 {format_day(report['published'])}"] if report.get("published") else []
    if report.get("updated"):
        dates.append(f"更新 {format_day(report['updated'])}")
    takeaways = "".join(f"<li>{escape(item)}</li>" for item in report["takeaways"])
    toc = "".join(
        f'<li><a href="#{slug}-{escape(section["id"])}">{escape(section["heading"])}</a></li>'
        for section in report["sections"]
    )
    sections = "\n".join(
        f'<section class="feature-section" id="{slug}-{escape(section["id"])}">\n'
        f'<h3>{escape(section["heading"])}</h3>\n'
        + "\n".join(render_block(block) for block in section["blocks"])
        + "\n</section>"
        for section in report["sections"]
    )
    return f"""
    <article class="feature-report" id="{slug}">
      <header class="feature-report-head">
        <p class="feature-report-no">REPORT {number:02d}</p>
        <h2>{escape(report['title_ja'])}</h2>
        <p class="feature-report-en" lang="en">{escape(report['title_en'])}</p>
        <p class="feature-report-meta">Anthropic ／ {escape(' ／ '.join(dates))}</p>
        <p class="feature-report-lead">{escape(report['lead'])}</p>
      </header>
      <section class="feature-takeaways"><h3>先に要点</h3><ul>{takeaways}</ul></section>
      <details class="feature-toc"><summary>このレポートの目次</summary><ol>{toc}</ol></details>
{sections}
      <p class="feature-source"><a href="{escape(source_url(report['url']))}" target="_blank" rel="noopener noreferrer">原文を読む（英語・Anthropic）</a></p>
    </article>"""


def render_block(block: dict[str, Any]) -> str:
    kind = block["type"]
    if kind == "p":
        return f"<p>{escape(block['text'])}</p>"
    if kind == "list":
        return '<ul class="feature-list">' + "".join(f"<li>{escape(item)}</li>" for item in block["items"]) + "</ul>"
    if kind == "stats":
        items = "".join(
            f"<div><dt>{escape(item['label'])}</dt><dd>{escape(str(item['value']))}</dd></div>" for item in block["items"]
        )
        return f'<dl class="feature-stats">{items}</dl>'
    if kind == "bars":
        return render_bars(block)
    if kind == "table":
        head = "".join(f'<th scope="col">{escape(column)}</th>' for column in block["columns"])
        rows = "".join(
            "<tr>"
            + "".join(
                f'<th scope="row">{escape(str(cell))}</th>' if index == 0 else f"<td>{escape(str(cell))}</td>"
                for index, cell in enumerate(row)
            )
            + "</tr>"
            for row in block["rows"]
        )
        title = escape(block["title"])
        return (
            f'<figure class="feature-table"><figcaption>{title}</figcaption>'
            f'<div class="feature-table-scroll" tabindex="0" role="region" aria-label="{title}">'
            f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div></figure>"
        )
    if kind == "term":
        return f'<aside class="feature-term"><strong>{escape(block["term"])}</strong><p>{escape(block["text"])}</p></aside>'
    if kind == "caution":
        return f'<aside class="feature-caution"><strong>注意</strong><p>{escape(block["text"])}</p></aside>'
    raise ValueError(f"未対応のブロックです: {kind}")


def render_bars(block: dict[str, Any]) -> str:
    maximum = float(block["max"])
    unit = escape(block.get("unit", ""))
    rows = []
    for item in block["items"]:
        value = float(item["value"])
        if not 0 <= value <= maximum:
            raise ValueError(f"棒グラフの値が範囲外です: {item}")
        rows.append(
            f'<li><span class="feature-bar-label">{escape(item["label"])}</span>'
            f'<span class="feature-bar-value">{value:g}{unit}</span>'
            '<svg class="feature-bar" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true">'
            '<rect class="feature-bar-track" width="100" height="4"/>'
            f'<rect class="feature-bar-fill" width="{value / maximum * 100:g}" height="4"/></svg></li>'
        )
    note = f'<p class="feature-note">{escape(block["note"])}</p>' if block.get("note") else ""
    return (
        f'<figure class="feature-bars"><figcaption>{escape(block["title"])}</figcaption>'
        f'<ul>{"".join(rows)}</ul>{note}</figure>'
    )


def source_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "www.anthropic.com":
        raise ValueError(f"原文URLが想定外です: {url}")
    return url


def format_day(value: str) -> str:
    year, month, day = value.split("-")
    return f"{int(year)}年{int(month)}月{int(day)}日"
