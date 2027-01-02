"""Generate the static OHARU WATCH pages."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from digest import load_digest, render_digest
from feature_page import FEATURE_PATH, format_day, load_reports, render_feature_page
from headlines import pick_featured
from updates_page import load_updates, render_update_page, render_update_panel, render_update_section, update_path

ARTICLES_PATH = Path("articles.json")
INDEX_PATH = Path("index.html")
ARTICLE_PATH = Path("article.html")
JST = ZoneInfo("Asia/Tokyo")
CATEGORIES = [
    "AI最新情報（国内）",
    "AI最新情報（国外）",
    "Apple（最新公式）",
    "Apple（リーク情報）",
]
STYLE_HREF = "style.css?v=20270103-headlines"
EXCLUDED_KEYWORDS = ["deepmind"]
# 「良い／不要」の送り先。実際のURLと合言葉は公開ページに書かず、本人の専用リンクからスマホに保存する。
VOTE_HOSTS = "https://*.workers.dev"
VOTE_API_PATTERN = r"^https:\/\/[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev\/votes$"
INITIAL_CATEGORY_ARTICLES = 30
LOAD_MORE_STEP = 20
MAX_CATEGORY_ARTICLES = 100
CATEGORY_DEFAULT_IMAGES = {
    "AI最新情報（国内）": "assets/default-ai.png",
    "AI最新情報（国外）": "assets/default-ai.png",
    "Apple（最新公式）": "assets/default-apple.png",
    "Apple（リーク情報）": "assets/default-apple.png",
}


def main() -> int:
    articles = load_articles()
    # CSPのハッシュは最終的な出力文字列から計算するため、整形(clean_output)の後に付ける。
    INDEX_PATH.write_text(add_security_meta(clean_output(render_index(articles))), encoding="utf-8")
    ARTICLE_PATH.write_text(add_security_meta(clean_output(render_article_page(articles))), encoding="utf-8")
    FEATURE_PATH.write_text(add_security_meta(clean_output(render_feature_page(load_reports()))), encoding="utf-8")
    header = render_header(count_by_category(articles), edition_label(datetime.now(JST)), "index.html")
    for slug, update in load_updates().items():
        page = render_update_page(update, header, STYLE_HREF, READER_SCRIPT)
        update_path(slug).write_text(add_security_meta(clean_output(page)), encoding="utf-8")
    print(f"Generated {INDEX_PATH}, {ARTICLE_PATH}, {FEATURE_PATH} and update pages with {len(articles)} articles.")
    return 0


def clean_output(markup: str) -> str:
    return "\n".join(line.rstrip() for line in markup.splitlines()) + "\n"


# 属性なしの <script>…</script>（=実行されるインライン<script>）だけを対象にする。
# データ用の <script type="application/json"> は属性があるので対象外。
INLINE_SCRIPT_RE = re.compile(r"<script>(.*?)</script>", re.S)


def add_security_meta(markup: str) -> str:
    """Content-Security-Policy を <meta> で付ける（GitHub Pagesは応答ヘッダを変えられないため）。

    ページ内のインラインscriptをSHA-256ハッシュで許可し、それ以外のscript実行・
    外部への通信・外部フォーム送信・<base>の書き換え・プラグイン埋め込みを禁止する。
    万一記事データ経由で<script>が混入しても実行されない（多層防御）。
    画像は外部サイトのサムネイルを表示するため https: を許可し、http: は自動でhttpsへ引き上げる。
    """
    hashes = [
        "'sha256-" + base64.b64encode(hashlib.sha256(match.group(1).encode("utf-8")).digest()).decode("ascii") + "'"
        for match in INLINE_SCRIPT_RE.finditer(markup)
    ]
    policy = "; ".join(
        [
            "default-src 'none'",
            "script-src " + (" ".join(hashes) or "'none'"),
            "style-src 'self'",
            "img-src 'self' https: data:",
            f"connect-src 'self' {VOTE_HOSTS}",
            "base-uri 'none'",
            "form-action 'none'",
            "object-src 'none'",
            "upgrade-insecure-requests",
        ]
    )
    meta = f'<meta http-equiv="Content-Security-Policy" content="{escape(policy)}">'
    return markup.replace('<meta charset="utf-8">', f'<meta charset="utf-8">\n  {meta}', 1)


def safe_image_url(url: Any) -> str:
    """画像URLは http(s) か 自サイトの assets/ だけ許可する。それ以外は空文字。"""
    text = str(url or "").strip()
    if not text:
        return ""
    parsed = urllib.parse.urlsplit(text)
    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"} and parsed.netloc:
        return text
    if not scheme and text.startswith("assets/"):
        return text
    return ""


def load_articles() -> list[dict[str, Any]]:
    if not ARTICLES_PATH.exists():
        return []
    data = json.loads(ARTICLES_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return []
    filtered_articles = []
    for article in data:
        normalized_article = dict(article)
        normalized_article["category"] = normalize_category(normalized_article)
        # 自動翻訳が録音機のPlaudを人名にしてしまうので、元記事のURLで確かめて直す。
        if "plaud" in str(normalized_article.get("url", "")).lower():
            normalized_article["title"] = re.sub(r"プラウド氏?", "Plaud", str(normalized_article.get("title", "")))
        if normalized_article.get("category") in CATEGORIES and not contains_excluded_keyword(normalized_article):
            filtered_articles.append(normalized_article)
    return sorted(filtered_articles, key=lambda article: parse_datetime(article.get("published_at", "")), reverse=True)


def normalize_category(article: dict[str, Any]) -> str:
    """旧2カテゴリの記事を、現在の4カテゴリの表示先へ振り分ける。"""
    category = str(article.get("category", ""))
    if category in CATEGORIES:
        return category
    if category == "Apple":
        source = str(article.get("source", ""))
        url = str(article.get("url", ""))
        return "Apple（最新公式）" if source.startswith("Apple ") or "apple.com/" in url else "Apple（リーク情報）"
    if category == "AI":
        source = str(article.get("source", ""))
        url = str(article.get("url", ""))
        domestic_sources = {"AIsmiley AIニュース", "AINOW", "ITmedia AI+", "Ledge.ai", "Sakana AI", "CyberAgent AI Lab"}
        return "AI最新情報（国内）" if source in domestic_sources or ".jp" in url else "AI最新情報（国外）"
    return category


def contains_excluded_keyword(article: dict[str, Any]) -> bool:
    haystack = " ".join(
        str(article.get(key, ""))
        for key in ["title", "description", "summary", "article_body", "source", "url"]
    ).lower()
    return any(keyword in haystack for keyword in EXCLUDED_KEYWORDS)


def render_header(counts: dict[str, int], edition: str, home: str = "") -> str:
    """新聞の題字。home は一覧以外のページから一覧へ戻るときの接頭辞（index.html）。"""
    labels = {
        "AI最新情報（国内）": "AI（国内）",
        "AI最新情報（国外）": "AI（国外）",
        "Apple（最新公式）": "Apple（公式）",
        "Apple（リーク情報）": "Apple（リーク）",
    }
    # 並びは本人の指定：国内 → 国外 → AI3社 → Apple公式 → リーク（render_index と同じ）。
    items = [(category_anchor(category), labels[category], counts.get(category, 0)) for category in CATEGORIES]
    # 公式情報の解説。Anthropicはレポート解説とClaude Codeの最新更新を合わせた数。
    guides = [("anthropic", "Anthropic", len(load_reports()) + 1), ("openai", "OpenAI", 1), ("gemini", "Gemini", 1)]
    links = "\n".join(
        f'        <a href="{home}#{anchor}">{escape(label)}<span class="nav-count">{count}</span></a>'
        for anchor, label, count in items[:2] + guides + items[2:]
    )
    return f"""<header class="site-header">
    <div class="edition-bar">
      <p><span>{escape(edition)}</span><span>個人朝刊版</span></p>
      <div class="font-size" role="group" aria-label="文字の大きさ">
        <button type="button" data-size="sm" aria-pressed="false">小</button>
        <button type="button" data-size="md" aria-pressed="true">中</button>
        <button type="button" data-size="lg" aria-pressed="false">大</button>
      </div>
    </div>
    <div class="masthead">
      <div class="brand">
        <a class="site-title" href="index.html">OHARU WATCH</a>
        <span class="brand-badge">AI &amp; APPLE</span>
      </div>
      <nav class="category-nav" aria-label="カテゴリ">
{links}
      </nav>
    </div>
  </header>"""


def count_by_category(articles: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for article in articles:
        counts[article.get("category", "その他")] += 1
    return counts


def edition_label(now: datetime) -> str:
    return f"{now.year}年{now.month}月{now.day}日（{'月火水木金土日'[now.weekday()]}） 更新 {now:%H:%M}"


def render_index(articles: list[dict[str, Any]]) -> str:
    # 「今朝の10本」がある日は「今日の注目」の代わりに出す。無い日・古い日は従来どおり。
    digest = load_digest()
    recommended_articles = [] if digest else select_recommended_articles(articles)
    recommended_ids = {article.get("id") for article in recommended_articles}
    regular_grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for article in articles:
        if article.get("id") not in recommended_ids:
            regular_grouped[article.get("category", "その他")].append(article)
    sections = [render_category_section(category, regular_grouped.get(category, [])) for category in CATEGORIES]

    if not articles:
        main_content = """
    <section class="empty-state">
      <h2>記事はまだありません</h2>
      <p>GitHub Actionsの初回更新が完了すると、ここにOHARU WATCHの記事が並びます。</p>
    </section>"""
    else:
        updates = load_updates()
        top_section = render_digest(digest) if digest else render_recommendations(recommended_articles)
        main_content = f"""
    {top_section}
    {"".join(sections[:2])}
    {render_anthropic_section(load_reports(), updates["claude-code"])}
    {render_update_section(updates["openai"])}
    {render_update_section(updates["gemini"])}
    {"".join(sections[2:])}"""

    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>OHARU WATCH</title>
  <meta name="description" content="興味のあるニュースだけを自動収集する個人用ニュースダッシュボード">
  <link rel="stylesheet" href="{STYLE_HREF}">
</head>
<body>
  {render_header(count_by_category(articles), edition_label(datetime.now(JST)))}

  <main class="page-shell">
    <a class="feature-banner" href="{FEATURE_PATH}">
      <span class="feature-banner-label">特集</span>
      <strong>AIがAIを作る</strong>
      <span class="feature-banner-text">Anthropicの3本のレポートをやさしく解説</span>
    </a>
    {main_content}
  </main>
  {render_index_script()}
</body>
</html>
"""


