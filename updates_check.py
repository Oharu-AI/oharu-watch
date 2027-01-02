"""最新バージョン要約（features/updates/*.json）を毎朝確かめるための道具。

どのAIが作業しても同じ手順になるよう、判断以外の処理をここに集める。
  python3 updates_check.py status          今の内容、新しい版の有無、過ぎた期限、見るべき公式ページを出す
  python3 updates_check.py checked <名前>  確認したが変わりがなかったとき、確認日だけを今日にする
  python3 updates_check.py check           書き直した内容を検査する
書き方の決まりは updates_rules.md。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from digest import BAD_NAMES_RE, parse_day
from updates_page import PRODUCTS, UPDATE_DIR, render_update_page, render_update_panel

JST = ZoneInfo("Asia/Tokyo")
# 新しい版が出ていないかを見る公式ページ。上から順に見る。
WATCH = {
    "claude-code": ["https://code.claude.com/docs/en/changelog", "https://www.anthropic.com/news"],
    "openai": [
        "https://openai.com/products/release-notes/",
        "https://learn.chatgpt.com/docs/changelog",
        "https://developers.openai.com/api/docs/changelog",
    ],
    "gemini": ["https://gemini.google/release-notes/", "https://aistudio.google.com/docs/changelog?hl=en"],
}
KEYS = {"slug", "title_ja", "title_en", "url", "version", "published", "checked", "lead", "takeaways", "sections", "packages", "review_on"}
LENGTHS = {"title_ja": (15, 50), "version": (2, 30), "lead": (60, 180)}
MARKUP_RE = re.compile(r"</?[a-zA-Z][^>]*>|\*\*|\]\(http")


def today() -> date:
    return datetime.now(JST).date()


def read(slug: str) -> dict[str, Any]:
    return json.loads((UPDATE_DIR / f"{slug}.json").read_text(encoding="utf-8"))


def write(slug: str, data: dict[str, Any]) -> None:
    (UPDATE_DIR / f"{slug}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def published_version(slug: str) -> dict[str, Any] | None:
    """前回保存した内容。古い情報への逆戻りを見つけるために使う。"""
    result = subprocess.run(["git", "show", f"HEAD:{UPDATE_DIR / slug}.json"], capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout) if result.returncode == 0 else None


def find_problems(data: Any, slug: str, now: date, previous: dict[str, Any] | None = None) -> list[str]:
    """問題点を日本語で返す。空なら合格。"""
    if not isinstance(data, dict):
        return ["形が違います"]
    missing, extra = KEYS - data.keys(), data.keys() - KEYS
    if missing or extra:
        return [f"項目が違います（足りない: {sorted(missing)}、余分: {sorted(extra)}）"]
    problems = []
    if data["slug"] != slug:
        problems.append("slug がファイル名と違います")
    for key, (low, high) in LENGTHS.items():
        if not isinstance(data[key], str) or not low <= len(data[key]) <= high:
            problems.append(f"{key} は{low}〜{high}字です")
    if not isinstance(data["takeaways"], list) or not 3 <= len(data["takeaways"]) <= 6:
        problems.append("takeaways は3〜6個です")
    published, checked = parse_day(data["published"]), parse_day(data["checked"])
    if published is None or checked is None:
        problems.append("published と checked は日付です（例 2027-01-02）")
    elif not published <= checked <= now:
        problems.append("published・checked が未来か、前後が逆です")
    if any(parse_day(day) is None for day in data["review_on"]):
        problems.append("review_on は日付の一覧です")
    if previous and published and checked:
        if published < parse_day(previous["published"]):
            problems.append("published が前回より古い日付です。古い写しを見ていないか確かめてください")
        if checked < parse_day(previous["checked"]):
            problems.append("checked が前回より古い日付です")
    text = json.dumps(data, ensure_ascii=False)
    if MARKUP_RE.search(text):
        problems.append("HTMLやMarkdownの記号が入っています")
    if BAD_NAMES_RE.search(text):
        problems.append("会社名・製品名は元のつづりで書いてください")
    try:
        ids = [section["id"] for section in data["sections"]]
        if len(ids) != len(set(ids)):
            problems.append("節の id が重なっています")
        if not ids or any(not section["sources"] for section in data["sections"]):
            problems.append("出典のない節があります")
        render_update_panel(data)
        render_update_page(data, "", "style.css", "")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        problems.append(f"ページを作れません: {exc!r}")
    return problems


def npm(package: str, suffix: str = "") -> dict[str, Any]:
    with urllib.request.urlopen(f"https://registry.npmjs.org/{package}{suffix}", timeout=40) as response:
        return json.load(response)


def package_line(package: str, known: str) -> str:
    try:
        latest = npm(package, "/latest")["version"]
        if latest == known:
            return f"変わりなし  {package} {known}"
        released = datetime.fromisoformat(npm(package)["time"][latest].replace("Z", "+00:00")).astimezone(JST)
        return f"★新しい版  {package} {known} → {latest}（{released:%Y-%m-%d} 日本時間）"
    except (OSError, ValueError, KeyError) as exc:
        return f"確認できず  {package}（{exc}）。公式ページで確かめる"


def print_status() -> int:
    now = today()
    for slug in PRODUCTS:
        data = read(slug)
        print(f"## {slug}（最新として掲載中: {data['version']}、{data['published']}公開、{data['checked']}確認）")
        for package, known in data["packages"].items():
            print("- " + package_line(package, known))
        due = [day for day in data["review_on"] if parse_day(day) < now]
        if due:
            print(f"- ★期限が過ぎた項目: {'、'.join(due)}（本文のその日付の記述を直し、review_on から消す）")
        print("- 見る公式ページ: " + " ".join(WATCH[slug]))
    return 0


def main(argv: list[str]) -> int:
    if argv == ["status"]:
        return print_status()
    if len(argv) == 2 and argv[0] == "checked" and argv[1] in PRODUCTS:
        data = read(argv[1])
        data["checked"] = today().isoformat()
        write(argv[1], data)
        print(f"{argv[1]} の確認日を {data['checked']} にしました")
        return 0
    if argv == ["check"]:
        failed = False
        for slug in PRODUCTS:
            try:
                problems = find_problems(read(slug), slug, today(), published_version(slug))
            except (OSError, ValueError) as exc:
                problems = [f"読めません: {exc}"]
            failed = failed or bool(problems)
            print(f"{slug}: " + ("合格" if not problems else " / ".join(problems)))
        return 1 if failed else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
