"""タブごとに、見出しを大きくする記事を選ぶ。

読む人が使っている製品（digest_rules.md の「主に見る製品」）と、暮らしや作業に響く内容かどうかを題名で判定する。
このファイルは公開されるので、製品名と記事の種類だけを書く。個人の事情や「良い／不要」の記録は書かない。
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any

FEATURED_PER_TAB = 3
MIN_SCORE = 6
FRESH_DAYS = 3  # タブの一番新しい記事からこの日数より古いものは、大きくしない。

# 上から順に調べ、最初に当たったものを見出しの上の札に使う。
PRODUCTS = {
    "AI録音・文字起こし": r"plaud|プラウド|文字起こし|macwhisper|ボイスレコーダー|ai recorder|transcri(?:be|ption)",
    "Claude": r"claude|クロード|anthropic|アン[スソ]ロピック",
    "ChatGPT・Codex": r"chatgpt|(?<![a-z])codex(?![a-z])|(?<![a-z])gpt-?\d|openai",
    "Gemini": r"gemini|notebooklm",
    "iPhone": r"iphone|(?<![a-z])ios(?![a-z])|アイフォン|airpods|siri",
    "Mac": r"(?<![a-z])mac(?:book|os)?(?![a-z])",
}
# 札の名前: (点数, 題名の言葉)
CONCERNS = {
    "安全": (4, r"脆弱性|不正アクセス|流出|漏[えれ洩]|誤送信|無断|攻撃|詐欺|マルウェア|プライバシー|同意を得ず|情報(?:を|の)?収集|意図せず|ハッカー|感染|悪用|狙う|注意喚起|breach|hack|vulnerab|exploit|malware|privacy|security (?:flaw|update)"),
    "料金・期限": (4, r"値上げ|値下げ|料金|価格改定|2倍に|終了|廃止|期限|失われます|打ち切|不可に|price (?:hike|increase)|pricing|discontinu|deprecat|shut(?:s|ting)? down|losing"),
    "新機能": (3, r"新機能|新モデル|アップデート|提供開始|配信開始|可能に|使えるように|未公開の変更点|ベータ|new feature|rolls? out|(?<![a-z])beta"),
    "使い方": (3, r"使い方|使い分け|使いこなし|便利機能|活用術|ノウハウ|方法|手順|設定|入門|ガイド|コツ|how to|guide|tips"),
}
# 会社どうしの争い・株価・宣伝など、使い方に響きにくい話。
LESS_RE = re.compile(
    r"株(?!式会社)|ipo\b|評価額|資金調達|億ドル|兆円|売上|相場|投資|訴訟|法廷|集団訴訟|マスク|grok|コード(?:が|盗難|流出|窃|侵害)|コードを盗|ソースが|サイバー攻撃|musk|spacex|スペースx|予測|大予想|トレンド|振り返る|総括|ランキング"
    r"|セミナー|ウェビナー|登壇|出演|採択|セール|クーポン|割引|期間限定|無料券|最安|キャンペーン|初売り|% ?off|％オフ|\bdeals?\b|discount|shares|stock|funding|valuation|lawsuit|webinar",
    re.I,
)
PRODUCT_RES = {name: re.compile(pattern, re.I) for name, pattern in PRODUCTS.items()}
CONCERN_RES = {name: (points, re.compile(pattern, re.I)) for name, (points, pattern) in CONCERNS.items()}


def find_product(text: str) -> str:
    return next((name for name, pattern in PRODUCT_RES.items() if pattern.search(text)), "")


# 自動翻訳が会社名を普通の言葉に訳してしまった見出し。大きく出すと目立つので、同じ内容なら別の記事を優先する。
BAD_NAMES_RE = re.compile(r"クロード|プラウド|人類の")


def url_words(article: dict[str, Any]) -> str:
    """元記事のURLの末尾。英語の題名がそのまま入っていることが多く、誤訳で消えた製品名を拾える。"""
    parsed = urllib.parse.urlsplit(str(article.get("url", "")))
    return "" if parsed.netloc == "news.google.com" else parsed.path.replace("-", " ")


def judge(article: dict[str, Any]) -> tuple[int, str, str]:
    """(点数, 製品, 記事の種類)。製品と種類の両方に当たり、響きにくい話でないものが高い点になる。"""
    text = f"{article.get('title', '')} {article.get('original_title') or ''}"
    product = find_product(text) or find_product(url_words(article))
    concern, points = next(((name, p) for name, (p, pattern) in CONCERN_RES.items() if pattern.search(text)), ("", 0))
    score = (4 if product else 0) + points - (6 if LESS_RE.search(text) else 0) - (1 if BAD_NAMES_RE.search(text) else 0)
    return score, product, concern


def published(article: dict[str, Any]) -> datetime:
    try:
        value = datetime.fromisoformat(str(article.get("published_at", "")).replace("Z", "+00:00"))
    except ValueError:
        return datetime.fromtimestamp(0, timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def pick_featured(articles: list[dict[str, Any]], limit: int = FEATURED_PER_TAB) -> list[tuple[dict[str, Any], str]]:
    """1つのタブの記事から、大きくする記事と札を返す。記事があるタブでは必ず1件以上返す。"""
    if not articles:
        return []
    newest = max(published(article) for article in articles)
    fresh = [article for article in articles if newest - published(article) <= timedelta(days=FRESH_DAYS)]
    ranked = sorted(((judge(article), article) for article in fresh), key=lambda pair: (pair[0][0], published(pair[1])), reverse=True)
    chosen: list[tuple[dict[str, Any], str]] = []
    seen: set[tuple[str, str]] = set()
    for (score, product, concern), article in ranked:
        # 同じ製品の同じ種類の話は1件だけ（同じ出来事の記事が並ぶのを防ぐ）。
        if score < MIN_SCORE or (product, concern) in seen:
            continue
        seen.add((product, concern))
        chosen.append((article, f"{product} ・ {concern}"))
        if len(chosen) == limit:
            break
    if not chosen:
        (_, product, concern), article = ranked[0]
        chosen = [(article, " ・ ".join(filter(None, [product, concern])) or "注目")]
    return chosen
