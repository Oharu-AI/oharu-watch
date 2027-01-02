"""「良い／不要」の記録から好みを集計し、不要が続く話題・媒体の記事を減らす（Macで動かす）。

  python3 preferences.py sync   記録を受け取り、好みのメモを更新する
  python3 preferences.py trim   articles.json から、不要が続く種類の記事を減らす（ゼロにはしない）

記録・好みのメモ・合言葉は個人のものなので、公開されるこのリポジトリには置かない。
置き場所は ~/.config/oharu-watch/config.json の api / read_key / prefs_dir で決める。
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

CONFIG_PATH = Path.home() / ".config/oharu-watch/config.json"
ARTICLES_PATH = Path("articles.json")
JST = ZoneInfo("Asia/Tokyo")
VOTES_FILE, MEMO_FILE, TREND_FILE = "記録.json", "好みのメモ.md", "傾向.md"
HALF_LIFE_DAYS = 30  # 古い記録ほど軽くする。30日で半分。
MIN_BAD = 3          # 「不要」がこの数に届くまでは減らさない。
KEEP_AT_LEAST = 3    # 減らす種類でも、新しい順にこの件数は必ず残す。
TREND_DAYS, TREND_MIN_VOTES = 7, 10
REASON_LABELS = {"": "理由なし", "topic": "話題に興味がない", "known": "もう知っている", "quality": "記事の質が悪い"}
# 安全・情報流出・期限・料金の知らせは、好みに関係なく減らさない。
PROTECTED_RE = re.compile(
    r"脆弱性|不正アクセス|流出|漏[えれ洩]|攻撃|詐欺|マルウェア|緊急|値上げ|値下げ|料金|価格改定|終了|廃止|サポート終了|期限"
    r"|breach|vulnerab|exploit|malware|hack|leaked data|price (?:hike|increase)|pricing|shut(?:s|ting)? down|discontinu|deprecat",
    re.I,
)
TOPICS = {
    "Claude・Anthropic": r"claude|anthropic|アンソロピック|クロード",
    "ChatGPT・OpenAI": r"chatgpt|openai|codex|gpt-?\d|sora|オープンAI",
    "Gemini・Google": r"gemini|google|グーグル|notebooklm",
    "Copilot・Microsoft": r"copilot|microsoft|マイクロソフト",
    "Grok・xAI": r"grok|\bxai\b|spacex",
    "Meta": r"\bmeta\b|メタ社|llama",
    "中国のAI": r"deepseek|qwen|alibaba|中国|china|chinese",
    "iPhone": r"iphone|アイフォン",
    "iOS・Appleの機能": r"\bios\b|ios ?\d|ipados|siri|apple intelligence|app store",
    "Mac": r"\bmac\b|macbook|macos|imac",
    "iPad": r"ipad",
    "Apple Watch・AirPods": r"apple watch|airpods|vision pro",
    "セール・割引": r"セール|割引|クーポン|オフ|deal|discount|% off|最安",
    "株価・投資": r"株価|投資|資金調達|上場|ipo\b|funding|valuation|stock|評価額",
    "法律・規制": r"規制|法案|法律|訴訟|提訴|著作権|lawsuit|regulat|\blaw\b|copyright|senate",
    "半導体・データセンター": r"半導体|nvidia|エヌビディア|gpu|チップ|データセンター|data cent",
    "企業の導入事例": r"導入|活用事例|業務効率|提携|協業|partner",
    "AIエージェント・開発": r"エージェント|agent|コーディング|coding|プログラミング|開発者|developer",
    "研究・性能比較": r"論文|ベンチマーク|benchmark|research|研究",
    "使い方・解説": r"使い方|入門|解説|比較|まとめ|how to|guide|tips",
    "リーク・うわさ": r"リーク|うわさ|噂|rumor|leak",
    "ロボット・自動運転": r"ロボット|robot|自動運転|self-driving|tesla",
    "セミナー・イベント": r"セミナー|ウェビナー|イベント|webinar|講座|カンファレンス",
}
TOPIC_RES = {name: re.compile(pattern, re.I) for name, pattern in TOPICS.items()}


def features(title: str, source: str) -> list[str]:
    found = [f"話題：{name}" for name, pattern in TOPIC_RES.items() if pattern.search(title)]
    return found + ([f"媒体：{source}"] if source else [])


def parse_time(value: Any) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.fromtimestamp(0, timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def score_votes(votes: list[dict[str, Any]], now: datetime) -> dict[str, dict[str, float]]:
    """話題・媒体ごとに、良い／不要の数と重みつきの合計を出す。"""
    table: dict[str, dict[str, float]] = defaultdict(lambda: {"good": 0, "bad": 0, "weight": 0.0})
    for vote in votes:
        kind, reason = vote.get("vote"), vote.get("reason", "")
        # 「もう知っている」は話題や媒体が嫌いという意味ではないので、減らす理由にしない。
        if kind not in {"good", "bad"} or reason == "known":
            continue
        age = max(0.0, (now - parse_time(vote.get("voted_at"))).total_seconds() / 86400)
        weight = 0.5 ** (age / HALF_LIFE_DAYS)
        names = features(str(vote.get("title", "")), str(vote.get("source", "")))
        topics = sum(name.startswith("話題：") for name in names) or 1
        for feature in names:
            is_source = feature.startswith("媒体：")
            if (reason == "topic" and is_source) or (reason == "quality" and not is_source):
                continue
            table[feature][kind] += 1
            # 「Claudeのセミナー」が不要でもClaude全体を嫌いとは限らないので、話題が複数なら重みを分ける。
            share = weight if is_source else weight / topics
            table[feature]["weight"] += share if kind == "good" else -share
    return dict(table)


def keep_ratio(entry: dict[str, float]) -> float:
    """1なら今までどおり。不要が3回以上で、良いを差し引いても2回ぶん以上多いときだけ減らす。"""
    if entry["bad"] < MIN_BAD or entry["weight"] > -2:
        return 1.0
    return 0.25 if entry["weight"] <= -6 else 0.5


def liked(entry: dict[str, float]) -> bool:
    return entry["good"] >= 3 and entry["weight"] >= 2


def judge(title: str, source: str, table: dict[str, dict[str, float]]) -> str:
    """候補一覧に付ける印。"""
    entries = [table[name] for name in features(title, source) if name in table]
    if any(liked(entry) for entry in entries):
        return "★好み"
    if any(keep_ratio(entry) < 1 for entry in entries) and not PROTECTED_RE.search(title):
        return "▽不要が多い"
    return ""


def trim_articles(articles: list[dict[str, Any]], table: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    """減らす種類の記事を、新しいものから決まった割合だけ残す。良いが多い種類や安全の知らせは残す。"""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for article in sorted(articles, key=lambda a: parse_time(a.get("published_at")), reverse=True):
        title = f"{article.get('title', '')} {article.get('original_title', '')}"
        if PROTECTED_RE.search(title):
            continue
        entries = {name: table[name] for name in features(title, str(article.get("source", ""))) if name in table}
        if any(liked(entry) for entry in entries.values()):
            continue
        reduced = [name for name, entry in entries.items() if keep_ratio(entry) < 1]
        if reduced:
            groups[min(reduced, key=lambda name: keep_ratio(table[name]))].append(article)
    dropped = set()
    for name, members in groups.items():
        keep = max(KEEP_AT_LEAST, round(len(members) * keep_ratio(table[name])))
        dropped.update(id(article) for article in members[keep:])
    return [article for article in articles if id(article) not in dropped]


def load_config() -> dict[str, str] | None:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_votes(config: dict[str, str] | None) -> list[dict[str, Any]]:
    try:
        return json.loads((Path(config["prefs_dir"]) / VOTES_FILE).read_text(encoding="utf-8")) if config else []
    except (OSError, ValueError, KeyError):
        return []


def current_table() -> dict[str, dict[str, float]]:
    return score_votes(load_votes(load_config()), datetime.now(timezone.utc))


def render_memo(votes: list[dict[str, Any]], table: dict[str, dict[str, float]], trend: str, now: datetime) -> str:
    def rows(names: list[str]) -> str:
        return "\n".join(
            f"- {name}（良い{table[name]['good']:.0f}・不要{table[name]['bad']:.0f}）" for name in names
        ) or "- まだなし"

    ordered = sorted(table, key=lambda name: table[name]["weight"])
    recent = "\n".join(
        f"- {parse_time(v.get('voted_at')).astimezone(JST):%Y-%m-%d} "
        f"{'良い' if v.get('vote') == 'good' else '不要（' + REASON_LABELS.get(v.get('reason', ''), '理由なし') + '）'}："
        f"{v.get('title')}（{v.get('source')}）"
        for v in sorted(votes, key=lambda v: str(v.get("voted_at")), reverse=True)[:60]
    ) or "- まだなし"
    good = sum(v.get("vote") == "good" for v in votes)
    return f"""# ニュースの好み（OHARU WATCH の「良い／不要」ボタンから）

