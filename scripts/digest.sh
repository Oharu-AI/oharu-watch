#!/bin/bash
# 「今朝の10本」と、3つのタブ（Claude Code・OpenAI・Gemini）の準備と公開。使い方は digest_rules.md と updates_rules.md。
#   bash scripts/digest.sh prepare <作業フォルダ>
#   bash scripts/digest.sh publish <作業フォルダ>
#   bash scripts/digest.sh publish-updates <作業フォルダ>   （publish の後）
# 手元のプロジェクトフォルダには触らず、毎回新しいコピーで作業する（ほかの作業とぶつからないため）。
set -euo pipefail
REPO="Oharu-AI/oharu-watch"
SITE="https://oharu-ai.github.io/oharu-watch/"
mode="${1:-}"; work="${2:-}"
[ -n "$work" ] || { echo "使い方: digest.sh prepare|publish|publish-updates <作業フォルダ>"; exit 2; }

# 指定した実行が終わるまで待つ（最大およそ6分）
wait_run() {
  for _ in $(seq 1 36); do
    state=$(gh run view "$1" -R "$REPO" --json status,conclusion -q '.status+" "+(.conclusion//"")' || true)
    case "$state" in
      "completed success") return 0 ;;
      completed*) echo "GitHubの処理が失敗しました: $state (run $1)"; return 1 ;;
    esac
    sleep 10
  done
  echo "GitHubの処理が時間内に終わりませんでした (run $1)"; return 1
}

# 条件に合う実行の番号を探す（始まるまで最大およそ1分半）
find_run() {
  for _ in $(seq 1 18); do
    id=$(gh run list -R "$REPO" --workflow update.yml --limit 10 --json databaseId,event,headSha,createdAt -q "$1" || true)
    [ -n "$id" ] && { echo "$id"; return 0; }
    sleep 5
  done
  return 1
}

# まだGitHubに送っていない保存の数（git fetch の後に使う）
unsent() { git rev-list --count FETCH_HEAD..HEAD; }

# 保存を送り、公開処理が終わるまで待つ。前回途中で止まった後のやり直しにも使う
send_and_wait() {
  git pull -q --rebase --autostash origin main
  git push -q origin HEAD:main
  sha=$(git rev-parse HEAD)
  run=$(find_run "[.[]|select(.headSha==\"$sha\")][0].databaseId // empty") || { echo "公開処理が始まりません"; exit 1; }
  wait_run "$run"
}

# 3つのタブとも、手元と同じ題名と確認日が公開サイトに出ているか
tabs_are_live() {
  python3 -c '
import html, sys, time, urllib.request
from feature_page import format_day
from updates_page import load_updates, update_path
for slug, data in load_updates().items():
    with urllib.request.urlopen(f"{sys.argv[1]}{update_path(slug)}?t={int(time.time())}", timeout=20) as response:
        page = html.unescape(response.read().decode("utf-8"))
    if data["title_ja"] not in page or format_day(data["checked"]) not in page:
        sys.exit(1)' "$SITE" 2>/dev/null
}

case "$mode" in
  prepare)
    [ ! -e "$work" ] || { echo "$work はすでにあります。新しいフォルダ名を指定してください"; exit 1; }
    since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    gh workflow run update.yml -R "$REPO" --ref main
    if run=$(find_run "[.[]|select(.event==\"workflow_dispatch\" and .createdAt>=\"$since\")][0].databaseId // empty") && wait_run "$run"; then
      echo "記事を更新しました"
    else
      echo "注意: 記事の更新を確認できませんでした。今ある記事で続けます"
    fi
    git clone -q --depth 1 "https://github.com/$REPO.git" "$work"
    # 失敗しても「今朝の10本」は出せるので、止めずに続ける
    (cd "$work" && python3 digest.py translate) || echo "注意: 残りの翻訳はできませんでした"
    (cd "$work" && python3 preferences.py sync) || echo "注意: 好みの記録を受け取れませんでした。前回までの記録で続けます"
    (cd "$work" && python3 preferences.py trim) || echo "注意: 一覧の調整はできませんでした"
    echo "準備できました: ${work}（articles.json の変更は自動翻訳と好みの調整によるもの。そのままでよい）"
    ;;
  publish)
    cd "$work"
    python3 digest.py check
    # 3つのタブの書きかけに誤りがあっても、10本の公開は止めない
    python3 updates_check.py check >/dev/null 2>&1 || git checkout -q -- features/updates
    python3 -m unittest -q
    # 準備の後にGitHub側で記事が更新されていたら、翻訳済みの一覧は捨てて新しいほうを使う
    git fetch -q origin main
    git diff --quiet HEAD FETCH_HEAD -- articles.json || git checkout -q -- articles.json
    git add digest.json
    if ! git diff --cached --quiet; then
      # 生成ページは公開時にGitHub側で作り直されるので、digest.json と翻訳済みの articles.json だけを保存する
      git -c user.name="Oharu-AI" \
          -c user.email="287705237+Oharu-AI@users.noreply.github.com" \
          commit -q -m "Update morning digest" -- digest.json articles.json
    elif [ "$(unsent)" -eq 0 ]; then echo "digest.json が変わっていません"; exit 1; fi
    send_and_wait
    # 公開サイトに1件目の見出しが出るまで確かめる
    for _ in $(seq 1 12); do
      if curl -fsS "$SITE?t=$(date +%s)" | python3 -c '
import html, json, sys
title = json.load(open("digest.json", encoding="utf-8"))["items"][0]["title"]
sys.exit(0 if title in html.unescape(sys.stdin.read()) else 1)'; then
        echo "公開を確認しました: $SITE"; exit 0
      fi
      sleep 10
    done
    echo "公開処理は成功しましたが、サイトで見出しを確認できませんでした"; exit 1
    ;;
  publish-updates)
    cd "$work"
    python3 updates_check.py check
    python3 -m unittest -q
    git fetch -q origin main
    git add features/updates
    if ! git diff --cached --quiet -- features/updates; then
      git -c user.name="Oharu-AI" \
          -c user.email="287705237+Oharu-AI@users.noreply.github.com" \
          commit -q -m "Update product version summaries" -- features/updates
    fi
    if [ "$(unsent)" -gt 0 ]; then
      send_and_wait
    elif tabs_are_live; then
      echo "3つのタブに変更はなく、公開サイトとも一致しています"; exit 0
    else
      # 送ったのに公開処理が失敗していたとき。同じ内容でもう一度だけ公開処理を動かす
      echo "公開サイトが古いままなので、公開処理をやり直します"
      sha=$(git rev-parse HEAD)
      run=$(find_run "[.[]|select(.headSha==\"$sha\")][0].databaseId // empty") || { echo "公開処理が見つかりません"; exit 1; }
      gh run rerun "$run" -R "$REPO" >/dev/null 2>&1 || true
      sleep 5
      wait_run "$run"
    fi
    for _ in $(seq 1 12); do
      if tabs_are_live; then echo "公開を確認しました: $SITE"; exit 0; fi
      sleep 10
    done
    echo "公開処理は成功しましたが、サイトで更新を確認できませんでした"; exit 1
    ;;
  *) echo "使い方: digest.sh prepare|publish|publish-updates <作業フォルダ>"; exit 2 ;;
esac