def select_recommended_articles(articles: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """おすすめは重要度を優先し、同点なら新しい記事を選ぶ。"""
    return sorted(
        articles,
        key=lambda article: (
            int(article.get("importance", 0) or 0),
            parse_datetime(article.get("published_at", "")),
        ),
        reverse=True,
    )[:limit]


def render_recommendations(articles: list[dict[str, Any]]) -> str:
    if not articles:
        return ""
    lead = articles[0]
    link = f"article.html?id={escape(lead.get('id', ''))}"
    # 既定画像のくり返しを避けるため、元記事の画像があるときだけ載せる。
    photo = article_image(lead)
    image = "" if photo == category_default_image(lead) else f'<img class="lead-image" src="{escape(photo)}" alt="" decoding="async">'
    summary = useful_summary(lead)
    columns = "\n".join(
        f'<div class="front-col">{"".join(render_list_item(article) for article in column)}</div>'
        for column in (articles[1:3], articles[3:5])
        if column
    )
    return f"""
    <section class="front" aria-labelledby="front-title">
      <div class="section-heading"><h2 id="front-title">今日の注目</h2><span>TOP {len(articles)}</span></div>
      <div class="front-grid">
        <div class="front-col front-lead">
          <article class="story" data-read-id="{escape(lead.get('id', ''))}">
            <p class="kicker">■ 一面トップ ・ {escape(lead.get('category', ''))}</p>
            <h3><a href="{link}">{escape(lead.get('title', ''))}</a></h3>
            {image}
            {f'<p class="story-summary">{escape(summary)}</p>' if summary else ''}
            <p class="story-meta"><span>{escape(lead.get('source', ''))}</span><time>{escape(format_date(lead.get('published_at', '')))}</time><a href="{link}">記事を読む →</a></p>
          </article>
        </div>
        {columns}
      </div>
    </section>"""


def render_list_item(article: dict[str, Any], hidden: bool = False) -> str:
    summary = useful_summary(article)
    return f"""
        <article class="article-card" data-read-id="{escape(article.get('id', ''))}"{' hidden' if hidden else ''}>
          <h3><a href="article.html?id={escape(article.get('id', ''))}">{escape(article.get('title', ''))}</a></h3>
          {f'<p class="story-summary">{escape(summary)}</p>' if summary else ''}
          <p class="story-meta"><span>{escape(article.get('source', ''))}</span><time>{escape(format_date(article.get('published_at', '')))}</time></p>
        </article>"""


def useful_summary(article: dict[str, Any]) -> str:
    """題名と媒体名をくり返しただけの要約や、本文が無いときの定型文は出さない。"""
    summary = display_summary(article)
    if re.search(r"に関する(?:国外)?ニュースです。続きは元記事", summary):
        return ""

    def letters(text: Any) -> str:
        return re.sub(r"[\W_]+", "", str(text or "")).lower()

    rest = letters(summary)
    for known in (article.get("title"), article.get("original_title"), article.get("source")):
        if letters(known):
            rest = rest.replace(letters(known), "")
    return summary if len(rest) >= 15 else ""


def render_big_story(article: dict[str, Any], label: str) -> str:
    summary = useful_summary(article)
    return f"""
        <article class="story is-big" data-read-id="{escape(article.get('id', ''))}">
          <p class="kicker">■ {escape(label)}</p>
          <h3><a href="article.html?id={escape(article.get('id', ''))}">{escape(article.get('title', ''))}</a></h3>
          {f'<p class="story-summary">{escape(summary)}</p>' if summary else ''}
          <p class="story-meta"><span>{escape(article.get('source', ''))}</span><time>{escape(format_date(article.get('published_at', '')))}</time></p>
        </article>"""


def render_category_section(category: str, articles: list[dict[str, Any]]) -> str:
    anchor = category_anchor(category)
    # 読む人に関係のある記事を、見出しを大きくしてタブの先頭に置く。残りは今までどおり新しい順。
    featured = pick_featured(articles)
    featured_ids = {id(article) for article, _ in featured}
    big = "".join(render_big_story(article, label) for article, label in featured)
    headlines = f'<div class="tab-headlines">{big}\n      </div>' if big else ""
    displayed_articles = [a for a in articles if id(a) not in featured_ids][: MAX_CATEGORY_ARTICLES - len(featured)]
    items = "\n".join(
        render_list_item(article, hidden=index >= INITIAL_CATEGORY_ARTICLES)
        for index, article in enumerate(displayed_articles)
    )
    if not items and not featured:
        items = '<p class="muted">このカテゴリの記事はまだありません。</p>'
    if len(articles) > MAX_CATEGORY_ARTICLES:
        count_label = f"{MAX_CATEGORY_ARTICLES}件表示（全{len(articles)}件）"
    else:
        count_label = f"{len(articles)}件"
    hidden_count = max(0, len(displayed_articles) - INITIAL_CATEGORY_ARTICLES)
    load_more = ""
    if hidden_count:
        load_more = f"""
      <div class="load-more-wrap">
        <button class="load-more" type="button" data-target="{anchor}-list" data-step="{LOAD_MORE_STEP}" aria-controls="{anchor}-list">さらに{min(LOAD_MORE_STEP, hidden_count)}件表示</button>
      </div>"""
    return f"""
    <section class="category-section" id="{anchor}">
      <div class="section-heading"><h2>{escape(category)}</h2><span>{escape(count_label)}</span></div>
      {headlines}
      <div class="article-list" id="{anchor}-list">{items}
      </div>{load_more}
    </section>"""


def render_anthropic_section(reports: list[dict[str, Any]], claude_code: dict[str, Any]) -> str:
    """先頭にClaude Codeの最新更新、続けてAnthropic公式記事の日本語解説。ニュースではないため「良い／不要」と既読（data-read-id）は付けない。"""
    items = "".join(
        f"""
        <article class="article-card">
          <h3><a href="{FEATURE_PATH}#{escape(report['slug'])}">{escape(report['title_ja'])}</a></h3>
          <p class="story-summary">{escape(report['lead'])}</p>
          <p class="story-meta"><span>Anthropic公式記事の解説</span><time>{escape(format_day(report['published']))}</time></p>
        </article>"""
        for report in sorted(reports, key=lambda report: report["published"], reverse=True)
    )
    return f"""
    <section class="category-section" id="anthropic">
      <div class="section-heading"><h2>Anthropic（最新更新と公式記事の解説）</h2><span>{len(reports) + 1}件</span></div>{render_update_panel(claude_code)}
      <div class="article-list">{items}
      </div>
    </section>"""


def article_image(article: dict[str, Any]) -> str:
    return safe_image_url(article.get("thumbnail_url")) or CATEGORY_DEFAULT_IMAGES.get(article.get("category", ""), "")


def category_default_image(article: dict[str, Any]) -> str:
    return CATEGORY_DEFAULT_IMAGES.get(str(article.get("category", "")), "")


def display_summary(article: dict[str, Any]) -> str:
    summary = str(article.get("summary", ""))
    if summary.count("�") >= 3:
        return "本文の文字コードを確認中です。内容は元記事でご覧いただけます。"
    return summary


# 一覧と記事詳細で共通。保存が使えない環境（プライベート閲覧など）でも表示は止めない。
READER_SCRIPT = """
    const store = {
      get(key) { try { return localStorage.getItem(key); } catch (error) { return null; } },
      set(key, value) { try { localStorage.setItem(key, value); } catch (error) { /* 保存できなくても読める */ } }
    };

    const sizeButtons = document.querySelectorAll(".font-size button");
    function applySize(size) {
      document.documentElement.dataset.fontSize = size;
      sizeButtons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.size === size)));
    }
    const savedSize = store.get("oharu-font-size");
    applySize(["sm", "md", "lg"].includes(savedSize) ? savedSize : "md");
    sizeButtons.forEach((button) => button.addEventListener("click", () => {
      applySize(button.dataset.size);
      store.set("oharu-font-size", button.dataset.size);
    }));

    function readIds() {
      try {
        const ids = JSON.parse(store.get("oharu-read-ids") || "[]");
        return Array.isArray(ids) ? ids : [];
      } catch (error) {
        return [];
      }
    }
    function markRead(id) {
      if (id) store.set("oharu-read-ids", JSON.stringify([id, ...readIds().filter((item) => item !== id)].slice(0, 500)));
    }
"""


# 「良い／不要」ボタン。専用リンクを開いた端末にだけ出す。押した内容は端末に残し、電波が戻ったら送り直す。
VOTE_SCRIPT = """
    const VOTE_API = /__VOTE_API__/;
    const VOTE_REASONS = { topic: "話題に興味がない", known: "もう知っている", quality: "記事の質が悪い" };
    const voteViews = [];
    const voteAccess = readVoteAccess();
    let sendingVotes = false;

    function readVoteAccess() {
      const valid = (item) => Boolean(item) && VOTE_API.test(item.api) && /^[A-Za-z0-9_-]{32,64}$/.test(item.key);
      const given = new URLSearchParams(window.location.hash.slice(1));
      if (given.has("key")) {
        // 合言葉をアドレス欄に残さない。
        history.replaceState(null, "", window.location.pathname + window.location.search);
        const access = { api: given.get("api") || "", key: given.get("key") };
        if (valid(access)) store.set("oharu-vote-access", JSON.stringify(access));
      }
      try {
        const saved = JSON.parse(store.get("oharu-vote-access") || "null");
        return valid(saved) ? saved : null;
      } catch (error) {
        return null;
      }
    }

    function loadVotes() {
      try {
        const votes = JSON.parse(store.get("oharu-votes") || "{}");
        return votes && typeof votes === "object" && !Array.isArray(votes) ? votes : {};
      } catch (error) {
        return {};
      }
    }
    function saveVotes(votes) {
      const entries = Object.entries(votes).sort((a, b) => b[1].at - a[1].at);
      store.set("oharu-votes", JSON.stringify(Object.fromEntries(entries.filter((entry, index) => index < 500 || !entry[1].sent))));
    }

    function addVoteButtons(parent, info) {
      if (!voteAccess || !info.key || !info.title) return;
      const make = (tag, className, text) => {
        const node = document.createElement(tag);
        node.className = className;
        if (text) node.textContent = text;
        if (tag === "button") node.type = "button";
        return node;
      };
      const box = make("div", "vote");
      const reasons = make("div", "vote-reasons");
      const status = make("span", "vote-status");
      status.setAttribute("role", "status");
      const good = make("button", "vote-button", "良い");
      const bad = make("button", "vote-button", "不要");
      const reasonButtons = Object.entries(VOTE_REASONS).map(([name, label]) => {
        const button = make("button", "vote-button vote-reason", label);
        button.addEventListener("click", () => press("bad", current().reason === name ? "" : name));
        reasons.appendChild(button);
        return [name, button];
      });
      const current = () => loadVotes()[info.key] || { vote: "none", reason: "", sent: true };
      function press(vote, reason) {
        const votes = loadVotes();
        votes[info.key] = { ...info, vote, reason, at: Date.now(), sent: false };
        saveVotes(votes);
        show();
        sendVotes();
      }
      function show() {
        const now = current();
        good.setAttribute("aria-pressed", String(now.vote === "good"));
        bad.setAttribute("aria-pressed", String(now.vote === "bad"));
        reasons.hidden = now.vote !== "bad";
        reasonButtons.forEach(([name, button]) => button.setAttribute("aria-pressed", String(now.reason === name)));
        status.textContent = !now.sent ? (now.error || "送信待ち") : now.vote === "none" ? "" : "記録しました";
      }
      good.addEventListener("click", () => press(current().vote === "good" ? "none" : "good", ""));
      bad.addEventListener("click", () => press(current().vote === "bad" ? "none" : "bad", ""));
      box.append(good, bad, status, reasons);
      parent.appendChild(box);
      voteViews.push(show);
      show();
    }

    async function sendVotes() {
      if (!voteAccess || sendingVotes) return;
      sendingVotes = true;
      try {
        for (;;) {
          const next = Object.values(loadVotes()).find((item) => !item.sent);
          if (!next) break;
          const { key, vote, reason, title, source, category } = next;
          const response = await fetch(voteAccess.api, {
            method: "POST",
            keepalive: true,
            headers: { "Authorization": `Bearer ${voteAccess.key}`, "Content-Type": "application/json" },
            body: JSON.stringify({ key, vote, reason, title, source, category })
          });
          const votes = loadVotes();
          // 送っている間に押し直されていたら、新しいほうをもう一度送る。
          if (!votes[key] || votes[key].at !== next.at) continue;
          if (!response.ok) {
            votes[key].error = response.status === 401 ? "専用リンクを開き直してください" : "送れませんでした";
            saveVotes(votes);
            break;
          }
          if (vote === "none") delete votes[key];
          else { votes[key].sent = true; delete votes[key].error; }
          saveVotes(votes);
        }
      } catch (error) {
        // 電波がないとき。端末に残っているので、次に開いたときや電波が戻ったときに送る。
      } finally {
        sendingVotes = false;
        voteViews.forEach((show) => show());
      }
    }
    window.addEventListener("online", sendVotes);
    window.addEventListener("pageshow", () => { voteViews.forEach((show) => show()); sendVotes(); });
""".replace("__VOTE_API__", VOTE_API_PATTERN)


def render_index_script() -> str:
    return """<script>""" + READER_SCRIPT + VOTE_SCRIPT + """
    document.querySelectorAll("[data-read-id]").forEach((story) => addVoteButtons(story, {
      key: story.dataset.readId,
      title: story.querySelector("h3").textContent.trim(),
      source: (story.querySelector(".story-meta span") || { textContent: "" }).textContent.trim(),
      category: story.closest("section").querySelector("h2").textContent.trim()
    }));

    function showRead() {
      const ids = new Set(readIds());
      document.querySelectorAll("[data-read-id]").forEach((story) => story.classList.toggle("is-read", ids.has(story.dataset.readId)));
    }
    showRead();
    // 記事詳細から「戻る」で戻ったときは再読み込みされないことがあるため、表示のたびに付け直す。
    window.addEventListener("pageshow", showRead);
    document.querySelectorAll("[data-read-id] a").forEach((link) => link.addEventListener("click", () => {
      markRead(link.closest("[data-read-id]").dataset.readId);
      showRead();
    }));

    document.querySelectorAll(".lead-image").forEach((image) => image.addEventListener("error", () => image.remove()));

    document.querySelectorAll(".load-more").forEach((button) => {
      button.addEventListener("click", () => {
        const list = document.getElementById(button.dataset.target);
        if (!list) return;
        const step = Number(button.dataset.step) || 20;
        Array.from(list.querySelectorAll(".article-card[hidden]")).slice(0, step).forEach((card) => { card.hidden = false; });
        const remaining = list.querySelectorAll(".article-card[hidden]").length;
        if (!remaining) {
          button.closest(".load-more-wrap").remove();
          return;
        }
        button.textContent = `さらに${Math.min(step, remaining)}件表示`;
      });
    });
  </script>"""


def render_article_page(articles: list[dict[str, Any]]) -> str:
    # "<" を < にして、記事本文に <script> や <!-- が含まれてもHTMLとして解釈されないようにする。
    embedded_articles = json.dumps(articles, ensure_ascii=False).replace("<", "\\u003c")
    return """<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>記事詳細 - OHARU WATCH</title>
  <meta name="description" content="OHARU WATCHの記事詳細">
  <link rel="stylesheet" href="__STYLE__">
</head>
<body>
  __HEADER__

  <main class="detail-shell">
    <article class="detail-article" id="article-root">
      <p class="muted">記事を読み込んでいます。</p>
    </article>
  </main>

  <script id="articles-data" type="application/json">__ARTICLES_JSON__</script>
  <script>
__READER_SCRIPT__
    const params = new URLSearchParams(window.location.search);
    const articleId = params.get("id");
    const root = document.getElementById("article-root");
    const articles = JSON.parse(document.getElementById("articles-data").textContent);

    const article = articles.find((item) => item.id === articleId);
    if (article) {
      renderArticle(article);
      markRead(article.id);
    } else {
      renderMissing();
    }

    function renderArticle(article) {
      document.title = `${article.title} - OHARU WATCH`;
      root.replaceChildren();

      const back = createLink("index.html", "← 一覧に戻る", "back-link");
      root.appendChild(back);

      const meta = el("div", "meta-row");
      const category = el("span", "category-label", article.category || "");
      meta.appendChild(category);
      meta.appendChild(el("span", "source-name", article.source || ""));
      meta.appendChild(el("time", "", formatDate(article.published_at)));
      root.appendChild(meta);

      root.appendChild(el("h1", "detail-title", article.title || ""));

      // 既定画像（assets/…）は出さず、元記事の画像があるときだけ載せる。
      const photo = safeHttpUrl(article.thumbnail_url, false);
      if (photo) {
        const image = document.createElement("img");
        image.className = "detail-image";
        image.addEventListener("error", () => image.remove());
        image.src = photo;
        image.alt = "";
        root.appendChild(image);
      }

      const bodyBlock = el("section", "detail-block");
      bodyBlock.appendChild(el("h2", "", "本文（抜粋）"));
      const rawBodyText = article.article_body || article.summary || "";
      const bodyText = (rawBodyText.match(/�/g) || []).length >= 3
        ? "本文の文字コードを確認中です。内容は元記事でご覧いただけます。"
        : rawBodyText;
      const paragraphs = bodyText.split(/\\n+/).map((line) => line.trim()).filter(Boolean);
      if (paragraphs.length) {
        paragraphs.forEach((para) => bodyBlock.appendChild(el("p", "body-paragraph", para)));
      } else {
        bodyBlock.appendChild(el("p", "body-paragraph", bodyText));
      }
      // 元記事リンクは外部データ由来。javascript: などを弾き、http(s)の絶対URLだけをリンクにする。
      const sourceUrl = safeHttpUrl(article.url, false);
      if (sourceUrl) {
        bodyBlock.appendChild(createLink(sourceUrl, "元記事で全文を読む", "source-link"));
      }
      root.appendChild(bodyBlock);

      const points = (article.key_points || []).filter((point) => point && point.trim());
      if (points.length) {
        const pointsBlock = el("section", "detail-block");
        pointsBlock.appendChild(el("h2", "", "重要ポイント"));
        const list = document.createElement("ul");
        list.className = "point-list";
        points.slice(0, 3).forEach((point) => {
          list.appendChild(el("li", "", point));
        });
        pointsBlock.appendChild(list);
        root.appendChild(pointsBlock);
      }
      addVoteButtons(root, { key: article.id, title: article.title, source: article.source || "", category: article.category || "" });
    }

    function renderMissing() {
      root.replaceChildren();
      root.appendChild(createLink("index.html", "← 一覧に戻る", "back-link"));
      root.appendChild(el("h1", "detail-title", "記事が見つかりません"));
      root.appendChild(el("p", "muted", "一覧ページからもう一度記事を選んでください。"));
    }

    function el(tag, className, text) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    function safeHttpUrl(value, allowRelative) {
      try {
        const url = allowRelative ? new URL(value, window.location.href) : new URL(value);
        return url.protocol === "http:" || url.protocol === "https:" ? url.href : "";
      } catch (error) {
        return "";
      }
    }

    function createLink(href, text, className) {
      const link = document.createElement("a");
      link.href = href;
      link.textContent = text;
      if (className) link.className = className;
      if (href && href.startsWith("http")) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
      return link;
    }

    function formatDate(value) {
      if (!value) return "";
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) return "";
      return new Intl.DateTimeFormat("ja-JP", {
        timeZone: "Asia/Tokyo",
        year: "numeric",
        month: "long",
        day: "numeric",
        weekday: "short",
        hour: "2-digit",
        minute: "2-digit"
      }).format(date);
    }
  </script>
</body>
</html>
""".replace("__STYLE__", STYLE_HREF).replace(
        "__HEADER__", render_header(count_by_category(articles), edition_label(datetime.now(JST)), home="index.html")
    ).replace("__READER_SCRIPT__", READER_SCRIPT + VOTE_SCRIPT).replace("__ARTICLES_JSON__", embedded_articles)


def category_anchor(category: str) -> str:
    return {
        "AI最新情報（国内）": "ai-japan",
        "AI最新情報（国外）": "ai-global",
        "Apple（最新公式）": "apple-official",
        "Apple（リーク情報）": "apple-rumors",
    }.get(category, "other")


def format_date(value: str) -> str:
    date = parse_datetime(value).astimezone(JST)
    return f"{date.month}月{date.day}日（{'月火水木金土日'[date.weekday()]}）{date:%H:%M}"


def parse_datetime(value: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        return datetime.now(timezone.utc)
    try:
        date = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


if __name__ == "__main__":
    raise SystemExit(main())