更新：{now.astimezone(JST):%Y-%m-%d %H:%M}（毎朝、自動で作り直す。手で直しても消える）
これまでの記録：良い{good}件・不要{len(votes) - good}件。押さなかった記事は「今までどおり」で、好き嫌いの根拠にしない。

## 事実：増やしたい種類
{rows([name for name in reversed(ordered) if liked(table[name])])}

## 事実：減らしている種類（ゼロにはしない）
{rows([name for name in ordered if keep_ratio(table[name]) < 1])}

## AIの推測：読み取れる傾向（本人未確認）
{trend.strip() or 'まだなし（記録が10件たまったら書く）'}

## 事実：最近の記録（新しい順・60件まで）
{recent}
"""


def sync() -> int:
    config = load_config()
    if not config:
        print("好みの設定がないので、受け取りを省きます")
        return 0
    request = urllib.request.Request(
        config["api"], headers={"Authorization": f"Bearer {config['read_key']}", "User-Agent": "oharu-watch-sync"}
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        votes = json.loads(response.read())["votes"]
    now = datetime.now(timezone.utc)
    folder = Path(config["prefs_dir"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / VOTES_FILE).write_text(json.dumps(votes, ensure_ascii=False, indent=2), encoding="utf-8")
    trend_path = folder / TREND_FILE
    trend = trend_path.read_text(encoding="utf-8") if trend_path.exists() else ""
    (folder / MEMO_FILE).write_text(render_memo(votes, score_votes(votes, now), trend, now), encoding="utf-8")
    print(f"好みの記録 {len(votes)}件を受け取りました")
    written = datetime.fromtimestamp(trend_path.stat().st_mtime, timezone.utc) if trend else None
    fresh = sum(1 for v in votes if written is None or parse_time(v.get("voted_at")) > written)
    if fresh >= TREND_MIN_VOTES and (written is None or now - written >= timedelta(days=TREND_DAYS)):
        print(f"傾向の書き直しが必要です: {trend_path}")
    return 0


def trim() -> int:
    articles = json.loads(ARTICLES_PATH.read_text(encoding="utf-8"))
    kept = trim_articles(articles, current_table())
    if len(kept) < len(articles):
        ARTICLES_PATH.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"一覧 {len(articles)}件 → {len(kept)}件")
    return 0


if __name__ == "__main__":
    actions = {"sync": sync, "trim": trim}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(actions[sys.argv[1]]())
